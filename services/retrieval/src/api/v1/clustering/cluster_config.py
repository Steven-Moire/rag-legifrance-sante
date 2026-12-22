"""Constantes du clustering — chemins, paramètres HDBSCAN/UMAP, noms de fichiers.

cluster_utils.py reste le seul importeur (edge=1, cf.
.claude/rules/python/import_cascade.md R12) — il ré-exporte vers
cluster_service.py les constantes qu'il n'utilise pas lui-même
(_EMBEDDINGS_PATH/_FILE_CLUSTERS/_FILE_UMAP_2D).
"""

from __future__ import annotations

import os
from pathlib import Path

_DATA_PROCESSED_PATH = Path(os.getenv("DATA_PROCESSED_PATH", "./data/sandbox/processed"))
_EMBEDDINGS_PATH = Path(os.getenv("EMBEDDINGS_PATH", "./data/sandbox/embeddings"))
_ENCODING = "utf-8"

_FILE_CLUSTERS = "clusters.json"
_FILE_UMAP_2D = "umap_2d.json"

# ── Paramètres HDBSCAN — valeurs d'exemple, à calibrer sur la taille de votre
# corpus (règle empirique : n_components UMAP ≪ sqrt(N)) ──────────────────────
_HDBSCAN_MIN_CLUSTER_SIZE = int(os.getenv("HDBSCAN_MIN_CLUSTER_SIZE", "5"))
_HDBSCAN_MIN_SAMPLES = int(os.getenv("HDBSCAN_MIN_SAMPLES", "3"))
_UMAP_N_COMPONENTS = int(os.getenv("UMAP_N_COMPONENTS", "15"))
# 'leaf' produit des clusters plus fins que 'eom' sur des corpus ≤ 500 docs.
_HDBSCAN_METHOD = os.getenv("HDBSCAN_METHOD", "leaf")
