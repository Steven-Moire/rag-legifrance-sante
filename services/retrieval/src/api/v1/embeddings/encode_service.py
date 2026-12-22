"""Encodage synchrone de textes courts via le modèle configuré (CPU).

Utile pour un matching sémantique léger (ex. titres/sections) sans repasser
par le pipeline de build complet. Le modèle est chargé une seule fois et
conservé en mémoire module-level.
"""

from __future__ import annotations

import os
import threading
from typing import Any

_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-large")
_MAX_TEXTS = 500

_encode_model: Any = None
_encode_lock = threading.Lock()


def _get_encode_model() -> Any:
    """Charge le modèle d'encodage si pas encore en mémoire (lazy, thread-safe)."""
    global _encode_model  # noqa: PLW0603 — singleton lazy, protégé par _encode_lock
    if _encode_model is not None:
        return _encode_model
    with _encode_lock:
        if _encode_model is not None:
            return _encode_model
        from sentence_transformers import SentenceTransformer  # noqa: PLC0415

        _encode_model = SentenceTransformer(_MODEL_NAME, device="cpu")
    return _encode_model


def encode_texts(texts: list[str], prefix: str = "query") -> list[list[float]]:
    """Encode une liste de textes courts et retourne leurs vecteurs normalisés.

    Le préfixe E5 ('query: ' ou 'passage: ') est ajouté avant chaque texte.
    Limite : max 500 textes par appel.
    """
    if not texts:
        return []
    if len(texts) > _MAX_TEXTS:
        raise ValueError(f"Trop de textes : {len(texts)} > {_MAX_TEXTS}")
    prefixed = [f"{prefix}: {t}" for t in texts]
    model = _get_encode_model()
    vectors = model.encode(
        prefixed,
        batch_size=32,
        show_progress_bar=False,
        normalize_embeddings=True,
    )
    result: list[list[float]] = vectors.tolist()
    return result
