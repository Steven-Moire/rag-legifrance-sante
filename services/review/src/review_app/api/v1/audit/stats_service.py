"""Audit service — statistiques et KPIs.

Reçoit compute_last_actions_fn/annotate_statut_fn en paramètre plutôt que
d'importer service.py — service.py reste le seul importeur de ce module
(edge=1), il réimporte compute_statistics et le ré-exporte vers router.py.
"""

from typing import TypedDict


class _ConfianceBucket(TypedDict):
    """Un intervalle de confiance modèle pour le graphique fiabilité — champs
    à types homogènes (contrairement à un dict[str, object] inféré) pour que
    mypy sache que min/max/accept/total sont numériques, pas object."""

    label: str
    min: float
    max: float
    accept: int
    total: int


def compute_statistics(
    entries: list[dict],
    candidates: list[dict],
    compute_last_actions_fn,
    annotate_statut_fn,
    audit_retention_years: int,
) -> dict:
    """Calcule les KPIs globaux et par validateur."""
    last_actions = compute_last_actions_fn(entries, candidates)
    annotated = annotate_statut_fn(entries)

    total = len(last_actions)
    acceptees = sum(1 for e in last_actions if e["action_validateur"] == "ACCEPT")
    refusees = sum(1 for e in last_actions if e["action_validateur"] == "REJECT")

    pairs_with_changes = _count_changed_mind(annotated)
    taux_changement = round(pairs_with_changes / total, 4) if total else 0.0

    validateurs = _count_by_validator(last_actions)

    return {
        "total_validations": total,
        "acceptees": acceptees,
        "refusees": refusees,
        "taux_acceptation": round(acceptees / total * 100, 1) if total else 0.0,
        "taux_changement_avis": taux_changement,
        "validateurs_count": len(validateurs),
        "validations_par_validateur": validateurs,
        "retention_years": audit_retention_years,
        "confiance_chart": _confiance_chart_data(last_actions),
        "timeline_chart": _timeline_chart_data(annotated),
    }


def _count_changed_mind(annotated: list[dict]) -> int:
    """Compte les items où le validateur a changé d'avis."""
    counts: dict[str, int] = {}
    for e in annotated:
        counts[e.get("item_id", "")] = counts.get(e.get("item_id", ""), 0) + 1
    return sum(1 for v in counts.values() if v > 1)


def _count_by_validator(last_actions: list[dict]) -> dict:
    """Retourne le dict {validateur: {acceptees, refusees, total}}."""
    result: dict = {}
    for e in last_actions:
        val = e.get("validateur", "anonymous")
        if val not in result:
            result[val] = {"acceptees": 0, "refusees": 0, "total": 0}
        result[val]["total"] += 1
        if e["action_validateur"] == "ACCEPT":
            result[val]["acceptees"] += 1
        else:
            result[val]["refusees"] += 1
    return result


def _confiance_chart_data(last_actions: list[dict]) -> list[dict]:
    """Prépare les données pour le graphique fiabilité (confiance modèle vs décision humaine)."""
    buckets: list[_ConfianceBucket] = [
        {"label": "< 0.7", "min": 0.0, "max": 0.7, "accept": 0, "total": 0},
        {"label": "0.7-0.8", "min": 0.7, "max": 0.8, "accept": 0, "total": 0},
        {"label": "0.8-0.9", "min": 0.8, "max": 0.9, "accept": 0, "total": 0},
        {"label": ">= 0.9", "min": 0.9, "max": 1.01, "accept": 0, "total": 0},
    ]
    for e in last_actions:
        conf = float(e.get("confiance_llm", 0) or 0)
        for b in buckets:
            if b["min"] <= conf < b["max"]:
                b["total"] += 1
                if e["action_validateur"] == "ACCEPT":
                    b["accept"] += 1
                break
    return [
        {
            "label": b["label"],
            "taux": round(b["accept"] / b["total"] * 100, 1) if b["total"] else 0,
            "total": b["total"],
        }
        for b in buckets
    ]


def _timeline_chart_data(annotated: list[dict]) -> list[dict]:
    """Agrège les validations par heure pour le graphique timeline."""
    counts: dict[str, int] = {}
    for e in annotated:
        if e.get("statut") != "ACTIVE":
            continue
        ts = e.get("timestamp", "")
        hour = ts[:13] + ":00" if len(ts) >= 13 else ts[:10]
        counts[hour] = counts.get(hour, 0) + 1
    return [{"heure": h, "count": c} for h, c in sorted(counts.items())]
