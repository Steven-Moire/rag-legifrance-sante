import re

from . import config


def search(col, embedder, query: str, k: int = config.TOP_K) -> list[dict]:
    res = col.query(query_embeddings=[embedder.embed_query(query)], n_results=k)
    return [
        {"text": d, "article": m["article"], "hierarchy": m["hierarchy"], "distance": dist}
        for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]


def normalize_article(article: str) -> str:
    """'l. 5121-8' or 'Article L.5121-8' -> 'L5121-8' (the form stored in the index)."""
    a = re.sub(r"^\s*article\s+", "", article, flags=re.IGNORECASE)
    return re.sub(r"[\s.]", "", a).upper()


def get_article(col, article: str) -> list[dict]:
    """Exact lookup by article number (used by the LLM tool). Returns the pieces in order."""
    res = col.get(where={"article": normalize_article(article)})
    pieces = sorted(zip(res["metadatas"], res["documents"]), key=lambda x: x[0]["part"])
    return [{"article": m["article"], "hierarchy": m["hierarchy"], "text": d} for m, d in pieces]
