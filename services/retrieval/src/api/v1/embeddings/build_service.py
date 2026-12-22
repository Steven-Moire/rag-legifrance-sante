"""Build des embeddings en background : chunking, encodage batch, sauvegarde."""

from __future__ import annotations

import json
import logging
import threading
from datetime import UTC, datetime
from typing import Any

import numpy as np

from src.api.v1.embeddings.build_config import (
    _DATA_PROCESSED_PATH,
    _DATA_TEXTS_PATH,
    _EMBEDDINGS_PATH,
    _ENCODING,
    _FILE_EMBEDDINGS,
    _FILE_MAPPING,
    _MODEL_NAME,
)
from src.api.v1.embeddings.text_cleanup_utils import _clean_text

logger = logging.getLogger(__name__)

# ── État partagé du build embeddings ─────────────────────────────────────────
_state: dict[str, Any] = {
    "status": "idle",  # idle | running | done | error
    "progress": 0,
    "step": "",
    "error": None,
    "built_at": None,
    "doc_count": 0,
}
_lock = threading.Lock()


def _update_state(**kwargs: Any) -> None:
    """Met à jour _state de façon thread-safe."""
    with _lock:
        _state.update(kwargs)


def _vectorize_doc(model: Any, text: str) -> np.ndarray:
    """Chunk, encode et moyenne les chunks d'un document (préfixe E5 inclus)."""
    words = text.split()
    if not words:
        dim = model.get_sentence_embedding_dimension()
        return np.zeros(dim, dtype=np.float32)

    size, overlap = 200, 50
    step = size - overlap
    chunks = ["passage: " + " ".join(words[i : i + size]) for i in range(0, len(words), step)]
    vecs = model.encode(
        chunks,
        batch_size=16,
        show_progress_bar=False,
        normalize_embeddings=True,
    )
    return np.mean(vecs, axis=0).astype(np.float32)


def _save_embeddings(vectors: list[np.ndarray], doc_names: list[str]) -> dict[str, Any]:
    """Sauvegarde _FILE_EMBEDDINGS + _FILE_MAPPING dans _EMBEDDINGS_PATH."""
    out_dir = _EMBEDDINGS_PATH.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    emb_matrix = np.stack(vectors)
    np.save(out_dir / _FILE_EMBEDDINGS, emb_matrix)
    mapping = {
        "model": _MODEL_NAME,
        "built_at": datetime.now(UTC).isoformat(),
        "doc_count": len(doc_names),
        "docs": doc_names,
    }
    (out_dir / _FILE_MAPPING).write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding=_ENCODING
    )
    return mapping


def _build_embeddings() -> None:
    # Orchestrateur de bout en bout (chargement modèle, lecture textes,
    # chunking, encodage batch, sauvegarde) — chaque étape a sa propre
    # variable de suivi pour l'update de progression.
    """Vectorise tous les textes source et sauvegarde embeddings + mapping (background task)."""
    try:
        _update_state(status="running", progress=0, step="Chargement du modèle…", error=None)

        from sentence_transformers import SentenceTransformer  # noqa: PLC0415

        model = SentenceTransformer(_MODEL_NAME, device="cpu")
        _update_state(progress=5, step="Modèle chargé — lecture des textes…")

        texts_dir = _DATA_TEXTS_PATH.resolve()
        if not texts_dir.exists():
            raise FileNotFoundError(f"Répertoire textes introuvable : {texts_dir}")

        txt_files = sorted(texts_dir.glob("*.txt"))
        if not txt_files:
            raise ValueError("Aucun fichier texte trouvé dans " + str(texts_dir))

        proc_dir = _DATA_PROCESSED_PATH.resolve()
        proc_dir.mkdir(parents=True, exist_ok=True)

        total = len(txt_files)
        _update_state(progress=8, step=f"{total} documents — nettoyage + vectorisation…")

        vectors: list[np.ndarray] = []
        doc_names: list[str] = []

        for idx, txt_path in enumerate(txt_files):
            doc_name = txt_path.stem
            raw = txt_path.read_text(encoding=_ENCODING, errors="ignore").strip()
            clean = _clean_text(raw)

            (proc_dir / txt_path.name).write_text(clean, encoding=_ENCODING)

            vectors.append(_vectorize_doc(model, clean))
            doc_names.append(doc_name)

            pct = 8 + int((idx + 1) / total * 87)
            _update_state(progress=pct, step=f"[{idx + 1}/{total}] {doc_name[:40]}…")

        _update_state(progress=96, step="Sauvegarde des embeddings…")
        mapping = _save_embeddings(vectors, doc_names)

        _update_state(
            status="done",
            progress=100,
            step=f"Terminé — {len(doc_names)} vecteurs sauvegardés.",
            built_at=mapping["built_at"],
            doc_count=len(doc_names),
        )

    except Exception as exc:  # noqa: BLE001
        _update_state(status="error", step="Erreur", error=str(exc))
