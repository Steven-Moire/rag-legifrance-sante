"""Service de recommandations — logique métier de la review-queue.

Générique par construction : une "recommandation" est n'importe quelle paire
ou item candidat produit en amont (par un llm-service, un embedding-service,
un batch quelconque) et qui a besoin d'une décision humaine ACCEPT/REJECT
tracée. Domaine-agnostique — pas de champ pharma/GxP en dur.
"""

import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from review_app.api.v1.recommendations.io_service import (
    AUDIT_PATH,
    append_audit,
    load_audit,
    load_candidates,
    load_state,
    save_state,
    update_state,
)
# AUDIT_PATH / load_audit / load_candidates are re-exported, not used locally
# — routers reach io_service exclusively through this module (rec =
# app.state.rec, where rec IS this module — see main.py's edge=1 comment),
# never importing io_service directly.

_ANALYSIS_PATH = Path(os.getenv("ANALYSIS_PATH", "data/analysis"))

_STATUT_EN_ATTENTE = "pending"
_STATUT_ACCEPTEE = "accepted"
_STATUT_REFUSEE = "rejected"
PAGE_SIZE_DEFAULT = 50
PAGE_SIZE_MAX = 100
_MIN_COMMENT_CHARS = 20
_MIN_COMMENT_WORDS = 3


def validate_reject_comment(text: str) -> tuple[bool, str]:
    """Valide le commentaire obligatoire de refus (règles anti-spam)."""
    if len(text) < _MIN_COMMENT_CHARS:
        return False, f"Minimum {_MIN_COMMENT_CHARS} caractères requis"
    if re.match(r"^(.)\1{19,}$", text):
        return False, "Commentaire non valide (répétitions détectées)"
    if len(text.strip()) < 10:
        return False, "Commentaire trop court (contenu réel requis)"
    words = set(text.lower().split())
    if len(words) < _MIN_COMMENT_WORDS:
        return False, f"Minimum {_MIN_COMMENT_WORDS} mots différents requis"
    return True, "OK"


def build_audit_entry(
    item_id: str,
    action: str,
    statut: str,
    commentaire: str,
    validateur: str,
    ip_address: str,
    session_id: str,
) -> dict:
    """Construit une entrée d'audit trail avec tous les champs de traçabilité."""
    return {
        "audit_id": str(uuid.uuid4()),
        "item_id": item_id,
        "action": action,
        "validateur": validateur,
        "timestamp": datetime.now(UTC).isoformat(),
        "commentaire": commentaire,
        "statut": statut,
        "ip_address": ip_address,
        "session_id": session_id or str(uuid.uuid4()),
    }


def record_decision(
    item_id: str,
    statut: str,
    commentaire: str,
    validateur: str,
    ip_address: str,
    session_id: str,
    action: str,
) -> str:
    """Persiste la décision dans review_state.json et audit_trail.json. Retourne le timestamp."""
    ts = datetime.now(UTC).isoformat()

    def _apply(state: dict) -> None:
        state[item_id] = {
            "statut": statut,
            "commentaire_validateur": commentaire,
            "validateur": validateur,
            "timestamp_validation": ts,
        }

    update_state(_apply)
    entry = build_audit_entry(
        item_id, action, statut, commentaire, validateur, ip_address, session_id
    )
    append_audit(entry)
    return ts


def merge_item(candidate: dict, state: dict[str, dict]) -> dict:
    """Fusionne un item candidat avec son état de revue courant."""
    item_id = candidate["item_id"]
    overrides = state.get(item_id, {})
    return {**candidate, **overrides, "statut": overrides.get("statut", _STATUT_EN_ATTENTE)}


def sync_orphaned_state(state: dict, audit_entries: list[dict]) -> tuple[dict, bool]:
    """Remet 'pending' les items dont toutes les entrées d'audit ont été archivées."""
    if not audit_entries:
        return state, False
    audited = {e.get("item_id", "") for e in audit_entries}
    changed = False
    for item_id, s in list(state.items()):
        if item_id not in audited and s.get("statut") != _STATUT_EN_ATTENTE:
            state[item_id] = {
                **s,
                "statut": _STATUT_EN_ATTENTE,
                "commentaire_validateur": "",
                "validateur": "",
                "timestamp_validation": "",
            }
            changed = True
    return state, changed


def matches_search(item: dict, search: str) -> bool:
    """Retourne True si la recherche full-text correspond à l'item."""
    needle = search.lower()
    return any(
        needle in str(item.get(field, "")).lower()
        for field in ("label_a", "label_b", "justification", "categorie")
    )


def apply_filters(items: list[dict], statut: str | None, search: str | None) -> list[dict]:
    """Applique les filtres statut et recherche full-text."""
    result = items
    if statut and statut != "all":
        result = [p for p in result if p.get("statut") == statut]
    if search and search.strip():
        result = [p for p in result if matches_search(p, search.strip())]
    return result


def compute_kpis(all_items: list[dict]) -> dict:
    """Calcule les KPIs de revue depuis la liste complète des items."""
    total = len(all_items)
    en_attente = sum(1 for p in all_items if p.get("statut") == _STATUT_EN_ATTENTE)
    acceptees = sum(1 for p in all_items if p.get("statut") == _STATUT_ACCEPTEE)
    refusees = sum(1 for p in all_items if p.get("statut") == _STATUT_REFUSEE)
    traites = acceptees + refusees
    progression = round(traites / total * 100, 1) if total else 0.0
    return {
        "total": total,
        "en_attente": en_attente,
        "acceptees": acceptees,
        "refusees": refusees,
        "progression": progression,
    }


def load_detail_payload(item_id: str) -> dict | None:
    """Charge un payload de détail optionnel (ex: diff sémantique) pour un item, si présent."""
    detail_file = (_ANALYSIS_PATH / f"detail_{item_id}.json").resolve()
    if not detail_file.exists():
        return None
    try:
        with detail_file.open(encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return None
