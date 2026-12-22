"""Utilitaires pour le clustering HDBSCAN : UMAP, HDBSCAN, chargement des textes, objets cluster.

L'analyse textuelle (mots-clés c-TF-IDF, score de cohérence) vit dans
cluster_keywords_utils.py (découpé le 2026-10-13), dont ce module est le seul
importeur.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from src.api.v1.clustering.cluster_config import (
    _DATA_PROCESSED_PATH,
    _EMBEDDINGS_PATH,
    _ENCODING,
    _FILE_CLUSTERS,
    _FILE_UMAP_2D,
    _HDBSCAN_METHOD,
    _HDBSCAN_MIN_CLUSTER_SIZE,
    _HDBSCAN_MIN_SAMPLES,
    _UMAP_N_COMPONENTS,
)
from src.api.v1.clustering.cluster_keywords_utils import _cluster_tfidf, _coherence_score

# Ré-export explicite vers cluster_service.py : sous mypy strict
# (implicit_reexport=False), un nom importé n'est visible depuis un 3e module
# que s'il figure dans __all__ (ou via "import X as X") — même s'il est aussi
# utilisé localement dans ce fichier, comme _ENCODING/_HDBSCAN_*.
__all__ = [
    "_DATA_PROCESSED_PATH",
    "_EMBEDDINGS_PATH",
    "_ENCODING",
    "_FILE_CLUSTERS",
    "_FILE_UMAP_2D",
    "_HDBSCAN_METHOD",
    "_HDBSCAN_MIN_CLUSTER_SIZE",
    "_HDBSCAN_MIN_SAMPLES",
    "_UMAP_N_COMPONENTS",
    "_build_cluster_objects",
    "_load_processed_texts",
    "_run_hdbscan",
    "_run_umap",
]


def _run_umap(embeddings: np.ndarray, n_components: int) -> np.ndarray:
    """Réduit les embeddings en n_components dimensions via UMAP."""
    from umap import UMAP  # noqa: PLC0415

    reducer = UMAP(
        n_components=n_components,
        metric="cosine",
        random_state=42,
        n_jobs=1,
        low_memory=True,
    )
    reduced: np.ndarray = reducer.fit_transform(embeddings)
    return reduced


def _run_hdbscan(reduced: np.ndarray) -> np.ndarray:
    """Applique HDBSCAN sur les embeddings réduits. Retourne les labels (-1 = bruit)."""
    from sklearn.cluster import HDBSCAN  # noqa: PLC0415

    clusterer = HDBSCAN(
        min_cluster_size=_HDBSCAN_MIN_CLUSTER_SIZE,
        min_samples=_HDBSCAN_MIN_SAMPLES,
        metric="euclidean",
        cluster_selection_method=_HDBSCAN_METHOD,
    )
    labels: np.ndarray = clusterer.fit_predict(reduced)
    return labels


def _load_processed_texts(docs: list[str]) -> dict[str, str]:
    """Charge les textes nettoyés depuis processed/ pour chaque doc (fallback : chaîne vide)."""
    proc_dir = _DATA_PROCESSED_PATH.resolve()
    texts: dict[str, str] = {}
    for doc in docs:
        path = proc_dir / f"{doc}.txt"
        texts[doc] = path.read_text(encoding=_ENCODING, errors="ignore") if path.exists() else ""
    return texts


def _build_cluster_objects(
    labels: np.ndarray,
    docs: list[str],
    texts: dict[str, str],
    umap_2d: np.ndarray,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    """Construit les objets cluster, la liste bruit et les points UMAP 2D.

    Retourne (clusters, noise_docs, umap_points).
    """
    unique = sorted(set(labels.tolist()))
    cluster_ids = [c for c in unique if c != -1]

    all_cluster_texts = [
        [texts[docs[i]] for i, lbl in enumerate(labels.tolist()) if lbl == cid]
        for cid in cluster_ids
    ]

    clusters: list[dict[str, Any]] = []
    for cid in cluster_ids:
        doc_indices = [i for i, lbl in enumerate(labels.tolist()) if lbl == cid]
        cluster_docs = [docs[i] for i in doc_indices]
        cluster_texts_list = [texts[d] for d in cluster_docs]
        keywords = _cluster_tfidf(cluster_texts_list, all_cluster_texts)
        clusters.append(
            {
                "id": cid,
                "label": " ".join(keywords) if keywords else f"Cluster {cid}",
                "keywords": keywords,
                "doc_count": len(cluster_docs),
                "coherence_score": _coherence_score(cluster_docs),
                "docs": cluster_docs,
            }
        )

    noise_docs = [docs[i] for i, lbl in enumerate(labels.tolist()) if lbl == -1]

    doc_cluster: dict[str, int] = {docs[i]: int(labels[i]) for i in range(len(docs))}
    cluster_label_map = {c["id"]: c["label"] for c in clusters}

    umap_points = []
    for i, name in enumerate(docs):
        cid_val = doc_cluster[name]
        umap_points.append(
            {
                "name": name,
                "x": round(float(umap_2d[i, 0]), 4),
                "y": round(float(umap_2d[i, 1]), 4),
                "cluster_id": cid_val,
                "cluster_label": cluster_label_map.get(cid_val, "Bruit")
                if cid_val != -1
                else "Bruit",
            }
        )

    return clusters, noise_docs, umap_points
