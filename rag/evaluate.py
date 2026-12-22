"""python -m rag.evaluate [eval/questions.jsonl]

Retrieval metric: recall@k = share of questions for which at least one expected article
is among the k first results. MRR is reported too.
Question format (one JSON per line):
  {"q": "...", "articles": ["L5121-1"], "answer": "short expected answer"}
"""
import json
import sys
from pathlib import Path

from . import config
from .embedder import get_embedder
from .retrieve import search
from .store import get_collection


def is_hit(hit: dict, gold: dict) -> bool:
    return hit["article"] in gold["articles"]


def metrics(ranks: list[int | None], ks=(1, 3, 5)) -> dict:
    """ranks[i] = 1-based rank of the first correct chunk, or None."""
    n = len(ranks)
    out = {f"recall@{k}": sum(r is not None and r <= k for r in ranks) / n for k in ks}
    out["mrr"] = sum(1 / r for r in ranks if r) / n
    out["n_questions"] = n
    return out


def main(path: str = "eval/questions.jsonl") -> None:
    gold = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    col, emb = get_collection(), get_embedder()
    ranks, misses = [], []
    for g in gold:
        hits = search(col, emb, g["q"], k=max(5, config.TOP_K))
        rank = next((i + 1 for i, h in enumerate(hits) if is_hit(h, g)), None)
        ranks.append(rank)
        if rank is None or rank > 3:
            misses.append({"q": g["q"], "expected": ",".join(g["articles"]), "rank": rank})
    res = metrics(ranks)
    print(json.dumps(res, indent=2))
    Path("eval/results.json").write_text(json.dumps({"metrics": res, "misses": misses}, indent=2, ensure_ascii=False),
                                         encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
