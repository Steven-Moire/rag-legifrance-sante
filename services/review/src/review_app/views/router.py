"""Vues serveur (Jinja2) — pages HTML de l'app, protégées par require_login.

Simplification permise par la fusion API+UI en un seul service : plus besoin
de proxy HTTP entre "source-ui" et "source-api" (c'était deux process
séparés dans le projet source) — le JS des templates appelle directement
/v1/recommendations/... en même origine, et cette page fait le rendu serveur
initial en appelant les mêmes fonctions de service in-process.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates

from review_app.api.v1.recommendations.io_service import (
    load_audit,
    load_candidates,
    load_state,
    save_state,
)
from review_app.auth.auth_router import _admin_mode, _session_timeout_ms, require_login

views_router = APIRouter()
templates = Jinja2Templates(directory="src/review_app/views/templates")

_STATUTS = ["all", "pending", "accepted", "rejected"]


@views_router.get("/")
def index(request: Request, user: dict = Depends(require_login)):
    """Page principale — vue review-queue."""
    return review_queue(request, user=user)


@views_router.get("/review")
def review_queue(
    request: Request,
    page: int = 1,
    statut: str = "all",
    search: str = "",
    user: dict = Depends(require_login),
):
    """Interface de revue — liste paginée des items en attente de décision."""
    # edge=1 (R12) : module service exposé par main.py via app.state, jamais importé ici.
    rec_service = request.app.state.rec
    candidates = load_candidates()
    audit_entries = load_audit()
    state = load_state()
    state, changed = rec_service.sync_orphaned_state(state, audit_entries)
    if changed:
        save_state(state)
    merged = [rec_service.merge_item(c, state) for c in candidates]
    kpis = rec_service.compute_kpis(merged)
    filtered = rec_service.apply_filters(merged, statut, search)

    size = 50
    start = (page - 1) * size
    items = filtered[start : start + size]

    return templates.TemplateResponse(
        request,
        "review_queue.html",
        {
            "items": items,
            "kpis": kpis,
            "total": len(filtered),
            "page": page,
            "pages": max(1, -(-len(filtered) // size)),
            "statut": statut,
            "search": search,
            "statuts": _STATUTS,
            "admin_mode": _admin_mode(request),
            "session_timeout_ms": _session_timeout_ms(request),
            "user": user,
        },
    )


def _page_context(request: Request, user: dict) -> dict:
    """Contexte commun aux pages lecture-seule (audit/clustering/associated-docs)."""
    return {
        "admin_mode": _admin_mode(request),
        "session_timeout_ms": _session_timeout_ms(request),
        "user": user,
    }


@views_router.get("/audit-trail")
def audit_trail_page(request: Request, user: dict = Depends(require_login)):
    """Page Audit Trail — historique des décisions, filtrable, exportable."""
    return templates.TemplateResponse(request, "audit_trail.html", _page_context(request, user))


@views_router.get("/clustering")
def clustering_page(request: Request, user: dict = Depends(require_login)):
    """Page Clustering — vue lecture seule du dernier run d'un embedding-service branché."""
    return templates.TemplateResponse(request, "clustering.html", _page_context(request, user))


@views_router.get("/associated-docs")
def associated_docs_page(request: Request, user: dict = Depends(require_login)):
    """Page Documents associés — graphe de références croisées du corpus."""
    return templates.TemplateResponse(request, "associated_docs.html", _page_context(request, user))
