"""Review-app v1 — endpoints audit trail et stockage.

L'archive (soft-delete) exige le rôle admin — c'était appliqué dans le
blueprint Flask proxy (source-ui/views_audit.py) dans le projet source ;
la fusion API+UI a supprimé cette couche, le contrôle doit donc être appliqué
ici directement (via Depends(require_admin) sur cette seule route).
"""

import json
import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from review_app.api.v1.audit.io import (
    archive_pair,
    get_archived_count,
    get_storage_metrics,
)
from review_app.api.v1.audit.pdf import export_pdf
from review_app.api.v1.audit.service import (
    apply_audit_filters,
    compute_last_actions,
    compute_statistics,
    export_csv,
    export_json_payload,
    get_pair_history,
)
from review_app.auth.auth_router import get_current_user, require_admin

audit_api_router = APIRouter()

_TS_FORMAT = "%Y%m%d_%H%M%S"
_MEDIA_CSV = "text/csv; charset=utf-8-sig"
_MEDIA_JSON = "application/json"
_MEDIA_PDF = "application/pdf"
_DISPOSITION = "Content-Disposition"
_ACTION_ACCEPT = "ACCEPT"
_ACTION_REJECT = "REJECT"
_KEY_ITEM_ID = "item_id"
_KEY_ACTION = "action"
_KEY_JUSTIFICATION = "justification_llm"
_KEY_ENTRIES = "entries"
_SAFE_ID_RE = re.compile(r"[^\w\-.]")


def _safe_item_id(raw: str) -> str:
    """Sanitise item_id pour Content-Disposition — prévient l'injection d'en-tête."""
    return _SAFE_ID_RE.sub("_", raw)


@audit_api_router.get("/audit-trail")
def list_audit_trail(
    request: Request,
    validateur: str | None = Query(default=None),
    action: str | None = Query(default=None, description="all | accepted | rejected"),
    date_from: str | None = Query(default=None, description="YYYY-MM-DD"),
    date_to: str | None = Query(default=None, description="YYYY-MM-DD"),
    search: str | None = Query(default=None),
) -> dict:
    """Dernière action par item avec filtres et statistiques."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    candidates = rec.load_candidates()
    last = compute_last_actions(entries, candidates)
    filtered = apply_audit_filters(last, validateur, action, date_from, date_to, search)
    stats = compute_statistics(entries, candidates)
    return {"total": len(filtered), _KEY_ENTRIES: filtered, "statistics": stats}


@audit_api_router.get("/audit-trail/statistics")
def audit_statistics(request: Request) -> dict:
    """Statistiques globales de l'audit trail."""
    rec = request.app.state.rec
    return compute_statistics(rec.load_audit(), rec.load_candidates())


@audit_api_router.get("/audit-trail/pair/{item_id}")
def audit_pair_history(item_id: str, request: Request) -> dict:
    """Historique complet (ACTIVE + SUPERSEDED) pour un item."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    history = get_pair_history(entries, item_id)
    if not history:
        raise HTTPException(status_code=404, detail=f"Aucune entrée pour {item_id}")
    candidates = rec.load_candidates()
    cand: dict = next((c for c in candidates if c.get(_KEY_ITEM_ID) == item_id), {})
    return {
        _KEY_ITEM_ID: item_id,
        _KEY_ENTRIES: history,
        "model": {
            "action": cand.get("action_model", ""),
            "justification": cand.get(_KEY_JUSTIFICATION, ""),
            "confiance": cand.get("score_confiance", 0.0),
        },
    }


@audit_api_router.get("/audit-trail/export/csv")
def export_audit_csv(
    request: Request,
    validateur: str | None = Query(default=None),
    action: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
) -> Response:
    """Export CSV des dernières actions (UTF-8 BOM, séparateur ;)."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    candidates = rec.load_candidates()
    last = compute_last_actions(entries, candidates)
    filtered = apply_audit_filters(last, validateur, action, date_from, date_to)
    csv_bytes = export_csv(filtered)
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=csv_bytes,
        media_type=_MEDIA_CSV,
        headers={_DISPOSITION: f"attachment; filename=audit_trail_{ts}.csv"},
    )


