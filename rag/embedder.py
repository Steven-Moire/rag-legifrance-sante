"""Thin wrapper around sentence-transformers so tests can swap it for a fake."""
from functools import lru_cache

from . import config


class E5Embedder:
    def __init__(self, model_name: str = config.EMBED_MODEL):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode([config.PASSAGE_PREFIX + t for t in texts],
                                 normalize_embeddings=True, batch_size=16).tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.model.encode([config.QUERY_PREFIX + text], normalize_embeddings=True)[0].tolist()


@lru_cache(maxsize=1)
def get_embedder() -> E5Embedder:
    return E5Embedder()
