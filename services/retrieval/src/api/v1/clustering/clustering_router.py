"""ml-inference-service — endpoints /v1/clusters/*.

Même pattern DI edge=1 + functools.partial que embeddings_router.py/
similarity_router.py — handlers déclarés en fonctions top-level, jamais en
closures imbriquées dans register_clustering_routes (garde la complexité
cognitive de chaque handler indépendante de celle de la fonction englobante).

Pas de `from __future__ import annotations` ici — même raison que dans
embeddings_router.py : casse `typing.get_type_hints()` sur un handler
enregistré via `functools.partial`, FastAPI ne reconnaît plus `BackgroundTasks`
ni les corps Pydantic (422 au lieu du comportement attendu). Voir `CLAUDE.md`
§ Piège.
"""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException


@dataclass
class ClusteringRoutesConfig:
    """Dépendances des endpoints /clusters/* (edge=1 sur cluster_service)."""

    embeddings_path: Path
    encoding: str
    file_clusters: str
    file_umap_2d: str
    build_clusters_fn: Callable[[], None]
    clust_lock: threading.Lock
    clust_state: dict[str, Any]


def _build_clusters_handler(
    cfg: ClusteringRoutesConfig, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    """Lance le clustering HDBSCAN + labels c-TF-IDF + UMAP 2D (tâche asynchrone)."""
    with cfg.clust_lock:
        if cfg.clust_state["status"] == "running":
            raise HTTPException(status_code=409, detail="Clustering déjà en cours.")
    background_tasks.add_task(cfg.build_clusters_fn)
    return {"message": "Clustering lancé.", "status": "running"}


def _get_clusters_status_handler(cfg: ClusteringRoutesConfig) -> dict[str, Any]:
    """Retourne l'état du clustering en cours ou du dernier run."""
    with cfg.clust_lock:
        return dict(cfg.clust_state)


def _get_clusters_result_handler(cfg: ClusteringRoutesConfig) -> dict[str, Any]:
    """Retourne le résultat du clustering (clusters + labels + docs)."""
    path = (cfg.embeddings_path / cfg.file_clusters).resolve()
    if not path.exists():
        return {"available": False, "clusters": [], "noise": []}
    data = json.loads(path.read_text(encoding=cfg.encoding))
    return {"available": True, **data}


def _get_umap_points_handler(cfg: ClusteringRoutesConfig) -> dict[str, Any]:
    """Retourne les points UMAP 2D pour le scatter plot."""
    path = (cfg.embeddings_path / cfg.file_umap_2d).resolve()
    if not path.exists():
        return {"available": False, "points": []}
    data = json.loads(path.read_text(encoding=cfg.encoding))
    return {"available": True, **data}


def register_clustering_routes(router: APIRouter, cfg: ClusteringRoutesConfig) -> None:
    """Enregistre les routes /clusters/* sur router."""
    router.add_api_route("/clusters/build", partial(_build_clusters_handler, cfg), methods=["POST"])
    router.add_api_route(
        "/clusters/status", partial(_get_clusters_status_handler, cfg), methods=["GET"]
    )
    router.add_api_route(
        "/clusters/result", partial(_get_clusters_result_handler, cfg), methods=["GET"]
    )
    router.add_api_route("/clusters/umap", partial(_get_umap_points_handler, cfg), methods=["GET"])