@audit_api_router.get("/audit-trail/export/pdf")
def export_audit_pdf(
    request: Request,
    validateur: str | None = Query(default=None),
    action: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
) -> Response:
    """Export PDF dernières actions + hash SHA-256."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    candidates = rec.load_candidates()
    last = compute_last_actions(entries, candidates)
    filtered = apply_audit_filters(last, validateur, action, date_from, date_to)
    stats = compute_statistics(entries, candidates)
    pdf_bytes, _ = export_pdf(filtered, stats)
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=pdf_bytes,
        media_type=_MEDIA_PDF,
        headers={_DISPOSITION: f"attachment; filename=audit_trail_{ts}.pdf"},
    )


@audit_api_router.get("/audit-trail/export/json")
def export_audit_json(
    request: Request,
    validateur: str | None = Query(default=None),
    action: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
) -> Response:
    """Export JSON dernières actions avec métadonnées."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    candidates = rec.load_candidates()
    last = compute_last_actions(entries, candidates)
    filtered = apply_audit_filters(last, validateur, action, date_from, date_to)
    stats = compute_statistics(entries, candidates)
    payload = export_json_payload(filtered, stats, date_from or "", date_to or "")
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type=_MEDIA_JSON,
        headers={_DISPOSITION: f"attachment; filename=audit_trail_{ts}.json"},
    )


@audit_api_router.get("/audit-trail/pair/{item_id}/export")
def export_pair_history(
    item_id: str, request: Request, fmt: str = Query(default="json")
) -> Response:
    """Export historique complet d'un item (json | csv | pdf)."""
    rec = request.app.state.rec
    entries = rec.load_audit()
    history = get_pair_history(entries, item_id)
    if not history:
        raise HTTPException(status_code=404, detail=f"Aucune entrée pour {item_id}")
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    safe_id = _safe_item_id(item_id)
    if fmt == "csv":
        csv_bytes = export_csv(history)
        return Response(
            content=csv_bytes,
            media_type=_MEDIA_CSV,
            headers={_DISPOSITION: f"attachment; filename=audit_{safe_id}_{ts}.csv"},
        )
    if fmt == "pdf":
        candidates = rec.load_candidates()
        cand: dict = next((c for c in candidates if c.get(_KEY_ITEM_ID) == item_id), {})
        stats = {
            "total_validations": len(history),
            "acceptees": sum(1 for e in history if e.get(_KEY_ACTION) == _ACTION_ACCEPT),
            "refusees": sum(1 for e in history if e.get(_KEY_ACTION) == _ACTION_REJECT),
            "validateurs_count": len({e.get("validateur") for e in history}),
            "taux_acceptation": 0.0,
            "taux_changement_avis": 0.0,
            "repartition_confiance": {},
        }
        enriched = [
            {
                **e,
                "action_llm": cand.get("action_model", ""),
                _KEY_JUSTIFICATION: cand.get(_KEY_JUSTIFICATION, ""),
                "statut_final": "Acceptée" if e.get(_KEY_ACTION) == _ACTION_ACCEPT else "Refusée",
            }
            for e in history
        ]
        pdf_bytes, _ = export_pdf(enriched, stats)
        return Response(
            content=pdf_bytes,
            media_type=_MEDIA_PDF,
            headers={_DISPOSITION: f"attachment; filename=audit_{safe_id}_{ts}.pdf"},
        )
    return Response(
        content=json.dumps(
            {_KEY_ITEM_ID: safe_id, _KEY_ENTRIES: history}, ensure_ascii=False, indent=2
        ),
        media_type=_MEDIA_JSON,
        headers={_DISPOSITION: f"attachment; filename=audit_{safe_id}_{ts}.json"},
    )


@audit_api_router.post("/audit-trail/pair/{item_id}/archive", dependencies=[Depends(require_admin)])
def archive_audit_pair(item_id: str, request: Request) -> dict:
    """Archive (soft-delete) toutes les entrées d'un item — réservé aux administrateurs.

    Les entrées sont déplacées vers audit_trail_archived.json — jamais supprimées.
    archived_by vient de la session authentifiée (déjà vérifiée admin par
    require_admin), jamais d'un body client — même raison que
    _authenticated_validateur() dans recommendations/router.py.
    """
    rec = request.app.state.rec
    user = get_current_user(request) or {}
    archived_by = user.get("username", "admin")
    result = archive_pair(item_id, rec.AUDIT_PATH, archived_by=archived_by)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("error", "Erreur"))
    state = rec.load_state()
    state[item_id] = {
        **state.get(item_id, {}),
        "statut": "pending",
        "commentaire_validateur": "",
        "validateur": "",
        "timestamp_validation": "",
    }
    rec.save_state(state)
    return result


@audit_api_router.get("/audit-trail/archived/count")
def archived_count(request: Request) -> dict:
    """Nombre d'items archivés (soft-deleted) — info admin."""
    return {"count": get_archived_count(request.app.state.rec.AUDIT_PATH)}


@audit_api_router.get("/storage")
def storage_metrics(request: Request) -> dict:
    """Métriques de stockage (disque + breakdown configurable)."""
    return get_storage_metrics(audit_path=request.app.state.rec.AUDIT_PATH.parent)
