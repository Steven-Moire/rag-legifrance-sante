"""Modèles du domaine passages : passage indexé, résultat de recherche, contrat de stockage.

Sans dépendance vers les services (R5) : importé par les deux stockages, le
service et le router.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Passage:
    """Un morceau de document, avec son vecteur normalisé."""

    doc: str
    chunk_index: int
    text: str
    vector: list[float]

    @property
    def key(self) -> str:
        """Identifiant stable : un passage = (document, position)."""
        return f"{self.doc}#{self.chunk_index}"


@dataclass(frozen=True)
class SearchHit:
    """Passage retrouvé pour une question, avec son score cosinus."""

    doc: str
    chunk_index: int
    text: str
    score: float


class VectorStore(Protocol):
    """Contrat commun au stockage local et à Qdrant."""

    def reset(self) -> None:
        """Vide l'index (réindexation complète)."""

    def upsert(self, passages: list[Passage]) -> None:
        """Ajoute ou remplace des passages (clé = document + position)."""

    def search(self, vector: list[float], top_k: int) -> list[SearchHit]:
        """Retourne les top_k passages les plus proches du vecteur normalisé."""
        ...

    def count(self) -> int:
        """Nombre de passages indexés."""
        ...
