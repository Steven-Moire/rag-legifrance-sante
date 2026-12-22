"""ml-inference-service — endpoints /v1/embeddings/*.

Pattern DI edge=1 : EmbeddingsRoutesConfig regroupe tout ce dont les
endpoints ont besoin (chemins + fonctions + état partagé) dans UNE instance
construite par router.py, seul importeur de build_service.py/encode_service.py.
Les endpoints lisent cfg.xxx à CHAQUE appel (seul l'objet cfg est lié par
functools.partial, jamais ses valeurs), pour rester patchables par les tests
après la composition des routes.

Endpoints déclarés en fonctions top-level (pas en closures imbriquées dans
register_embeddings_routes) et liées via functools.partial — évite qu'un
register_*_routes() avec N closures imbriquées fasse remonter la complexité
cognitive de CHAQUE closure dans le score de la fonction englobante.

Pas de `from __future__ import annotations` ici, contrairement à la
convention du reste du repo — PEP 563 transforme les annotations en chaînes,
que FastAPI résout via `typing.get_type_hints()`. Cet appel échoue
silencieusement sur un objet `functools.partial` (pas de `__globals__`
exploitable), et FastAPI retombe sur un paramètre scalaire de requête pour
tout type non trivial (`BackgroundTasks`, corps Pydantic) → 422 au lieu du
comportement attendu. Bug réel trouvé et corrigé le 2026-10-02 (13 tests en
échec) — reproduit isolément avant fix, voir `CLAUDE.md` § Piège. Garder les
annotations non postposées (objets vivants au moment de la définition) tant
que ce fichier enregistre des routes via `partial`.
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
from pydantic import BaseModel

_MSG_EMBED_NA = "Embeddings non disponibles."


@dataclass
class EmbeddingsRoutesConfig:
    """Dépendances des endpoints /embeddings/* (edge=1 sur build_service/encode_service)."""

    embeddings_path: Path
    data_processed_path: Path
    encoding: str
    file_embeddings: str
    file_mapping: str
    lock: threading.Lock
    state: dict[str, Any]
    build_embeddings_fn: Callable[[], None]
    encode_texts_fn: Callable[[list[str], str], list[list[float]]]


class _DeleteDocsRequest(BaseModel):
    """Corps de la requête DELETE /embeddings/docs — liste de noms de documents à supprimer."""

    names: list[str]


class _EncodeRequest(BaseModel):
    """Corps de la requête POST /embeddings/encode."""

    texts: list[str]
    prefix: str = "query"


def _build_embeddings_handler(
    cfg: EmbeddingsRoutesConfig, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    """Lance la vectorisation de tous les textes source (tâche asynchrone)."""
    with cfg.lock:
        if cfg.state["status"] == "running":
            raise HTTPException(status_code=409, detail="Build déjà en cours.")
    background_tasks.add_task(cfg.build_embeddings_fn)
    return {"message": "Build lancé.", "status": "running"}


def _get_status_handler(cfg: EmbeddingsRoutesConfig) -> dict[str, Any]:
    """Retourne l'état du build en cours ou du dernier build."""
    with cfg.lock:
        return dict(cfg.state)


def _get_info_handler(cfg: EmbeddingsRoutesConfig) -> dict[str, Any]:
    """Retourne les métadonnées du dernier jeu d'embeddings produit."""
    mapping_path = (cfg.embeddings_path / cfg.file_mapping).resolve()
    npy_path = (cfg.embeddings_path / cfg.file_embeddings).resolve()

    if not mapping_path.exists():
        return {"available": False, "message": "Aucun embedding généré pour l'instant."}

    mapping = json.loads(mapping_path.read_text(encoding=cfg.encoding))
    size_mb = round(npy_path.stat().st_size / 1024 / 1024, 1) if npy_path.exists() else None
    return {
        "available": True,
        "model": mapping.get("model"),
        "built_at": mapping.get("built_at"),
        "doc_count": mapping.get("doc_count"),
        "embedding_size_mb": size_mb,
    }


def _get_processed_text_handler(cfg: EmbeddingsRoutesConfig, filename: str) -> dict[str, Any]:
    """Retourne le texte nettoyé d'un document (couche processed) pour audit."""
    safe = filename.replace("/", "").replace("..", "")
    txt_path = (cfg.data_processed_path / safe).resolve()
    proc_base = cfg.data_processed_path.resolve()
    if not str(txt_path).startswith(str(proc_base)):
        raise HTTPException(status_code=400, detail="Nom de fichier invalide.")
    if not txt_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"'{filename}' absent de processed/ — relancez le build.",
        )
    text = txt_path.read_text(encoding=cfg.encoding)
    return {"filename": safe, "word_count": len(text.split()), "text": text}


def _delete_embedding_docs_handler(
    cfg: EmbeddingsRoutesConfig, body: _DeleteDocsRequest
) -> dict[str, Any]:
    """Supprime les documents listés du jeu d'embeddings (embeddings.npy + mapping.json)."""
    names_to_delete = set(body.names)
    if not names_to_delete:
        raise HTTPException(status_code=400, detail="Aucun nom fourni.")

    with cfg.lock:
        if cfg.state["status"] == "running":
            raise HTTPException(status_code=409, detail="Build en cours — réessayez après.")

    npy_path = (cfg.embeddings_path / cfg.file_embeddings).resolve()
    mapping_path = (cfg.embeddings_path / cfg.file_mapping).resolve()

    if not npy_path.exists() or not mapping_path.exists():
        raise HTTPException(status_code=404, detail=_MSG_EMBED_NA)

    mapping = json.loads(mapping_path.read_text(encoding=cfg.encoding))
    docs = mapping["docs"]
    keep_idx = [i for i, name in enumerate(docs) if name not in names_to_delete]
    deleted = len(docs) - len(keep_idx)

    if deleted == 0:
        return {"deleted": 0, "remaining": len(docs)}

    embeddings = np.load(npy_path).astype(np.float32)
    np.save(npy_path, embeddings[keep_idx])
    mapping["docs"] = [docs[i] for i in keep_idx]
    mapping["doc_count"] = len(keep_idx)
    mapping_path.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding=cfg.encoding
    )
    return {"deleted": deleted, "remaining": len(keep_idx)}


def _get_viz_handler(cfg: EmbeddingsRoutesConfig, dims: int = 2) -> dict[str, Any]:
    """Retourne la projection PCA (2D ou 3D) des embeddings pour visualisation."""
    if dims not in (2, 3):
        raise HTTPException(status_code=400, detail="dims doit valoir 2 ou 3.")

    npy_path = (cfg.embeddings_path / cfg.file_embeddings).resolve()
    mapping_path = (cfg.embeddings_path / cfg.file_mapping).resolve()

    if not npy_path.exists() or not mapping_path.exists():
        raise HTTPException(status_code=404, detail=_MSG_EMBED_NA)

    embeddings = np.load(npy_path).astype(np.float32)
    mapping = json.loads(mapping_path.read_text(encoding=cfg.encoding))
    docs = mapping["docs"]

    centered = embeddings - embeddings.mean(axis=0)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    coords = (centered @ vt[:dims].T).tolist()

    points = [
        {"name": name, "coords": [round(c, 4) for c in coords[i]]} for i, name in enumerate(docs)
    ]
    return {"points": points, "doc_count": len(docs), "dims": dims}


def _encode_endpoint_handler(cfg: EmbeddingsRoutesConfig, body: _EncodeRequest) -> dict[str, Any]:
    """Encode une liste de textes courts et retourne leurs vecteurs.

    Limite : 500 textes par appel. Modèle chargé sur CPU, caché entre les appels.
    """
    if not body.texts:
        return {"vectors": [], "count": 0}
    try:
        vectors = cfg.encode_texts_fn(body.texts, body.prefix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"vectors": vectors, "count": len(vectors)}


def register_embeddings_routes(router: APIRouter, cfg: EmbeddingsRoutesConfig) -> None:
    """Enregistre les routes /embeddings/* sur router."""
    router.add_api_route(
        "/embeddings/build", partial(_build_embeddings_handler, cfg), methods=["POST"]
    )
    router.add_api_route("/embeddings/status", partial(_get_status_handler, cfg), methods=["GET"])
    router.add_api_route("/embeddings/info", partial(_get_info_handler, cfg), methods=["GET"])
    router.add_api_route(
        "/embeddings/processed/{filename}",
        partial(_get_processed_text_handler, cfg),
        methods=["GET"],
    )
    router.add_api_route(
        "/embeddings/docs", partial(_delete_embedding_docs_handler, cfg), methods=["DELETE"]
    )
    router.add_api_route("/embeddings/viz", partial(_get_viz_handler, cfg), methods=["GET"])
    router.add_api_route(
        "/embeddings/encode", partial(_encode_endpoint_handler, cfg), methods=["POST"]
    )
