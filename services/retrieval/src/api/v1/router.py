"""ml-inference-service — routes v1 (composition des 4 sous-routeurs par domaine).

Ce fichier est le seul importeur cross-thème de build_service.py/
cluster_service.py/similarity_service.py/encode_service.py (edge=1, cf.
.claude/rules/python/import_cascade.md R12), et injecte les configs
partagées (_EMBED_CFG/_SIM_CFG/_CLUST_CFG) aux 3 sous-routeurs — ce sont ces
objets que les tests patchent (ex. router._EMBED_CFG.embeddings_path).
"""

from __future__ import annotations

import os

from fastapi import APIRouter

# Bloquer tout appel réseau vers HuggingFace Hub — modèle chargé uniquement
# depuis le cache local. Doit être positionné avant tout import de
# sentence_transformers (chargé lazily dans la tâche).
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from src.api.v1.clustering.cluster_config import _FILE_CLUSTERS, _FILE_UMAP_2D  # noqa: E402
from src.api.v1.clustering.cluster_service import (  # noqa: E402
    _build_clusters,
    _clust_lock,
    _clust_state,
)
from src.api.v1.clustering.clustering_router import (  # noqa: E402
    ClusteringRoutesConfig,
    register_clustering_routes,
)
from src.api.v1.embeddings.build_config import (  # noqa: E402
    _DATA_PROCESSED_PATH,
    _EMBEDDINGS_PATH,
    _ENCODING,
    _FILE_EMBEDDINGS,
    _FILE_MAPPING,
)
from src.api.v1.embeddings.build_service import _build_embeddings, _lock, _state  # noqa: E402

# Ré-exports explicites vers tests (le "as X" satisfait ruff F401 et mypy
# implicit_reexport=False — cf. cluster_utils.py pour le même pattern).
from src.api.v1.embeddings.build_service import _save_embeddings as _save_embeddings  # noqa: E402
from src.api.v1.embeddings.build_service import _vectorize_doc as _vectorize_doc  # noqa: E402
from src.api.v1.embeddings.embeddings_router import (  # noqa: E402
    EmbeddingsRoutesConfig,
    register_embeddings_routes,
)
from src.api.v1.embeddings.encode_service import encode_texts  # noqa: E402
from src.api.v1.embeddings.text_cleanup_utils import _clean_text as _clean_text  # noqa: E402
from src.api.v1.passages.local_store_service import LocalVectorStore  # noqa: E402
from src.api.v1.passages.passages_config import (  # noqa: E402
    _CHUNK_OVERLAP,
    _CHUNK_WORDS,
    _ENCODE_BATCH,
    _PASSAGES_PATH,
    _QDRANT_COLLECTION,
    _QDRANT_URL,
    _QUERY_MAX_CHARS,
    _TOP_K_MAX,
)
from src.api.v1.passages.passages_model import SearchHit, VectorStore  # noqa: E402
from src.api.v1.passages.passages_router import (  # noqa: E402
    PassagesRoutesConfig,
    register_passages_routes,
)
from src.api.v1.passages.passages_service import (  # noqa: E402
    _index_lock,
    _index_state,
    run_indexing,
    search_passages,
)
from src.api.v1.passages.qdrant_store_service import QdrantVectorStore  # noqa: E402
from src.api.v1.similarity.similarity_config import _FILE_SIM_CSV  # noqa: E402
from src.api.v1.similarity.similarity_router import (  # noqa: E402
    SimilarityRoutesConfig,
    register_similarity_routes,
)
from src.api.v1.similarity.similarity_service import (  # noqa: E402
    _compute_similarity,
    _sim_lock,
    _sim_state,
    top_connected_subset,
)
from src.api.v1.similarity.similarity_service import _label as _label  # noqa: E402

api_router = APIRouter()

_EMBED_CFG = EmbeddingsRoutesConfig(
    embeddings_path=_EMBEDDINGS_PATH,
    data_processed_path=_DATA_PROCESSED_PATH,
    encoding=_ENCODING,
    file_embeddings=_FILE_EMBEDDINGS,
    file_mapping=_FILE_MAPPING,
    lock=_lock,
    state=_state,
    build_embeddings_fn=_build_embeddings,
    encode_texts_fn=encode_texts,
)
_SIM_CFG = SimilarityRoutesConfig(
    embeddings_path=_EMBEDDINGS_PATH,
    encoding=_ENCODING,
    file_embeddings=_FILE_EMBEDDINGS,
    file_mapping=_FILE_MAPPING,
    file_sim_csv=_FILE_SIM_CSV,
    compute_similarity_fn=_compute_similarity,
    sim_lock=_sim_lock,
    sim_state=_sim_state,
    top_connected_subset_fn=top_connected_subset,
)
_CLUST_CFG = ClusteringRoutesConfig(
    embeddings_path=_EMBEDDINGS_PATH,
    encoding=_ENCODING,
    file_clusters=_FILE_CLUSTERS,
    file_umap_2d=_FILE_UMAP_2D,
    build_clusters_fn=_build_clusters,
    clust_lock=_clust_lock,
    clust_state=_clust_state,
)


def _make_passage_store() -> VectorStore:
    """Qdrant si QDRANT_URL est défini, sinon stockage fichier local (sans infra)."""
    if _QDRANT_URL:
        return QdrantVectorStore(_QDRANT_URL, _QDRANT_COLLECTION)
    return LocalVectorStore(_PASSAGES_PATH, _ENCODING)


def _load_processed_texts() -> dict[str, str]:
    """Textes nettoyés (.txt) produits par le build d'embeddings, par nom de document."""
    folder = _DATA_PROCESSED_PATH.resolve()
    if not folder.exists():
        return {}
    return {f.stem: f.read_text(encoding=_ENCODING) for f in sorted(folder.glob("*.txt"))}


def _index_passages() -> None:
    """Tâche de fond : réindexe tous les passages dans le stockage courant."""
    run_indexing(
        _load_processed_texts,
        encode_texts,
        _PASSAGES_CFG.store,
        _CHUNK_WORDS,
        _CHUNK_OVERLAP,
        _ENCODE_BATCH,
    )


def _search(query: str, top_k: int) -> list[SearchHit]:
    """Recherche question -> passages dans le stockage courant."""
    return search_passages(query, top_k, encode_texts, _PASSAGES_CFG.store)


_PASSAGES_CFG = PassagesRoutesConfig(
    store=_make_passage_store(),
    index_fn=_index_passages,
    search_fn=_search,
    lock=_index_lock,
    state=_index_state,
    top_k_max=_TOP_K_MAX,
    query_max_chars=_QUERY_MAX_CHARS,
)

register_embeddings_routes(api_router, _EMBED_CFG)
register_similarity_routes(api_router, _SIM_CFG)
register_clustering_routes(api_router, _CLUST_CFG)
register_passages_routes(api_router, _PASSAGES_CFG)
