"""Input bounds of /ask. The search itself is replaced by a stub: no model, no Chroma."""
import pytest
from fastapi.testclient import TestClient

from rag import api


@pytest.fixture
def client(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "get_collection", lambda: None)
    monkeypatch.setattr(api, "get_embedder", lambda: None)
    monkeypatch.setattr(api, "answer", lambda col, emb, q, k: calls.append((q, k)) or {"answer": None, "passages": []})
    c = TestClient(api.app)
    c.calls = calls
    return c


def test_valid_question_reaches_the_search(client):
    r = client.post("/ask", json={"question": "  Qu'est-ce qu'une officine ?  ", "k": 3})
    assert r.status_code == 200 and client.calls == [("Qu'est-ce qu'une officine ?", 3)]


@pytest.mark.parametrize("body", [
    {"question": ""},
    {"question": "   "},
    {"question": "x" * (api.MAX_QUESTION_CHARS + 1)},
    {"question": "ok", "k": 0},
    {"question": "ok", "k": api.MAX_K + 1},
    {"question": "ok", "k": -5},
])
def test_out_of_bounds_inputs_are_rejected(client, body):
    assert client.post("/ask", json=body).status_code == 422
    assert client.calls == []
