"""python -m rag.ingest : download the code (parquet), keep articles in force, chunk, embed, store."""
import hashlib
import urllib.request

import pandas as pd

from . import config
from .chunking import article_to_chunks
from .embedder import get_embedder
from .store import add_chunks, get_collection


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(dataset: str = config.CODE_DATASET, revision: str = config.DATASET_REVISION,
             expected_sha256: str = config.DATASET_SHA256):
    """Download the parquet of a pinned dataset revision and check its SHA-256 (also for a cached file)."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.DATA_DIR / f"{dataset.split('/')[-1]}-{revision[:7]}.parquet"
    if not dest.exists():
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{revision}/data/train-00000-of-00001.parquet"
        tmp = dest.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(dest)
    if expected_sha256:
        got = sha256(dest)
        if got != expected_sha256:
            dest.unlink()
            raise RuntimeError(f"SHA-256 mismatch for {dataset}@{revision}: got {got}, expected {expected_sha256}")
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
