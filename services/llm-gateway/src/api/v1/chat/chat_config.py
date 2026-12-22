"""Constantes de la passerelle LLM — fournisseurs, routage, limites.

router.py reste le seul importeur (edge=1, cf. .claude/rules/python/import_cascade.md
R12) : il construit les fournisseurs et la RoutingPolicy à partir de ces valeurs.
"""

from __future__ import annotations

import os


def _flag(name: str) -> bool:
    """Variable booléenne : 1/true/yes/on (insensible à la casse)."""
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


# ── Politique ─────────────────────────────────────────────────────────────────
# ZERO_CLOUD=true : aucun fournisseur cloud, quelle que soit la requête
# (option « Zéro cloud » du CLAUDE.md racine).
_ZERO_CLOUD = _flag("ZERO_CLOUD")
# Fournisseurs autorisés (liste blanche) — un fournisseur absent est refusé.
_ALLOWED_PROVIDERS = frozenset(
    p.strip() for p in os.getenv("ALLOWED_PROVIDERS", "ollama,anthropic").split(",") if p.strip()
)
# Fournisseur préféré pour les requêtes "public" (données non sensibles).
_PUBLIC_PROVIDER = os.getenv("PUBLIC_PROVIDER", "anthropic")
# Plafond de max_tokens par requête (budget de sortie).
_MAX_TOKENS_CAP = int(os.getenv("MAX_TOKENS_CAP", "16000"))

# ── Ollama (local : GPU si disponible, sinon CPU) ─────────────────────────────
_OLLAMA_URL = os.getenv("OLLAMA_URL", "")
_OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
_OLLAMA_TIMEOUT_S = float(os.getenv("OLLAMA_TIMEOUT_S", "300"))

# ── Anthropic (cloud) — actif seulement si ANTHROPIC_API_KEY est défini ───────
_ANTHROPIC_ENABLED = bool(os.getenv("ANTHROPIC_API_KEY"))
_ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5")
_ANTHROPIC_TIMEOUT_S = float(os.getenv("ANTHROPIC_TIMEOUT_S", "120"))
_ANTHROPIC_MAX_RETRIES = int(os.getenv("ANTHROPIC_MAX_RETRIES", "2"))
