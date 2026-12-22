"""Sanitisation texte partagée pour la génération PDF (FPDF, latin-1 strict).

Fonction pure et sans état — importée directement par les 3 modules PDF
(audit, clustering, associated_docs) plutôt que dupliquée trois fois.
"""

_LATIN1_MAP = {
    "—": "-",
    "–": "-",  # em dash, en dash
    "‘": "'",
    "’": "'",  # curly single quotes
    "“": '"',
    "”": '"',  # curly double quotes
    "…": "...",  # ellipsis
    " ": " ",  # non-breaking space
    "«": '"',
    "»": '"',  # guillemets
}


def safe_latin1(text: str, max_chars: int = 255) -> str:
    """Remplace les caractères hors latin-1 pour éviter FPDFUnicodeEncodingException."""
    for char, repl in _LATIN1_MAP.items():
        text = text.replace(char, repl)
    text = text[:max_chars]
    return text.encode("latin-1", errors="replace").decode("latin-1")
