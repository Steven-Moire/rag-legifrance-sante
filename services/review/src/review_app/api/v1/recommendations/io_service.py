"""Recommendation service — I/O bas niveau (candidates/state/audit trail sur disque).

update_state()/append_audit() verrouillent le cycle read-modify-write complet
(pas seulement l'écriture) via json_lock_utils.json_file_lock — sans ça, deux
requêtes concurrentes (ex. deux validateurs qui approve/reject en même temps)
peuvent silencieusement s'écraser l'une l'autre (dernier save_state() gagne,
perd la mutation de l'autre requête). load_state()/save_state() séparés
restent exposés pour la lecture seule (ex. affichage) ; toute mutation doit
passer par update_state().
"""

import json
import os
from collections.abc import Callable
from pathlib import Path

from review_app.api.v1.json_lock_utils import json_file_lock

_CANDIDATES_PATH = Path(os.getenv("CANDIDATES_PATH", "data/analysis/candidates.json"))
_STATE_PATH = Path(os.getenv("REVIEW_STATE_PATH", "data/analysis/review_state.json"))
_AUDIT_PATH = Path(os.getenv("AUDIT_PATH", "data/analysis/audit_trail.json"))
AUDIT_PATH = _AUDIT_PATH


def load_candidates() -> list[dict]:
    """Charge les paires/items candidats à revue depuis candidates.json."""
    path = _CANDIDATES_PATH.resolve()
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_state() -> dict[str, dict]:
    """Charge l'état de revue (mutable) depuis review_state.json."""
    path = _STATE_PATH.resolve()
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state: dict[str, dict]) -> None:
    """Persiste l'état de revue dans review_state.json (écriture seule, sans lecture).

    N'appelle pas ceci après un load_state() séparé pour muter puis
    sauvegarder — la fenêtre entre les deux appels n'est pas protégée.
    Utiliser update_state() pour un cycle read-modify-write atomique.
    """
    path = _STATE_PATH.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)


def update_state(mutator: Callable[[dict], None]) -> dict:
    """Charge, mute (in place, via `mutator`) et persiste review_state.json sous un seul verrou.

    Ferme la fenêtre de race entre load_state() et save_state() : deux appels
    concurrents à update_state() s'exécutent en séquence, jamais l'un sur
    l'état périmé de l'autre.
    """
    path = _STATE_PATH.resolve()
    with json_file_lock(path):
        state = load_state()
        mutator(state)
        save_state(state)
        return state


def load_audit() -> list[dict]:
    """Charge l'historique complet des décisions depuis audit_trail.json."""
    path = _AUDIT_PATH.resolve()
    if not path.exists():
        return []
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return []


def append_audit(entry: dict) -> None:
    """Ajoute une entrée dans audit_trail.json (append-only, historique complet).

    load+append+save sous un seul verrou — sans ça, deux décisions concurrentes
    peuvent silencieusement perdre une entrée d'audit (la seconde sauvegarde
    écrase la liste chargée avant que la première n'ait écrit la sienne).
    """
    path = _AUDIT_PATH.resolve()
    with json_file_lock(path):
        trail = load_audit()
        trail.append(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            json.dump(trail, fh, ensure_ascii=False, indent=2)
