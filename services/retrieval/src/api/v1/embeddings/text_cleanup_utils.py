"""Nettoyage de texte avant vectorisation — placeholder générique.

Ce fichier est volontairement minimal : il ne fait que normaliser les espaces
et les lignes vides. Branchez ici votre propre logique de nettoyage métier
(suppression de boilerplate récurrent — sommaires, en-têtes/pieds de page,
sections de métadonnées — spécifique au format de vos documents sources).

`_SKIP_LINES` est le point d'extension prévu : ajoutez les lignes exactes
(après strip()) à ignorer systématiquement, ex. un en-tête de page répété
par votre pipeline d'extraction ("CONFIDENTIEL", un numéro de référence
récurrent, etc.).
"""

from __future__ import annotations

import re

# Lignes à ignorer telles quelles (comparaison exacte après strip()).
# Vide par défaut — à remplir selon votre convention documentaire.
_SKIP_LINES: frozenset[str] = frozenset()


def _clean_text(text: str) -> str:
    """Normalise les espaces/lignes vides et retire les lignes de `_SKIP_LINES`."""
    cleaned = [line for line in text.splitlines() if line.strip() not in _SKIP_LINES]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned)).strip()
