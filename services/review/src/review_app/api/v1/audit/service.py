"""Audit service — logique métier : annotations, filtres, exports CSV/JSON."""

import csv
import io
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from review_app.api.v1.audit.stats_service import (
    compute_statistics as _compute_statistics_impl,
)

_AUDIT_RETENTION_YEARS = int(os.getenv("AUDIT_RETENTION_YEARS", "10"))

_ACTION_LABEL = {"ACCEPT": "Acceptée", "REJECT": "Refusée"}
_CSV_COLUMNS = [
    "audit_id",
    "item_id",
    "label_a",
    "label_b",
    "score",
    "action_llm",
    "confiance_llm",
    "justification_llm",
    "action_validateur",
    "validateur",
    "timestamp",
    "commentaire",
    "ip_address",
    "session_id",
    "statut_final",
    "ordre_chronologique",
    "statut",
]


def _annotate_statut(entries: list[dict]) -> list[dict]:
    """Attribue statut ACTIVE/SUPERSEDED et ordre_chronologique par item_id."""
    grouped: dict[str, list[dict]] = {}
    for e in entries:
        grouped.setdefault(e.get("item_id", ""), []).append(e)

    result: list[dict] = []
    for group in grouped.values():
        sorted_g = sorted(group, key=lambda x: x.get("timestamp", ""))
        for i, entry in enumerate(sorted_g):
            e2 = dict(entry)
            e2.setdefault("audit_id", str(uuid.uuid4()))
            e2["ordre_chronologique"] = i + 1
            e2["statut"] = "ACTIVE" if i == len(sorted_g) - 1 else "SUPERSEDED"
            result.append(e2)
    return result


def compute_last_actions(entries: list[dict], candidates: list[dict]) -> list[dict]:
    """Retourne uniquement la dernière action (ACTIVE) par item_id, enrichie."""
    annotated = _annotate_statut(entries)
    cand_map = {c["item_id"]: c for c in candidates}
    active = [e for e in annotated if e["statut"] == "ACTIVE"]
    result = []
    for e in active:
        cand = cand_map.get(e.get("item_id", ""), {})
        merged = {
            "audit_id": e.get("audit_id", ""),
            "item_id": e.get("item_id", ""),
            "label_a": cand.get("label_a", ""),
            "label_b": cand.get("label_b", ""),
            "score": cand.get("score", 0.0),
            "action_llm": cand.get("action_model", ""),
            "confiance_llm": cand.get("score_confiance", 0.0),
            "justification_llm": cand.get("justification", ""),
            "action_validateur": e.get("action", ""),
            "validateur": e.get("validateur", ""),
            "timestamp": e.get("timestamp", ""),
            "commentaire": e.get("commentaire", ""),
            "ip_address": e.get("ip_address", ""),
            "session_id": e.get("session_id", ""),
            "statut_final": _ACTION_LABEL.get(e.get("action", ""), ""),
            "ordre_chronologique": e.get("ordre_chronologique", 1),
            "statut": "ACTIVE",
        }
        result.append(merged)
    result.sort(key=lambda x: x["timestamp"], reverse=True)
    return result


def get_pair_history(entries: list[dict], item_id: str) -> list[dict]:
    """Retourne l'historique complet (annoté) pour un item donné."""
    annotated = _annotate_statut(entries)
    return [e for e in annotated if e.get("item_id") == item_id]


def _matches_search(entry: dict, needle: str) -> bool:
    """Vérifie si needle apparaît dans les champs textuels d'une entrée d'audit."""
    return any(
        needle in str(entry.get(f, "")).lower()
        for f in ("item_id", "validateur", "commentaire", "label_a", "label_b")
    )


def _apply_date_filters(
    result: list[dict], date_from: str | None, date_to: str | None
) -> list[dict]:
    """Filtre les entrées par période (bornes inclusives sur timestamp ISO)."""
    if date_from:
        result = [r for r in result if r.get("timestamp", "") >= date_from]
    if date_to:
        result = [r for r in result if r.get("timestamp", "") <= date_to + "T23:59:59"]
    return result


def apply_audit_filters(
    items: list[dict],
    validateur: str | None = None,
    action: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
) -> list[dict]:
    """Applique les filtres (validateur, action, période, recherche full-text)."""
    result = items
    if validateur:
        result = [r for r in result if r.get("validateur") == validateur]
    if action and action != "all":
        result = [r for r in result if r.get("statut_final") == action]
    result = _apply_date_filters(result, date_from, date_to)
    if search and search.strip():
        needle = search.lower()
        result = [r for r in result if _matches_search(r, needle)]
    return result


def compute_statistics(entries: list[dict], candidates: list[dict]) -> dict:
    """Calcule les KPIs globaux et par validateur (délègue à stats_service)."""
    return _compute_statistics_impl(
        entries,
        candidates,
        compute_last_actions,
        _annotate_statut,
        _AUDIT_RETENTION_YEARS,
    )


def export_csv(items: list[dict]) -> bytes:
    """Génère un CSV UTF-8 BOM des entrées fournies."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_CSV_COLUMNS, delimiter=";", extrasaction="ignore")
    writer.writeheader()
    for row in items:
        writer.writerow(row)
    return ("﻿" + buf.getvalue()).encode("utf-8")


def export_json_payload(
    items: list[dict], stats: dict, period_start: str = "", period_end: str = ""
) -> dict:
    """Construit le payload JSON d'export avec métadonnées."""
    now = datetime.now(UTC).isoformat()
    return {
        "export_metadata": {
            "export_date": now,
            "period_start": period_start or "",
            "period_end": period_end or now,
            "total_records": len(items),
        },
        "statistics": stats,
        "audit_entries": items,
    }


_AUDIT_PATH = Path(os.getenv("AUDIT_TRAIL_PATH", "data/analysis/audit_trail.json"))
