"""Constantes du build d'embeddings — chemins, modèle, noms de fichiers.

build_service.py reste le seul importeur (edge=1, cf.
.claude/rules/python/import_cascade.md R12).
"""

from __future__ import annotations

import os
from pathlib import Path

# ── Chemins configurables via variables d'environnement ───────────────────────
_DATA_TEXTS_PATH = Path(os.getenv("DATA_TEXTS_PATH", "./data/raw"))
_DATA_PROCESSED_PATH = Path(os.getenv("DATA_PROCESSED_PATH", "./data/sandbox/processed"))
_EMBEDDINGS_PATH = Path(os.getenv("EMBEDDINGS_PATH", "./data/sandbox/embeddings"))
_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-large")
_ENCODING = "utf-8"

# Noms de fichiers constants
_FILE_EMBEDDINGS = "embeddings.npy"
_FILE_MAPPING = "mapping.json"
