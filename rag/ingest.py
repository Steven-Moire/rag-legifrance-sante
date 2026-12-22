"""python -m rag.ingest : download the code (parquet), keep articles in force, chunk, embed, store."""
import re
import urllib.request

import pandas as pd

from . import config
from .chunking import article_to_chunks
from .embedder import get_embedder
from .store import add_chunks, get_collection


def download(dataset: str = config.CODE_DATASET):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.DATA_DIR / (dataset.split("/")[-1] + ".parquet")
    if not dest.exists():
        url = f"https://huggingface.co/datasets/{dataset}/resolve/main/data/train-00000-of-00001.parquet"
        urllib.request.urlretrieve(url, dest)
    return dest


def load_articles(path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df = df[(df["etat"] == "VIGUEUR") & df["num"].str.match(config.ARTICLE_PREFIX_RE)]
    return df.drop_duplicates("num")


def main() -> None:
    df = load_articles(download())
    chunks = []
    for r in df.itertuples():
        chunks += article_to_chunks(r.num, r.fullSectionsTitre, r.texte, r.id, config.MAX_WORDS, config.OVERLAP_WORDS)
    col, emb = get_collection(), get_embedder()
    for i in range(0, len(chunks), 32):
        batch = chunks[i:i + 32]
        add_chunks(col, batch, emb.embed_passages([c.embedded_text() for c in batch]))
    print(f"{len(df)} articles -> {len(chunks)} chunks, store size {col.count()}")


if __name__ == "__main__":
    main()
