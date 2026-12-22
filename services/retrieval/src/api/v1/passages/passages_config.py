"""Constantes du domaine passages — découpage, stockage, limites.

router.py reste le seul importeur (edge=1, cf. .claude/rules/python/import_cascade.md
R12) : il en tire le choix du stockage et la PassagesRoutesConfig.
"""

from __future__ import annotations

import os
from pathlib import Path

# Textes source : les .txt nettoyés produits par POST /v1/embeddings/build
# (chemin _DATA_PROCESSED_PATH de embeddings/build_config, réutilisé par router.py).

# Stockage : Qdrant si QDRANT_URL est défini, sinon fichiers locaux sous PASSAGES_PATH.
_QDRANT_URL = os.getenv("QDRANT_URL", "")
_QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "passages")
_PASSAGES_PATH = Path(os.getenv("PASSAGES_PATH", "./data/sandbox/passages"))

# Découpage en passages (mots) — mêmes valeurs par défaut que le build par document.
_CHUNK_WORDS = int(os.getenv("PASSAGE_CHUNK_WORDS", "200"))
_CHUNK_OVERLAP = int(os.getenv("PASSAGE_CHUNK_OVERLAP", "50"))

_ENCODE_BATCH = 256  # < limite de 500 textes par appel d'encode_texts
_TOP_K_MAX = 50
_QUERY_MAX_CHARS = 2000
_ENCODING = "utf-8"
