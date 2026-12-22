"""Chroma persistent store. Cosine distance because e5 vectors are normalised."""
import chromadb

from . import config
from .chunking import Chunk


def get_collection(path=config.DB_DIR):
    client = chromadb.PersistentClient(path=str(path))
    return client.get_or_create_collection(config.COLLECTION, metadata={"hnsw:space": "cosine"})


def add_chunks(col, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
    col.upsert(
        ids=[c.uid for c in chunks],
        embeddings=embeddings,
        documents=[c.text for c in chunks],
        metadatas=[{"article": c.article, "part": c.part, "hierarchy": c.hierarchy, "legi_id": c.legi_id}
                   for c in chunks],
    )
