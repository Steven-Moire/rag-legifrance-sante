from rag.chunking import article_to_chunks, split_text
from rag.evaluate import is_hit, metrics


def test_short_article_is_one_chunk():
    c = article_to_chunks("L5121-1", "Partie législative &gt; Livre Ier", "Texte court de l'article.")
    assert len(c) == 1 and c[0].uid == "L5121-1#0"
    assert "&gt;" not in c[0].hierarchy                      # html entities cleaned
    assert c[0].embedded_text().startswith("L5121-1.")       # article number is embedded too


def test_long_article_is_split_with_overlap():
    text = " ".join(f"mot{i}" for i in range(700))
    pieces = split_text(text, 300, 40)
    assert len(pieces) == 3
    assert pieces[0].split()[-40:] == pieces[1].split()[:40]


def test_empty_article_is_dropped():
    assert article_to_chunks("L1", "h", "   ") == []


def test_hit_by_article_number():
    assert is_hit({"article": "L5121-1"}, {"articles": ["L5121-1", "L5121-2"]})
    assert not is_hit({"article": "L5122-1"}, {"articles": ["L5121-1"]})


def test_metrics():
    m = metrics([1, 3, None, 5], ks=(1, 3, 5))
    assert m["recall@1"] == 0.25 and m["recall@3"] == 0.5 and m["recall@5"] == 0.75
    assert abs(m["mrr"] - (1 + 1/3 + 1/5) / 4) < 1e-9
