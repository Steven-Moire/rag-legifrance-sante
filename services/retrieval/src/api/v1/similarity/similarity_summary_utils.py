"""Construction du résumé statistique de la similarité cosine (catégories de documents)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def build_similarity_summary(
    pairs: list[dict[str, Any]],
    docs: list[str],
    n: int,
    thr_near_duplicate: float,
    thr_similar: float,
    thr_related: float,
    lbl_near_duplicate: str,
    lbl_similar: str,
    lbl_related: str,
) -> dict[str, Any]:
    """Calcule les catégories de documents et le résumé statistique des similarités."""
    max_sim: dict[str, float] = {}
    for _p in pairs:
        _da, _db, _sc = _p["doc_a"], _p["doc_b"], _p["score"]
        if _sc > max_sim.get(_da, -1.0):
            max_sim[_da] = _sc
        if _sc > max_sim.get(_db, -1.0):
            max_sim[_db] = _sc

    cat_near_duplicate = sum(1 for d in docs if max_sim.get(d, 0) >= thr_near_duplicate)
    cat_similar = sum(1 for d in docs if thr_similar <= max_sim.get(d, 0) < thr_near_duplicate)
    cat_related = sum(1 for d in docs if thr_related <= max_sim.get(d, 0) < thr_similar)
    cat_independent = sum(1 for d in docs if max_sim.get(d, 0) < thr_related)
    independent_names = [d for d in docs if max_sim.get(d, 0) < thr_related]

    return {
        "computed_at": datetime.now(UTC).isoformat(),
        "pair_count": len(pairs),
        "total_docs": n,
        "near_duplicate": sum(1 for p in pairs if p["label"] == lbl_near_duplicate),
        "similar": sum(1 for p in pairs if p["label"] == lbl_similar),
        "related": sum(1 for p in pairs if p["label"] == lbl_related),
        "cat_near_duplicate": cat_near_duplicate,
        "cat_similar": cat_similar,
        "cat_related": cat_related,
        "cat_independent": cat_independent,
        "independent_doc_names": independent_names,
    }
