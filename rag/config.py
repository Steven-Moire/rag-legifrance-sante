"""Central settings. Everything can be overridden with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("RAG_DATA_DIR", ROOT / "data"))
DB_DIR = Path(os.getenv("RAG_DB_DIR", DATA_DIR / "chroma"))
COLLECTION = "legifrance"

# Corpus: one Légifrance code, as an open dataset on Hugging Face (see data/SOURCES.md).
# To switch code, change CODE_DATASET and ARTICLE_PREFIX_RE (regex on the article number).
CODE_DATASET = os.getenv("RAG_CODE_DATASET", "louisbrulenaudet/code-sante-publique")
# Pinned snapshot: dataset commit of 2025-07-11 and SHA-256 of its parquet file. The download is refused if
# the bytes differ. When switching dataset, set both (or RAG_DATASET_SHA256="" to skip the check, not advised).
DATASET_REVISION = os.getenv("RAG_DATASET_REVISION", "579a5cec0eca54c93ae054fd9c68b9b4cf477b20")
DATASET_SHA256 = os.getenv("RAG_DATASET_SHA256", "13117cf8c6d9cd8aa47523530bea738a596cde71c97c34830d93a85f01fbe127")
CODE_NAME = os.getenv("RAG_CODE_NAME", "Code de la santé publique")
ARTICLE_PREFIX_RE = os.getenv("RAG_ARTICLE_RE", r"^[LRD]5")   # Cinquième partie : produits de santé (médicaments)

EMBED_MODEL = os.getenv("RAG_EMBED_MODEL", "intfloat/multilingual-e5-large")
QUERY_PREFIX = "query: "      # e5 needs these prefixes, otherwise retrieval quality drops
PASSAGE_PREFIX = "passage: "

MAX_WORDS = int(os.getenv("RAG_MAX_WORDS", "300"))   # articles longer than this are split
OVERLAP_WORDS = int(os.getenv("RAG_OVERLAP", "40"))
TOP_K = int(os.getenv("RAG_TOP_K", "5"))

LLM_MODEL = os.getenv("RAG_LLM_MODEL", "claude-sonnet-5-6")
