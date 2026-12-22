"""Calcul de la similarité cosine par blocs entre embeddings (background task)."""

from __future__ import annotations

import csv
import json
import threading
from typing import Any

import numpy as np

from src.api.v1.similarity.similarity_config import (
    _EMBEDDINGS_PATH,
    _ENCODING,
    _FILE_SIM_CSV,
    _LBL_NEAR_DUPLICATE,
    _LBL_RELATED,
    _LBL_SIMILAR,
    _THR_NEAR_DUPLICATE,
    _THR_RELATED,
    _THR_SIMILAR,
)
from src.api.v1.similarity.similarity_summary_utils import build_similarity_summary

Pair = dict[str, Any]


def top_connected_subset(
    embeds: np.ndarray, docs: list[str], max_docs: int
) -> tuple[list[str], np.ndarray]:
    """Sous-matrice des max_docs documents les plus connectés (score de similarité max)."""
    norms = np.linalg.norm(embeds, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    normed = embeds / norms
    all_sims = normed @ normed.T
    np.fill_diagonal(all_sims, 0.0)

    max_sims = all_sims.max(axis=1)
    cap = min(max_docs, len(docs))
    top_idx = np.argsort(-max_sims)[:cap]

    sub_docs = [docs[i] for i in top_idx]
    sub_sims = all_sims[np.ix_(top_idx, top_idx)]
    np.fill_diagonal(sub_sims, 1.0)
    return sub_docs, sub_sims


# ── État partagé du calcul de similarité ─────────────────────────────────────
_sim_state: dict[str, Any] = {
    "status": "idle",  # idle | running | done | error
    "progress": 0,
    "step": "",
    "error": None,
    "computed_at": None,
    "pair_count": 0,
}
_sim_lock = threading.Lock()


def _label(score: float) -> str:
    """Retourne le label de similarité ('near_duplicate', 'similar', 'related')."""
    if score >= _THR_NEAR_DUPLICATE:
        return _LBL_NEAR_DUPLICATE
    if score >= _THR_SIMILAR:
        return _LBL_SIMILAR
    return _LBL_RELATED


def _add_pair_if_similar(
    sims: np.ndarray, li: int, gi: int, gj: int, docs: list[str], pairs: list[Pair]
) -> None:
    """Ajoute une paire à `pairs` si le score cosine dépasse le seuil bas."""
    score = float(sims[li, gj])
    if score < _THR_RELATED:
        return
    pairs.append(
        {
            "score": round(score, 4),
            "label": _label(score),
            "doc_a": docs[gi],
            "doc_b": docs[gj],
        }
    )


def _collect_pairs(normed: np.ndarray, n: int, docs: list[str]) -> list[Pair]:
    """Itère sur le triangle supérieur de la matrice cosine (blocs de 64) et collecte les paires."""
    block = 64
    pairs: list[Pair] = []
    for i in range(0, n, block):
        i_end = min(i + block, n)
        sims = normed[i:i_end] @ normed.T  # (block, N)
        for li, gi in enumerate(range(i, i_end)):
            for gj in range(gi + 1, n):  # triangle supérieur uniquement
                _add_pair_if_similar(sims, li, gi, gj, docs, pairs)
        pct = 20 + int((i_end / n) * 70)
        with _sim_lock:
            _sim_state.update(progress=pct, step=f"Bloc {i_end}/{n} traité…")
    return pairs


def _compute_similarity() -> None:
    """Calcule la matrice cosine par blocs et sauvegarde CSV + JSON + summary (background task)."""
    try:
        with _sim_lock:
            _sim_state.update(
                status="running", progress=0, step="Chargement des embeddings…", error=None
            )

        npy_path = (_EMBEDDINGS_PATH / "embeddings.npy").resolve()
        mapping_path = (_EMBEDDINGS_PATH / "mapping.json").resolve()

        if not npy_path.exists() or not mapping_path.exists():
            raise FileNotFoundError("Embeddings introuvables — lancez d'abord la vectorisation.")

        embeddings = np.load(npy_path).astype(np.float32)
        mapping = json.loads(mapping_path.read_text(encoding=_ENCODING))
        docs = mapping["docs"]
        n = len(docs)

        with _sim_lock:
            _sim_state.update(progress=10, step=f"Normalisation de {n} vecteurs…")

        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        normed = embeddings / norms

        with _sim_lock:
            _sim_state.update(progress=20, step="Calcul de la matrice cosine…")

        pairs = _collect_pairs(normed, n, docs)
        pairs.sort(key=lambda p: -p["score"])

        with _sim_lock:
            _sim_state.update(progress=92, step="Sauvegarde CSV…")

        out_dir = _EMBEDDINGS_PATH.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        fieldnames = ["score", "label", "doc_a", "doc_b"]
        with open(out_dir / _FILE_SIM_CSV, "w", newline="", encoding=_ENCODING) as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(pairs)

        summary = build_similarity_summary(
            pairs,
            docs,
            n,
            _THR_NEAR_DUPLICATE,
            _THR_SIMILAR,
            _THR_RELATED,
            _LBL_NEAR_DUPLICATE,
            _LBL_SIMILAR,
            _LBL_RELATED,
        )
        (out_dir / "similarity_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding=_ENCODING
        )

        json_pairs: list[Pair] = []
        for _lbl in (_LBL_NEAR_DUPLICATE, _LBL_SIMILAR, _LBL_RELATED):
            _subset = [p for p in pairs if p["label"] == _lbl]
            json_pairs.extend(_subset[:2000])
        (out_dir / "similarity_pairs.json").write_text(
            json.dumps(json_pairs, ensure_ascii=False), encoding=_ENCODING
        )

        with _sim_lock:
            _sim_state.update(
                status="done",
                progress=100,
                step=f"Terminé — {len(pairs)} paires ≥ {_THR_RELATED}",
                computed_at=summary["computed_at"],
                pair_count=len(pairs),
            )

    except Exception as exc:  # noqa: BLE001
        with _sim_lock:
            _sim_state.update(status="error", step="Erreur", error=str(exc))
