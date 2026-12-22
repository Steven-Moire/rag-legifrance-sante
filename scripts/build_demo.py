"""Build the static demo data and evaluate the 3 retrieval modes the page offers.

Usage (from the repo root):  python scripts/build_demo.py
Writes docs/data/chunks.json, docs/data/emb.json, docs/data/eval_modes.json.
"""
import base64, json, math, re, sys, unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import config
from rag.chunking import article_to_chunks
from rag.ingest import download, load_articles

SMALL = "intfloat/multilingual-e5-small"
OUT = Path("docs/data"); OUT.mkdir(parents=True, exist_ok=True)


def tokenize(s: str) -> list[str]:
    """Lowercase, strip accents, split on non-alphanumerics. MUST match docs/app.js."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return [t for t in re.split(r"[^a-z0-9]+", s) if len(t) > 1]


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = sum(self.len) / len(docs)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, q):
        out = np.zeros(len(self.tf))
        for t in set(q):
            if t not in self.idf: continue
            for i, tf in enumerate(self.tf):
                f = tf.get(t, 0)
                if f:
                    out[i] += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return out


def rrf(rank_lists, k=60):
    s = {}
    for r in rank_lists:
        for pos, i in enumerate(r):
            s[i] = s.get(i, 0) + 1 / (k + pos + 1)
    return sorted(s, key=s.get, reverse=True)


def main():
    df = load_articles(download())
    chunks = []
    for r in df.itertuples():
        chunks += article_to_chunks(r.num, r.fullSectionsTitre, r.texte, r.id, config.MAX_WORDS, config.OVERLAP_WORDS)
    texts = [c.embedded_text() for c in chunks]

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(SMALL)
    emb = model.encode(["passage: " + t for t in texts], normalize_embeddings=True, batch_size=32)
    # int8 quantisation: x * 127, rounded. Dot products stay accurate enough (checked below).
    q8 = np.clip(np.round(emb * 127), -127, 127).astype(np.int8)
    (OUT / "emb.json").write_text(json.dumps({"dim": emb.shape[1], "scale": 127,
                                              "data": base64.b64encode(q8.tobytes()).decode()}))
    (OUT / "chunks.json").write_text(json.dumps(
        [{"a": c.article, "h": c.hierarchy, "t": c.text} for c in chunks], ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")

    bm = BM25([tokenize(t) for t in texts])
    gold = [json.loads(l) for l in Path("eval/questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    qv = model.encode(["query: " + g["q"] for g in gold], normalize_embeddings=True)
    deq = q8.astype(np.float32) / 127
    ranks = {"keywords (BM25)": [], "semantic (e5-small, int8 index)": [], "hybrid (RRF)": [], "semantic (e5-small, float index)": []}
    for g, v in zip(gold, qv):
        sb = bm.scores(tokenize(g["q"]))
        ob = list(np.argsort(-sb)[:50])
        os_ = list(np.argsort(-(deq @ v))[:50])
        of = list(np.argsort(-(emb @ v))[:50])
        oh = rrf([ob, os_])[:50]
        for name, order in zip(ranks, (ob, os_, oh, of)):
            seen, rk = [], None
            for pos, i in enumerate(order):
                a = chunks[i].article
                if a in seen: continue
                seen.append(a)
                if a in g["articles"]: rk = len(seen); break
            ranks[name].append(rk)
    n = len(gold)
    res = {name: {**{f"recall@{k}": round(sum(r is not None and r <= k for r in rs) / n, 3) for k in (1, 3, 5)},
                  "mrr": round(sum(1 / r for r in rs if r) / n, 3)} for name, rs in ranks.items()}
    res["n_questions"] = n
    (OUT / "eval_modes.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2)); print(len(chunks), "chunks")


if __name__ == "__main__":
    main()
