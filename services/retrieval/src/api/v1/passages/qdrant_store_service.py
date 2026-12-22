"""Stockage Qdrant des passages, via son API REST (httpx) — actif si QDRANT_URL est défini.

Collection créée à la première écriture (distance cosinus, dimension du premier
vecteur). Identifiant de point = UUID5 de "document#position" : réindexer un
document remplace ses passages au lieu de les dupliquer.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx

from src.api.v1.passages.passages_model import Passage, SearchHit

_TIMEOUT_S = 30.0


class QdrantVectorStore:
    """Implémentation Qdrant de VectorStore."""

    def __init__(self, url: str, collection: str, client: httpx.Client | None = None) -> None:
        """url : base de l'API Qdrant (ex. http://qdrant:6333)."""
        self._collection = collection
        self._client = client or httpx.Client(
            base_url=url,
            timeout=_TIMEOUT_S,
            verify=os.environ.get("REQUESTS_CA_BUNDLE", True),
        )

    def _coll(self, suffix: str = "") -> str:
        """Chemin REST de la collection."""
        return f"/collections/{self._collection}{suffix}"

    def _ensure_collection(self, dim: int) -> None:
        """Crée la collection si elle n'existe pas."""
        if self._client.get(self._coll()).status_code == 404:
            body = {"vectors": {"size": dim, "distance": "Cosine"}}
            self._client.put(self._coll(), json=body).raise_for_status()

    def reset(self) -> None:
        """Supprime la collection (recréée à la prochaine écriture)."""
        resp = self._client.delete(self._coll())
        if resp.status_code != 404:
            resp.raise_for_status()

    def upsert(self, passages: list[Passage]) -> None:
        """Ajoute ou remplace des passages."""
        if not passages:
            return
        self._ensure_collection(len(passages[0].vector))
        points: list[dict[str, Any]] = [
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, p.key)),
                "vector": p.vector,
                "payload": {"doc": p.doc, "chunk_index": p.chunk_index, "text": p.text},
            }
            for p in passages
        ]
        self._client.put(
            self._coll("/points"), params={"wait": "true"}, json={"points": points}
        ).raise_for_status()

    def search(self, vector: list[float], top_k: int) -> list[SearchHit]:
        """Top-k via l'API Query de Qdrant ; index absent = aucun résultat."""
        body = {"query": vector, "limit": top_k, "with_payload": True}
        resp = self._client.post(self._coll("/points/query"), json=body)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        return [
            SearchHit(
                doc=str(pt["payload"]["doc"]),
                chunk_index=int(pt["payload"]["chunk_index"]),
                text=str(pt["payload"]["text"]),
                score=round(float(pt["score"]), 4),
            )
            for pt in resp.json()["result"]["points"]
        ]

    def count(self) -> int:
        """Nombre de passages indexés (0 si la collection n'existe pas)."""
        resp = self._client.post(self._coll("/points/count"), json={"exact": True})
        if resp.status_code == 404:
            return 0
        resp.raise_for_status()
        return int(resp.json()["result"]["count"])
