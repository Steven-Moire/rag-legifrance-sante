"""Indexation par passage et recherche question -> passages (cœur du retrieval RAG).

Contrairement à embeddings/build_service.py (un vecteur moyen par document,
pour la similarité et le clustering), chaque passage garde ici son propre
vecteur : c'est ce qui permet de retrouver l'extrait précis qui répond à une
question. Encodeur, stockage et lecture des textes sont injectés par router.py
(R12) — ce module n'importe ni le modèle ni Qdrant.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from src.api.v1.passages.chunking_utils import chunk_text
from src.api.v1.passages.passages_model import Passage, SearchHit, VectorStore

EncodeFn = Callable[[list[str], str], list[list[float]]]

_index_lock = threading.Lock()
_index_state: dict[str, Any] = {
    "status": "idle",  # idle | running | done | error
    "step": "",
    "error": None,
    "doc_count": 0,
    "passage_count": 0,
    "indexed_at": None,
}


def _update(**kwargs: Any) -> None:
    """Met à jour l'état d'indexation sous verrou."""
    with _index_lock:
        _index_state.update(kwargs)


def build_passages(
    texts: dict[str, str], encode_fn: EncodeFn, chunk_words: int, overlap: int, batch: int
) -> list[Passage]:
    """Découpe chaque document en passages et les encode (préfixe E5 'passage')."""
    pending = [
        (doc, i, chunk)
        for doc, text in sorted(texts.items())
        for i, chunk in enumerate(chunk_text(text, chunk_words, overlap))
    ]
    passages: list[Passage] = []
    for start in range(0, len(pending), batch):
        part = pending[start : start + batch]
        vectors = encode_fn([chunk for _, _, chunk in part], "passage")
        passages.extend(
            Passage(doc=doc, chunk_index=i, text=chunk, vector=vec)
            for (doc, i, chunk), vec in zip(part, vectors, strict=True)
        )
    return passages


def run_indexing(
    load_texts_fn: Callable[[], dict[str, str]],
    encode_fn: EncodeFn,
    store: VectorStore,
    chunk_words: int,
    overlap: int,
    batch: int,
) -> None:
    """Réindexation complète (tâche de fond) : vide l'index puis le reconstruit."""
    _update(status="running", step="Lecture des textes…", error=None)
    try:
        texts = load_texts_fn()
        if not texts:
            raise ValueError("aucun texte à indexer — lancer d'abord POST /v1/embeddings/build")
        _update(step=f"{len(texts)} documents — découpage et encodage…")
        passages = build_passages(texts, encode_fn, chunk_words, overlap, batch)
        _update(step=f"{len(passages)} passages — écriture de l'index…")
        store.reset()
        store.upsert(passages)
        _update(
            status="done",
            step="Terminé",
            doc_count=len(texts),
            passage_count=len(passages),
            indexed_at=datetime.now(UTC).isoformat(),
        )
    except Exception as exc:  # noqa: BLE001
        _update(status="error", step="Erreur", error=str(exc))


def search_passages(
    query: str, top_k: int, encode_fn: EncodeFn, store: VectorStore
) -> list[SearchHit]:
    """Encode la question (préfixe E5 'query') et retourne les top_k passages."""
    vector = encode_fn([query], "query")[0]
    return store.search(vector, top_k)
