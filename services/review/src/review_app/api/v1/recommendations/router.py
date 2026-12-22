"""Review-app v1 — endpoints de la review-queue (liste, décision, KPIs).

"recommendation" = tout item candidat émis en amont par un pipeline
(similarité, classification, extraction...) qui a besoin d'une décision
humaine tracée. Protégé par require_login — brancher Depends(require_login)
au niveau du routeur parent (voir main.py).
"""

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from review_app.auth.auth_router import get_current_user

recommendation_api_router = APIRouter()

_STATUT_ACCEPTEE = "accepted"
_STATUT_REFUSEE = "rejected"
_PAGE_SIZE_DEFAULT = 50
_PAGE_SIZE_MAX = 100


class ApproveBody(BaseModel):
    """Payload pour approuver un item de la review-queue.

    `validateur` est accepté pour compat mais jamais utilisé — voir
    _authenticated_validateur() : la valeur stockée dans l'audit trail vient
    toujours de la session authentifiée, jamais du body client.
    """

    commentaire: str = ""
    validateur: str = "anonymous"
    session_id: str = ""


class RejectBody(BaseModel):
    """Payload pour refuser un item de la review-queue (commentaire obligatoire).

    `validateur` est accepté pour compat mais jamais utilisé — voir
    _authenticated_validateur().
    """

    commentaire: str
    validateur: str = "anonymous"
    session_id: str = ""


def _authenticated_validateur(request: Request) -> str:
    """Retourne le username de la session authentifiée — jamais la valeur du body client.

    body.validateur est client-controlled et non fiable : un utilisateur
    authentifié pouvait auparavant y mettre n'importe quelle chaîne (y compris
    un payload HTML), stockée telle quelle dans l'audit trail et rendue sans
    échappement par audit_trail.html — XSS stockée + attribution usurpable.
    Le username de session est lui-même contraint aux comptes existants dans
    auth/users.json, jamais un texte arbitraire.
    """
    user = get_current_user(request) or {}
    return user.get("username", "anonymous")


@recommendation_api_router.get("/recommendations")
def list_recommendations(
    request: Request,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=_PAGE_SIZE_DEFAULT, ge=1, le=_PAGE_SIZE_MAX),
    statut: str | None = Query(default=None, description="pending | accepted | rejected | all"),
    search: str | None = Query(default=None),
) -> dict:
    """Liste paginée des items de review-queue avec filtres et KPIs."""
    rec = request.app.state.rec
    candidates = rec.load_candidates()
    if not candidates:
        raise HTTPException(status_code=503, detail="Aucun candidat chargé — voir CANDIDATES_PATH")

    audit_entries = rec.load_audit()
    # load_state()+save_state() here (not update_state()) is a known, lower-severity
    # residual race: this is a GET-triggered self-heal (orphaned state reset to
    # "pending"), idempotent and self-correcting on the next request if two of
    # these race — unlike record_decision(), a lost write here never loses a
    # human decision. Left unlocked to keep this fix scoped to the actual
    # decision-loss risk (approve/reject/archive).
    state = rec.load_state()
    state, changed = rec.sync_orphaned_state(state, audit_entries)
    if changed:
        rec.save_state(state)
    merged = [rec.merge_item(c, state) for c in candidates]

    kpis = rec.compute_kpis(merged)
    filtered = rec.apply_filters(merged, statut, search)
    total_filtered = len(filtered)
    start = (page - 1) * size
    page_items = filtered[start : start + size]

    return {
        "kpis": kpis,
        "total": total_filtered,
        "page": page,
        "size": size,
        "pages": max(1, -(-total_filtered // size)),
        "items": page_items,
    }


@recommendation_api_router.get("/recommendations/{item_id}")
def get_recommendation(item_id: str, request: Request) -> dict:
    """Retourne un item spécifique par son item_id."""
    rec = request.app.state.rec
    candidates = rec.load_candidates()
    state = rec.load_state()
    for c in candidates:
        if c["item_id"] == item_id:
            return rec.merge_item(c, state)
    raise HTTPException(status_code=404, detail=f"Item {item_id} introuvable")


@recommendation_api_router.get("/recommendations/kpis/summary")
def kpis_summary(request: Request) -> dict:
    """Retourne uniquement les KPIs sans les données paginées."""
    rec = request.app.state.rec
    candidates = rec.load_candidates()
    state = rec.load_state()
    merged = [rec.merge_item(c, state) for c in candidates]
    return rec.compute_kpis(merged)


@recommendation_api_router.post("/recommendations/{item_id}/approve")
def approve_recommendation(item_id: str, body: ApproveBody, request: Request) -> dict:
    """Approuve un item de la review-queue (commentaire optionnel)."""
    rec = request.app.state.rec
    candidates = rec.load_candidates()
    if not any(c["item_id"] == item_id for c in candidates):
        raise HTTPException(status_code=404, detail=f"Item {item_id} introuvable")
    ip = request.client.host if request.client else "unknown"
    ts = rec.record_decision(
        item_id=item_id,
        statut=_STATUT_ACCEPTEE,
        commentaire=body.commentaire,
        validateur=_authenticated_validateur(request),
        ip_address=ip,
        session_id=body.session_id,
        action="ACCEPT",
    )
    return {"success": True, "item_id": item_id, "statut": _STATUT_ACCEPTEE, "timestamp": ts}


@recommendation_api_router.post("/recommendations/{item_id}/reject")
def reject_recommendation(item_id: str, body: RejectBody, request: Request) -> dict:
    """Refuse un item de la review-queue (commentaire obligatoire, min. 20 chars)."""
    rec = request.app.state.rec
    ok, msg = rec.validate_reject_comment(body.commentaire)
    if not ok:
        raise HTTPException(status_code=422, detail=msg)
    candidates = rec.load_candidates()
    if not any(c["item_id"] == item_id for c in candidates):
        raise HTTPException(status_code=404, detail=f"Item {item_id} introuvable")
    ip = request.client.host if request.client else "unknown"
    ts = rec.record_decision(
        item_id=item_id,
        statut=_STATUT_REFUSEE,
        commentaire=body.commentaire,
        validateur=_authenticated_validateur(request),
        ip_address=ip,
        session_id=body.session_id,
        action="REJECT",
    )
    return {"success": True, "item_id": item_id, "statut": _STATUT_REFUSEE, "timestamp": ts}


@recommendation_api_router.get("/recommendations/{item_id}/detail")
def get_detail(item_id: str, request: Request) -> dict:
    """Retourne un payload de détail optionnel pour un item (ex: diff sémantique), si présent."""
    rec = request.app.state.rec
    candidates = rec.load_candidates()
    if not any(c["item_id"] == item_id for c in candidates):
        raise HTTPException(status_code=404, detail=f"Item {item_id} introuvable")
    detail = rec.load_detail_payload(item_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Détail non disponible pour {item_id}")
    return detail
