"""Découpage d'un texte en passages chevauchants (fonction pure)."""

from __future__ import annotations


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Découpe text en passages de `size` mots, chevauchement de `overlap` mots.

    Le dernier passage n'est jamais un simple reliquat déjà couvert par le
    précédent : la découpe s'arrête dès que la fin du texte est atteinte.
    """
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError(f"découpage invalide : size={size}, overlap={overlap}")
    words = text.split()
    if not words:
        return []
    step = size - overlap
    chunks: list[str] = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return chunks
