"""One article = one chunk (split only when very long).

Why: in a legal code the article is the unit people cite ("article L5121-1").
Chunking by article makes the citation exact and keeps each chunk self-contained.
The embedded text starts with the hierarchy (Partie > Livre > Titre > Chapitre),
which carries a lot of the topic ("Médicaments à usage humain", "Publicité", ...).
"""
import html
import re
from dataclasses import dataclass


@dataclass
class Chunk:
    article: str      # e.g. "L5121-1"
    part: int         # 0 for the first piece of an article, 1.. for the next ones
    hierarchy: str    # "Partie législative > Cinquième partie > Livre Ier > ..."
    text: str         # article text (or one piece of it)
    legi_id: str = ""

    @property
    def uid(self) -> str:
        return f"{self.article}#{self.part}"

    def embedded_text(self) -> str:
        return f"{self.article}. {self.hierarchy}. {self.text}"


def clean_hierarchy(raw: str) -> str:
    return html.unescape(raw or "").strip()


def split_text(text: str, size: int, overlap: int) -> list[str]:
    words = text.split()
    if len(words) <= size:
        return [text.strip()]
    step = size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, len(words) - overlap, step)]


def article_to_chunks(article: str, hierarchy: str, text: str, legi_id: str = "",
                      size: int = 300, overlap: int = 40) -> list[Chunk]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    h = clean_hierarchy(hierarchy)
    return [Chunk(article, i, h, piece, legi_id) for i, piece in enumerate(split_text(text, size, overlap))]
