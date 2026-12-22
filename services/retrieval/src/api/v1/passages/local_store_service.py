"""Stockage local des passages : vecteurs .npy + métadonnées .json, recherche exacte.

Défaut sans infrastructure (dev, tests, petits corpus). Recherche par produit
scalaire sur vecteurs normalisés (= cosinus), en O(n) : au-delà de quelques
centaines de milliers de passages, brancher Qdrant (QDRANT_URL).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from src.api.v1.passages.passages_model import Passage, SearchHit

_FILE_VECTORS = "vectors.npy"
_FILE_META = "passages.json"


class LocalVectorStore:
    """Implémentation fichier de VectorStore."""

    def __init__(self, path: Path, encoding: str = "utf-8") -> None:
        """path : répertoire de stockage (créé à la première écriture)."""
        self._path = path
        self._encoding = encoding

    def _load(self) -> tuple[np.ndarray, list[dict[str, object]]]:
        """Charge vecteurs + métadonnées, ou un index vide."""
        meta_file = self._path / _FILE_META
        if not meta_file.exists():
            return np.zeros((0, 0), dtype=np.float32), []
        meta: list[dict[str, object]] = json.loads(meta_file.read_text(encoding=self._encoding))
        vectors = np.load(self._path / _FILE_VECTORS)
        return vectors, meta

    def _save(self, vectors: np.ndarray, meta: list[dict[str, object]]) -> None:
        """Écrit vecteurs + métadonnées."""
        self._path.mkdir(parents=True, exist_ok=True)
        np.save(self._path / _FILE_VECTORS, vectors)
        (self._path / _FILE_META).write_text(
            json.dumps(meta, ensure_ascii=False), encoding=self._encoding
        )

    def reset(self) -> None:
        """Vide l'index."""
        for name in (_FILE_VECTORS, _FILE_META):
            (self._path / name).unlink(missing_ok=True)

    def upsert(self, passages: list[Passage]) -> None:
        """Ajoute ou remplace des passages (clé = document + position)."""
        if not passages:
            return
        vectors, meta = self._load()
        by_key = {f"{m['doc']}#{m['chunk_index']}": i for i, m in enumerate(meta)}
        rows = list(vectors) if len(meta) else []
        for p in passages:
            entry: dict[str, object] = {"doc": p.doc, "chunk_index": p.chunk_index, "text": p.text}
            vec = np.asarray(p.vector, dtype=np.float32)
            if p.key in by_key:
                meta[by_key[p.key]] = entry
                rows[by_key[p.key]] = vec
            else:
                by_key[p.key] = len(meta)
                meta.append(entry)
                rows.append(vec)
        self._save(np.stack(rows), meta)

    def search(self, vector: list[float], top_k: int) -> list[SearchHit]:
        """Top-k par cosinus (vecteurs normalisés)."""
        vectors, meta = self._load()
        if not meta:
            return []
        scores = vectors @ np.asarray(vector, dtype=np.float32)
        best = np.argsort(-scores)[:top_k]
        return [
            SearchHit(
                doc=str(meta[i]["doc"]),
                chunk_index=int(str(meta[i]["chunk_index"])),
                text=str(meta[i]["text"]),
                score=round(float(scores[i]), 4),
            )
            for i in best
        ]

    def count(self) -> int:
        """Nombre de passages indexés."""
        return len(self._load()[1])
