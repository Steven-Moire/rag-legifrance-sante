"""ml-inference-service — endpoints /v1/passages/* (retrieval par passage, base d'un RAG).

POST /passages/index  : réindexation complète en tâche de fond (409 si déjà en cours)
GET  /passages/status : état de la dernière indexation + nombre de passages indexés
POST /passages/search : question -> top_k passages (document, position, texte, score)

Même pattern DI edge=1 + functools.partial que embeddings_router.py : tout ce
dont les endpoints ont besoin (stockage, encodeur, tâche d'indexation, état)
est dans PassagesRoutesConfig, construite par router.py et lue à chaque appel.

Pas de `from __future__ import annotations` ici — même raison que dans
embeddings_router.py : casse `typing.get_type_hints()` sur un handler
enregistré via `functools.partial` (BackgroundTasks et corps Pydantic ne
seraient plus reconnus -> 422).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from src.api.v1.passages.passages_model import SearchHit, VectorStore


@dataclass
class PassagesRoutesConfig:
    """Dépendances des endpoints /passages/* (injectées par router.py)."""

    store: VectorStore
    index_fn: Callable[[], None]
    search_fn: Callable[[str, int], list[SearchHit]]
    lock: threading.Lock
    state: dict[str, Any]
    top_k_max: int
    query_max_chars: int


class _SearchRequest(BaseModel):
    """Corps de POST /passages/search."""

    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1)


def _index_handler(cfg: PassagesRoutesConfig, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Lance la réindexation complète des passages (tâche de fond)."""
    with cfg.lock:
        if cfg.state["status"] == "running":
            raise HTTPException(status_code=409, detail="Indexation déjà en cours.")
        cfg.state.update(status="running", step="En file d'attente…", error=None)
    background_tasks.add_task(cfg.index_fn)
    return {"message": "Indexation lancée.", "status": "running"}


def _status_handler(cfg: PassagesRoutesConfig) -> dict[str, Any]:
    """État de l'indexation et nombre de passages actuellement indexés."""
    with cfg.lock:
        state = dict(cfg.state)
    try:
        state["indexed"] = cfg.store.count()
    except Exception as exc:  # noqa: BLE001
        state["indexed"] = None
        state["store_error"] = str(exc)
    return state


def _search_handler(cfg: PassagesRoutesConfig, body: _SearchRequest) -> dict[str, Any]:
    """Retourne les passages les plus proches de la question."""
    if len(body.query) > cfg.query_max_chars:
        raise HTTPException(
            status_code=422, detail=f"Question trop longue (> {cfg.query_max_chars} caractères)."
        )
    top_k = min(body.top_k, cfg.top_k_max)
    hits = cfg.search_fn(body.query, top_k)
    return {
        "query": body.query,
        "top_k": top_k,
        "results": [
            {"doc": h.doc, "chunk_index": h.chunk_index, "text": h.text, "score": h.score}
            for h in hits
        ],
    }


def register_passages_routes(router: APIRouter, cfg: PassagesRoutesConfig) -> None:
    """Enregistre les routes /passages/* sur router."""
    router.add_api_route("/passages/index", partial(_index_handler, cfg), methods=["POST"])
    router.add_api_route("/passages/status", partial(_status_handler, cfg), methods=["GET"])
    router.add_api_route("/passages/search", partial(_search_handler, cfg), methods=["POST"])
