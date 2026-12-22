"""Service d'authentification — challenge-window + rate-limiting.

Porté depuis source-ui/auth_service.py (projet client source). Le mécanisme
de sécurité (double-frappe anti-bot, rate-limit par IP + global, hash en temps
constant) est générique et conservé tel quel. Un seul changement structurel :
plus aucun mot de passe par défaut en dur dans le code. Voir _bootstrap_users
ci-dessous — c'était le defect signalé dans le projet source, jamais corrigé,
qui a motivé cette réécriture avant réutilisation.
"""

import json
import logging
import os
import secrets
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from review_app.auth.users_bootstrap_utils import build_default_users

# --- Configuration (env-overridable) -------------------------------------------

_DEFAULT_AUTH_DIR = Path(__file__).parent.parent.parent.parent / "auth"
_AUTH_DIR = Path(os.getenv("AUTH_STATE_DIR", str(_DEFAULT_AUTH_DIR)))
_USERS_FILE = _AUTH_DIR / "users.json"

_CHALLENGE_WINDOW_SEC = int(os.getenv("AUTH_CHALLENGE_WINDOW", "600"))
_MIN_SUBMIT_SEC = float(os.getenv("AUTH_MIN_SUBMIT_SEC", "3.5"))
_MAX_IP_ATTEMPTS = int(os.getenv("AUTH_MAX_IP_ATTEMPTS", "5"))
_IP_WINDOW_SEC = int(os.getenv("AUTH_IP_WINDOW_SEC", "300"))
_GLOBAL_MAX_PER_MIN = int(os.getenv("AUTH_GLOBAL_MAX_PER_MIN", "20"))

_HASH_METHOD = "pbkdf2:sha256"
_DUMMY_HASH = generate_password_hash(secrets.token_hex(16), method=_HASH_METHOD)

# --- État en mémoire (remis à zéro au redémarrage) ----------------------------

_challenge: dict[str, float] = {}
_ip_attempts: dict[str, list[float]] = {}
_global_log: list[float] = []


# --- Bootstrap utilisateurs -----------------------------------------------------


def _bootstrap_users() -> None:
    """Crée users.json au premier démarrage — jamais de mot de passe par défaut connu.

    Priorité : INITIAL_ADMIN_PASSWORD / INITIAL_USER_PASSWORD (env, typiquement
    injectées depuis un secret k8s) si présentes ; sinon un mot de passe aléatoire
    est généré et **imprimé une seule fois dans les logs de démarrage** — jamais
    silencieux, jamais une valeur devinable ou répétée d'un déploiement à l'autre.
    En prod, brancher AUTH_STATE_DIR sur un volume persistant (ou les deux
    variables INITIAL_*_PASSWORD sur un Secret) pour que la rotation survive
    à un redémarrage de pod — un fichier régénéré à chaque restart sans l'un
    des deux n'est pas un vrai stockage de credentials.
    """
    if _USERS_FILE.exists():
        return
    _AUTH_DIR.mkdir(parents=True, exist_ok=True)

    default = build_default_users(_HASH_METHOD)
    _USERS_FILE.write_text(json.dumps(default, indent=2), encoding="utf-8")


def load_users() -> dict:
    """Charge et retourne le dict utilisateurs depuis le fichier."""
    _bootstrap_users()
    try:
        return json.loads(_USERS_FILE.read_text(encoding="utf-8")).get("users", {})
    except (OSError, json.JSONDecodeError):
        return {}


def get_user(username: str) -> dict | None:
    """Retourne le profil utilisateur ou None si inexistant."""
    return load_users().get(username)


# --- Mécanismes de sécurité ---------------------------------------------------


def _challenge_key(ip: str, username: str) -> str:
    """Clé composite pour l'état de challenge."""
    return f"{ip}:{username}"


def _check_rate_limits(ip: str) -> bool:
    """Vérifie et enregistre la tentative. Retourne False si l'IP ou le flux global est bloqué."""
    now = time.monotonic()
    prev = [t for t in _ip_attempts.get(ip, []) if now - t < _IP_WINDOW_SEC]
    if len(prev) >= _MAX_IP_ATTEMPTS:
        return False
    _global_log[:] = [t for t in _global_log if now - t < 60.0]
    if len(_global_log) >= _GLOBAL_MAX_PER_MIN:
        return False
    prev.append(now)
    _ip_attempts[ip] = prev
    _global_log.append(now)
    return True


def verify_login(username: str, password: str, ip: str, elapsed_sec: float) -> str:
    """Vérifie les credentials avec mécanismes de sécurité empilés.

    Retourne : SUCCESS | CHALLENGE | INVALID | TOO_FAST | RATE_LIMITED
    - CHALLENGE : bonne tentative mais règle du double-frappe non satisfaite
    - SUCCESS   : deuxième bonne tentative dans la fenêtre → accès accordé
    """
    if elapsed_sec < _MIN_SUBMIT_SEC:
        return "TOO_FAST"
    if not _check_rate_limits(ip):
        return "RATE_LIMITED"
    user = get_user(username)
    target_hash = user.get("hash", _DUMMY_HASH) if user else _DUMMY_HASH
    pwd_ok = check_password_hash(target_hash, password)
    if not user or not pwd_ok:
        _challenge.pop(_challenge_key(ip, username), None)
        return "INVALID"
    key = _challenge_key(ip, username)
    now = time.monotonic()
    first_ts = _challenge.get(key)
    if first_ts is None:
        _challenge[key] = now
        return "CHALLENGE"
    if now - first_ts <= _CHALLENGE_WINDOW_SEC:
        _challenge.pop(key, None)
        return "SUCCESS"
    _challenge[key] = now
    return "CHALLENGE"


def reset_state_for_testing() -> None:
    """Vide l'état en mémoire — usage tests uniquement."""
    _challenge.clear()
    _ip_attempts.clear()
    _global_log.clear()


# --- Security logging -----------------------------------------------------------

_SECURITY_LOG_FILE = _AUTH_DIR / "security.log"
_SECURITY_LOG_MAX_BYTES = 5 * 1024 * 1024
_SECURITY_LOG_BACKUP_COUNT = 10


def _get_security_logger() -> logging.Logger:
    """Retourne le logger de sécurité dédié — crée le handler RotatingFile si absent."""
    log = logging.getLogger("review_app.security")
    if not log.handlers:
        _AUTH_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            str(_SECURITY_LOG_FILE),
            maxBytes=_SECURITY_LOG_MAX_BYTES,
            backupCount=_SECURITY_LOG_BACKUP_COUNT,
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    return log


def log_security_event(event: str, username: str, ip: str, **kwargs: object) -> None:
    """Écrit un événement de sécurité (JSON) dans le log dédié — jamais en exception."""
    entry = json.dumps(
        {"event": event, "username": username, "ip": ip, **kwargs},
        ensure_ascii=False,
        default=str,
    )
    try:
        _get_security_logger().info(entry)
    except OSError:
        pass
