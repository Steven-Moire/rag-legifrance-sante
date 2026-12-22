"""Routes d'authentification — login/logout/heartbeat + dépendance require_login.

Porté depuis source-ui/views.py (Flask blueprint + session) vers FastAPI +
Starlette SessionMiddleware. Le mécanisme métier (double-frappe, rate-limit)
vient de auth_service.py, inchangé. La dépendance require_login() remplace
les @bp.before_request de chaque blueprint Flask — un seul point d'entrée
pour toutes les routes protégées (API et vues serveur).
"""

import re
import secrets
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from review_app.auth import auth_service

auth_router = APIRouter()
templates = Jinja2Templates(directory="src/review_app/views/templates")

# Chemins relatifs uniquement pour next= — rejette tout scheme (http://,
# javascript:, data:) pour bloquer l'Open Redirect / XSS via redirect.
_SAFE_NEXT_RE = re.compile(r"^[\w/_.-]+\Z")


def get_current_user(request: Request) -> dict | None:
    """Retourne l'utilisateur en session, ou None si non connecté."""
    return request.session.get("user")


def require_login(request: Request) -> dict:
    """Dépendance FastAPI — lève 401/redirige si la session n'est pas authentifiée.

    À utiliser avec Depends() sur toute route (API ou vue) qui doit être protégée.
    """
    user = get_current_user(request)
    if not user:
        safe_path = quote(request.url.path, safe="/")
        raise HTTPException(
            status_code=303,
            headers={"Location": f"/login?next={safe_path}"},
        )
    return user


def require_admin(user: dict = Depends(require_login)) -> dict:
    """Dépendance FastAPI — exige en plus le rôle admin."""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs")
    return user


def _admin_mode(request: Request) -> bool:
    """True si l'utilisateur courant a le rôle admin."""
    user = get_current_user(request)
    return bool(user and user.get("role") == "admin")


def _session_timeout_ms(request: Request) -> int:
    """Timeout d'inactivité JS — plus court pour un admin (rôle plus sensible)."""
    return 5 * 60 * 1000 if _admin_mode(request) else 10 * 60 * 1000


def _csrf_token(request: Request) -> str:
    """Retourne le token CSRF de session, le génère si absent."""
    token = request.session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["_csrf"] = token
    return token


def verify_csrf(request: Request, token: str) -> None:
    """Lève 403 si le token CSRF soumis ne correspond pas à celui de la session."""
    expected = request.session.get("_csrf")
    if not expected or not secrets.compare_digest(expected, token):
        raise HTTPException(status_code=403, detail="Token CSRF invalide ou expiré")


@auth_router.get("/login")
def login_form(request: Request, next: str = ""):
    """Formulaire de connexion — horodate l'affichage pour l'anti-bot double-frappe."""
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)
    request.session["_login_page_ts"] = time.time()
    return templates.TemplateResponse(
        request,
        "login.html",
        {"csrf_token": _csrf_token(request), "next": next},
    )


@auth_router.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    next: str = Form(""),
    page_ts_client_ms: str = Form(""),
):
    """Traitement de la connexion — double-frappe + rate-limiting (voir auth_service)."""
    verify_csrf(request, csrf_token)
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)

    ip = request.client.host if request.client else "unknown"
    server_ts = request.session.pop("_login_page_ts", None)
    if server_ts:
        elapsed = time.time() - server_ts
    elif page_ts_client_ms:
        elapsed = (time.time() * 1000 - float(page_ts_client_ms)) / 1000
    else:
        elapsed = 0.0

    result = auth_service.verify_login(username.strip(), password, ip, elapsed)

    if result == "SUCCESS":
        auth_service.log_security_event("login_success", username, ip)
        # verify_login only returns SUCCESS for a username it just validated
        # against a real user record — the `or {}` is a type-checker
        # satisfier for an unreachable path, not a real fallback.
        user = auth_service.get_user(username) or {}
        request.session["user"] = {
            "username": username,
            "role": user.get("role", "user"),
            "display_name": user.get("display_name", username),
        }
        next_clean = next.lstrip("/")
        target = f"/{next_clean}" if _SAFE_NEXT_RE.match(next_clean) else "/"
        return RedirectResponse(target, status_code=303)

    _flash_map = {
        "CHALLENGE": (
            "login_challenge",
            "Première tentative enregistrée — patientez puis reconnectez-vous.",
        ),
        "TOO_FAST": (
            "login_too_fast",
            "Soumission trop rapide — merci de remplir le formulaire normalement.",
        ),
        "RATE_LIMITED": (
            "login_rate_limited",
            "Trop de tentatives — réessayez dans quelques minutes.",
        ),
    }
    event, message = _flash_map.get(
        result, ("login_invalid", "Identifiant ou mot de passe incorrect.")
    )
    auth_service.log_security_event(event, username, ip)
    return templates.TemplateResponse(
        request,
        "login.html",
        {"csrf_token": _csrf_token(request), "next": next, "error": message},
    )


@auth_router.get("/logout")
def logout(request: Request):
    """Déconnexion — efface la session."""
    user = get_current_user(request) or {}
    auth_service.log_security_event(
        "logout_manual",
        user.get("username", "unknown"),
        request.client.host if request.client else "unknown",
    )
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@auth_router.post("/heartbeat")
def heartbeat(request: Request, event: str = "heartbeat", reason: str = ""):
    """Renouvelle la session — appelé par l'inactivity timer JS avant expiration."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="expired")
    ip = request.client.host if request.client else "unknown"
    if event == "force_logout":
        log_key = "force_logout_inactivity" if reason == "inactivity" else "force_logout_activity"
        auth_service.log_security_event(log_key, user["username"], ip, reason=reason)
        request.session.clear()
        return {"status": "logged_out"}
    return {"status": "ok", "user": user["username"]}
