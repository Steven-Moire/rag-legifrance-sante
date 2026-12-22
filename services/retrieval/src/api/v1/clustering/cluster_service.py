"""Clustering HDBSCAN + labels c-TF-IDF + UMAP 2D (background task)."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from typing import Any

import numpy as np

from src.api.v1.clustering.cluster_utils import (
    _EMBEDDINGS_PATH,
    _ENCODING,
    _FILE_CLUSTERS,
    _FILE_UMAP_2D,
    _HDBSCAN_METHOD,
    _HDBSCAN_MIN_CLUSTER_SIZE,
    _HDBSCAN_MIN_SAMPLES,
    _UMAP_N_COMPONENTS,
    _build_cluster_objects,
    _load_processed_texts,
    _run_hdbscan,
    _run_umap,
)

# ── État partagé du clustering ─────────────────────────────────────────────
_clust_state: dict[str, Any] = {
    "status": "idle",  # idle | running | done | error
    "progress": 0,
    "step": "",
    "error": None,
    "built_at": None,
    "n_clusters": 0,
    "n_noise": 0,
}
_clust_lock = threading.Lock()


def _update_clust(**kwargs: Any) -> None:
    """Met à jour _clust_state de façon thread-safe."""
    with _clust_lock:
        _clust_state.update(kwargs)


def _build_clusters() -> None:
    """UMAP 15D → HDBSCAN → c-TF-IDF + UMAP 2D (background task)."""
    try:
        _update_clust(status="running", progress=0, step="Chargement des embeddings…", error=None)

        npy_path = (_EMBEDDINGS_PATH / "embeddings.npy").resolve()
        mapping_path = (_EMBEDDINGS_PATH / "mapping.json").resolve()

        if not npy_path.exists() or not mapping_path.exists():
            raise FileNotFoundError("Embeddings introuvables — lancez d'abord la vectorisation.")

        embeddings = np.load(npy_path).astype(np.float32)
        mapping = json.loads(mapping_path.read_text(encoding=_ENCODING))
        docs = mapping["docs"]

        _update_clust(
            progress=5, step=f"{len(docs)} vecteurs — réduction UMAP {_UMAP_N_COMPONENTS}D…"
        )

        reduced_nd = _run_umap(embeddings, _UMAP_N_COMPONENTS)
        _update_clust(progress=45, step="HDBSCAN clustering…")

        labels = _run_hdbscan(reduced_nd)
        n_clusters = len(set(labels.tolist()) - {-1})
        n_noise = int((labels == -1).sum())

        _update_clust(
            progress=60,
            step=f"{n_clusters} clusters, {n_noise} docs bruit — UMAP 2D…",
        )

        reduced_2d = _run_umap(embeddings, 2)
        _update_clust(progress=75, step="Labels c-TF-IDF…")

        texts = _load_processed_texts(docs)
        clusters, noise_docs, umap_points = _build_cluster_objects(labels, docs, texts, reduced_2d)

        _update_clust(progress=90, step="Sauvegarde clusters.json + umap_2d.json…")

        out_dir = _EMBEDDINGS_PATH.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        built_at = datetime.now(UTC).isoformat()

        cluster_data = {
            "built_at": built_at,
            "doc_count": len(docs),
            "n_clusters": n_clusters,
            "n_noise": n_noise,
            "params": {
                "min_cluster_size": _HDBSCAN_MIN_CLUSTER_SIZE,
                "min_samples": _HDBSCAN_MIN_SAMPLES,
                "umap_components": _UMAP_N_COMPONENTS,
                "cluster_selection_method": _HDBSCAN_METHOD,
            },
            "clusters": clusters,
            "noise": noise_docs,
        }
        (out_dir / _FILE_CLUSTERS).write_text(
            json.dumps(cluster_data, ensure_ascii=False, indent=2), encoding=_ENCODING
        )
        (out_dir / _FILE_UMAP_2D).write_text(
            json.dumps({"points": umap_points, "doc_count": len(umap_points)}, ensure_ascii=False),
            encoding=_ENCODING,
        )

        _update_clust(
            status="done",
            progress=100,
            step=f"Terminé — {n_clusters} clusters, {n_noise} bruit.",
            built_at=built_at,
            n_clusters=n_clusters,
            n_noise=n_noise,
        )

    except Exception as exc:  # noqa: BLE001
        _update_clust(status="error", step="Erreur", error=str(exc))
