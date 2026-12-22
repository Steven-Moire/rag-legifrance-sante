"""Constantes de la similarité cosine — chemins, seuils, labels, noms de fichiers.

similarity_service.py reste le seul importeur (edge=1, cf.
.claude/rules/python/import_cascade.md R12).

Seuils et labels ci-dessous sont des valeurs d'exemple — à recalibrer sur
votre corpus (regardez la distribution des scores avant de figer des seuils).
"""

from __future__ import annotations

import os
from pathlib import Path

_EMBEDDINGS_PATH = Path(os.getenv("EMBEDDINGS_PATH", "./data/sandbox/embeddings"))
_ENCODING = "utf-8"

# ── Seuils de similarité cosine (exemples — à calibrer sur votre corpus) ──────
_THR_NEAR_DUPLICATE = 0.97
_THR_SIMILAR = 0.85
_THR_RELATED = 0.70

# Noms de fichiers et labels
_FILE_SIM_CSV = "similarity_pairs.csv"
_LBL_NEAR_DUPLICATE = "near_duplicate"
_LBL_SIMILAR = "similar"
_LBL_RELATED = "related"
