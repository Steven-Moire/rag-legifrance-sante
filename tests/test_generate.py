"""Tool loop logic with a FAKE client and a fake store: no network, no API key.

This checks our code (tool dispatch, round limit, refusal handling), not the real model.
"""
from types import SimpleNamespace as NS

from rag import generate
from rag.retrieve import normalize_article


class FakeCol:
    def __init__(self, articles):
        self.articles = articles  # {"L5121-8": "texte"}

    def query(self, query_embeddings, n_results):
        items = list(self.articles.items())[:n_results]
        return {"documents": [[t for _, t in items]],
                "metadatas": [[{"article": a, "hierarchy": "h", "part": 0} for a, _ in items]],
                "distances": [[0.1] * len(items)]}

    def get(self, where):
        a = where["article"]
        if a not in self.articles:
            return {"metadatas": [], "documents": []}
        return {"metadatas": [{"article": a, "hierarchy": "h", "part": 0}], "documents": [self.articles[a]]}


class FakeEmbedder:
    def embed_query(self, text):
        return [0.0]


class FakeClient:
    """Returns the scripted responses in order and records every request."""
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        return self.responses.pop(0)


def resp(stop_reason, *blocks):
    return NS(stop_reason=stop_reason, content=list(blocks), model="fake",
              usage=NS(input_tokens=10, output_tokens=5))


def tool_use(article, id_="t1"):
    return NS(type="tool_use", name="get_article", id=id_, input={"article": article})


def text(t):
    return NS(type="text", text=t)


COL = FakeCol({"L5121-1": "Le médicament générique ... voir l'article L. 5121-8.", "L5121-8": "Toute spécialité ... AMM."})


def test_tool_is_called_and_result_sent_back():
    client = FakeClient([resp("tool_use", tool_use("L. 5121-8")), resp("end_turn", text("Il faut une AMM (article L5121-8)."))])
    out = generate.answer(COL, FakeEmbedder(), "question", k=1, client=client)
    assert out["tool_calls"] == [{"article": "L. 5121-8"}]
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["type"] == "tool_result" and "AMM" in sent["content"]
    assert out["answer"].endswith("(article L5121-8).")
    assert out["usage"] == {"input_tokens": 20, "output_tokens": 10}


def test_last_round_forbids_tools():
    client = FakeClient([resp("tool_use", tool_use("L5121-8", "a")), resp("tool_use", tool_use("L5121-1", "b")),
                         resp("end_turn", text("ok"))])
    generate.answer(COL, FakeEmbedder(), "q", k=1, client=client)
    assert [r["tool_choice"]["type"] for r in client.requests] == ["auto", "auto", "none"]


def test_refusal_is_reported_not_hidden():
    out = generate.answer(COL, FakeEmbedder(), "q", k=1, client=FakeClient([resp("refusal")]))
    assert out["answer"] is None and out["note"] == "stopped: refusal"


def test_unknown_article_returns_message():
    client = FakeClient([resp("tool_use", tool_use("L9999-9")), resp("end_turn", text("introuvable"))])
    generate.answer(COL, FakeEmbedder(), "q", k=1, client=client)
    assert client.requests[1]["messages"][-1]["content"][0]["content"] == "article introuvable"


def test_no_key_means_retrieval_only(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = generate.answer(COL, FakeEmbedder(), "q", k=2)
    assert out["answer"] is None and len(out["passages"]) == 2


def test_normalize_article():
    assert normalize_article("l. 5121-8") == "L5121-8"
    assert normalize_article("Article L.5121-14-1") == "L5121-14-1"
