"""ml-inference-service — endpoints /v1/similarity/*.

Même pattern DI edge=1 + functools.partial que embeddings_router.py — voir
ce fichier pour le détail (SimilarityRoutesConfig, patchabilité des tests).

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

import numpy as np
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse

_MSG_EMBED_NA = "Embeddings non disponibles."


@dataclass
class SimilarityRoutesConfig:
    """Dépendances des endpoints /similarity/* (edge=1 sur similarity_service)."""

    embeddings_path: Path
    encoding: str
    file_embeddings: str
    file_mapping: str
    file_sim_csv: str
    compute_similarity_fn: Callable[[], None]
    sim_lock: threading.Lock
    sim_state: dict[str, Any]
    top_connected_subset_fn: Callable[[np.ndarray, list[str], int], tuple[list[str], np.ndarray]]


def _compute_similarity_handler(
    cfg: SimilarityRoutesConfig, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    """Lance le calcul de la matrice de similarité cosine (tâche asynchrone)."""
    with cfg.sim_lock:
        if cfg.sim_state["status"] == "running":
            raise HTTPException(status_code=409, detail="Calcul déjà en cours.")
    background_tasks.add_task(cfg.compute_similarity_fn)
    return {"message": "Calcul lancé.", "status": "running"}


def _get_similarity_status_handler(cfg: SimilarityRoutesConfig) -> dict[str, Any]:
    """Retourne l'état du calcul en cours ou du dernier calcul."""
    with cfg.sim_lock:
        return dict(cfg.sim_state)


def _get_similarity_pairs_handler(
    cfg: SimilarityRoutesConfig, label: str = "", limit: int = 500
) -> dict[str, Any]:
    """Retourne les paires de similarité (filtrables par label)."""
    json_path = (cfg.embeddings_path / "similarity_pairs.json").resolve()
    summary_path = (cfg.embeddings_path / "similarity_summary.json").resolve()

    if not json_path.exists():
        return {"available": False, "pairs": [], "summary": {}}

    pairs = json.loads(json_path.read_text(encoding=cfg.encoding))
    summary = (
        json.loads(summary_path.read_text(encoding=cfg.encoding)) if summary_path.exists() else {}
    )
    if label:
        pairs = [p for p in pairs if p["label"] == label]
    return {"available": True, "pairs": pairs[:limit], "summary": summary}


def _get_heatmap_handler(cfg: SimilarityRoutesConfig, max_docs: int = 60) -> dict[str, Any]:
    """Retourne la sous-matrice de similarité des docs les plus connectés (heatmap)."""
    npy_path = (cfg.embeddings_path / cfg.file_embeddings).resolve()
    mapping_path = (cfg.embeddings_path / cfg.file_mapping).resolve()

    if not npy_path.exists() or not mapping_path.exists():
        raise HTTPException(status_code=404, detail=_MSG_EMBED_NA)

    mapping = json.loads(mapping_path.read_text(encoding=cfg.encoding))
    docs = mapping["docs"]
    embeds = np.load(npy_path).astype(np.float32)

    sub_docs, sub_sims = cfg.top_connected_subset_fn(embeds, docs, max_docs)

    return {
        "z": [[round(float(v), 4) for v in row] for row in sub_sims],
        "labels": [d[:40] for d in sub_docs],
        "doc_names": sub_docs,
        "n": len(sub_docs),
    }


def _download_similarity_csv_handler(cfg: SimilarityRoutesConfig) -> FileResponse:
    """Télécharge le CSV complet des paires de similarité."""
    csv_path = (cfg.embeddings_path / cfg.file_sim_csv).resolve()
    if not csv_path.exists():
        raise HTTPException(
            status_code=404,
            detail="CSV non disponible — lancez le calcul d'abord.",
        )
    return FileResponse(path=str(csv_path), media_type="text/csv", filename=cfg.file_sim_csv)


def register_similarity_routes(router: APIRouter, cfg: SimilarityRoutesConfig) -> None:
    """Enregistre les routes /similarity/* sur router."""
    router.add_api_route(
        "/similarity/compute", partial(_compute_similarity_handler, cfg), methods=["POST"]
    )
    router.add_api_route(
        "/similarity/status", partial(_get_similarity_status_handler, cfg), methods=["GET"]
    )
    router.add_api_route(
        "/similarity/pairs", partial(_get_similarity_pairs_handler, cfg), methods=["GET"]
    )
    router.add_api_route("/similarity/heatmap", partial(_get_heatmap_handler, cfg), methods=["GET"])
    router.add_api_route(
        "/similarity/csv", partial(_download_similarity_csv_handler, cfg), methods=["GET"]
    )
