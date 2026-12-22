"""Tests du domaine passages : découpage, stockages local/Qdrant, service, routes."""

import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.v1 import router
from src.api.v1.passages import passages_service
from src.api.v1.passages.chunking_utils import chunk_text
from src.api.v1.passages.local_store_service import LocalVectorStore
from src.api.v1.passages.passages_model import Passage, SearchHit
from src.api.v1.passages.qdrant_store_service import QdrantVectorStore
from src.main import app

client = TestClient(app)

_VOCAB = ["chat", "chien", "voiture", "avion", "pomme"]


def _fake_encode(texts: list[str], prefix: str) -> list[list[float]]:
    """Encodeur déterministe : un axe par mot du vocabulaire, vecteur normalisé."""
    out = []
    for t in texts:
        v = np.array([t.lower().count(w) for w in _VOCAB], dtype=np.float32) + 1e-6
        out.append((v / np.linalg.norm(v)).tolist())
    return out


def _passage(doc: str, i: int, text: str) -> Passage:
    return Passage(doc=doc, chunk_index=i, text=text, vector=_fake_encode([text], "passage")[0])


# ── chunk_text ─────────────────────────────────────────────────────────────


class TestChunkText:
    def test_overlapping_chunks_without_trailing_remnant(self):
        words = " ".join(f"m{i}" for i in range(10))
        assert chunk_text(words, size=4, overlap=1) == [
            "m0 m1 m2 m3",
            "m3 m4 m5 m6",
            "m6 m7 m8 m9",
        ]

    def test_short_and_empty_texts(self):
        assert chunk_text("un deux", size=4, overlap=1) == ["un deux"]
        assert chunk_text("   ", size=4, overlap=1) == []

    @pytest.mark.parametrize(("size", "overlap"), [(0, 0), (4, 4), (4, -1)])
    def test_invalid_parameters(self, size, overlap):
        with pytest.raises(ValueError):
            chunk_text("a b c", size=size, overlap=overlap)


# ── LocalVectorStore ───────────────────────────────────────────────────────


class TestLocalVectorStore:
    def test_search_returns_closest_passages_first(self, tmp_path):
        store = LocalVectorStore(tmp_path)
        store.upsert([_passage("a", 0, "chat chat"), _passage("b", 0, "voiture avion")])
        hits = store.search(_fake_encode(["chat"], "query")[0], top_k=1)
        assert [(h.doc, h.chunk_index) for h in hits] == [("a", 0)]
        assert store.count() == 2

    def test_upsert_replaces_same_key_and_persists(self, tmp_path):
        LocalVectorStore(tmp_path).upsert([_passage("a", 0, "chat")])
        LocalVectorStore(tmp_path).upsert([_passage("a", 0, "pomme")])
        store = LocalVectorStore(tmp_path)
        assert store.count() == 1
        assert store.search(_fake_encode(["pomme"], "query")[0], 1)[0].text == "pomme"

    def test_reset_and_empty_index(self, tmp_path):
        store = LocalVectorStore(tmp_path)
        store.upsert([_passage("a", 0, "chat")])
        store.reset()
        assert store.count() == 0
        assert store.search([1.0, 0, 0, 0, 0], 3) == []
        store.upsert([])  # no-op


# ── QdrantVectorStore (API REST simulée) ──────────────────────────────────


class _FakeQdrant:
    """Mini-Qdrant en mémoire derrière httpx.MockTransport."""

    def __init__(self):
        self.points: dict[str, dict] = {}
        self.exists = False
        self.calls: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        self.calls.append((method, path))
        if path == "/collections/passages":
            if method == "GET":
                return httpx.Response(200 if self.exists else 404, json={})
            if method == "PUT":
                self.exists = True
                return httpx.Response(200, json={"result": True})
            if method == "DELETE":
                was = self.exists
                self.exists, self.points = False, {}
                return httpx.Response(200 if was else 404, json={})
        if not self.exists:
            return httpx.Response(404, json={})
        body = json.loads(request.content or b"{}")
        if path.endswith("/points") and method == "PUT":
            for p in body["points"]:
                self.points[p["id"]] = p
            return httpx.Response(200, json={"result": {}})
        if path.endswith("/points/count"):
            return httpx.Response(200, json={"result": {"count": len(self.points)}})
        if path.endswith("/points/query"):
            q = np.array(body["query"])
            ranked = sorted(self.points.values(), key=lambda p: -float(np.dot(q, p["vector"])))
            pts = [
                {"score": float(np.dot(q, p["vector"])), "payload": p["payload"]}
                for p in ranked[: body["limit"]]
            ]
            return httpx.Response(200, json={"result": {"points": pts}})
        return httpx.Response(400, json={})


class TestQdrantVectorStore:
    @pytest.fixture
    def fake(self):
        return _FakeQdrant()

    @pytest.fixture
    def store(self, fake):
        http = httpx.Client(base_url="http://qdrant", transport=httpx.MockTransport(fake.handler))
        return QdrantVectorStore("http://qdrant", "passages", client=http)

    def test_empty_collection(self, store):
        assert store.count() == 0
        assert store.search([1.0, 0, 0, 0, 0], 3) == []
        store.reset()  # 404 toléré

    def test_upsert_creates_collection_and_search_ranks(self, store, fake):
        store.upsert([_passage("a", 0, "chat chat"), _passage("b", 0, "voiture")])
        assert ("PUT", "/collections/passages") in fake.calls
        assert store.count() == 2
        hits = store.search(_fake_encode(["voiture"], "query")[0], 1)
        assert hits[0].doc == "b"

    def test_same_passage_key_is_not_duplicated(self, store):
        store.upsert([_passage("a", 0, "chat")])
        store.upsert([_passage("a", 0, "chien")])
        assert store.count() == 1


# ── passages_service ───────────────────────────────────────────────────────


class TestPassagesService:
    def test_build_passages_encodes_in_batches(self):
        calls = []

        def encode(texts, prefix):
            calls.append((len(texts), prefix))
            return _fake_encode(texts, prefix)

        texts = {"d1": " ".join(["chat"] * 10), "d2": "voiture"}
        passages = passages_service.build_passages(texts, encode, 4, 1, batch=2)
        assert [(p.doc, p.chunk_index) for p in passages][:2] == [("d1", 0), ("d1", 1)]
        assert all(prefix == "passage" for _, prefix in calls)
        assert max(n for n, _ in calls) <= 2

    def test_run_indexing_success_then_error(self, tmp_path):
        store = LocalVectorStore(tmp_path)
        passages_service.run_indexing(lambda: {"d1": "chat chien"}, _fake_encode, store, 4, 1, 8)
        assert passages_service._index_state["status"] == "done"
        assert passages_service._index_state["passage_count"] == 1
        passages_service.run_indexing(lambda: {}, _fake_encode, store, 4, 1, 8)
        assert passages_service._index_state["status"] == "error"
        assert "embeddings/build" in passages_service._index_state["error"]

    def test_search_uses_query_prefix(self, tmp_path):
        store = LocalVectorStore(tmp_path)
        store.upsert([_passage("a", 0, "pomme")])
        seen = []

        def encode(texts, prefix):
            seen.append(prefix)
            return _fake_encode(texts, prefix)

        hits = passages_service.search_passages("pomme", 1, encode, store)
        assert seen == ["query"] and hits[0].doc == "a"


# ── Routes /v1/passages/* ──────────────────────────────────────────────────


class TestPassagesRoutes:
    @pytest.fixture(autouse=True)
    def _isolated(self, tmp_path, monkeypatch):
        monkeypatch.setattr(router._PASSAGES_CFG, "store", LocalVectorStore(tmp_path))
        monkeypatch.setitem(router._PASSAGES_CFG.state, "status", "idle")

    def test_search_returns_hits_and_caps_top_k(self, monkeypatch):
        captured = {}

        def fake_search(query, top_k):
            captured["top_k"] = top_k
            return [SearchHit(doc="a", chunk_index=2, text="extrait", score=0.9)]

        monkeypatch.setattr(router._PASSAGES_CFG, "search_fn", fake_search)
        r = client.post("/v1/passages/search", json={"query": "q", "top_k": 999})
        assert r.status_code == 200
        assert captured["top_k"] == router._PASSAGES_CFG.top_k_max
        assert r.json()["results"][0] == {
            "doc": "a",
            "chunk_index": 2,
            "text": "extrait",
            "score": 0.9,
        }

    def test_search_rejects_empty_and_too_long_queries(self):
        assert client.post("/v1/passages/search", json={"query": ""}).status_code == 422
        long_query = "x" * (router._PASSAGES_CFG.query_max_chars + 1)
        assert client.post("/v1/passages/search", json={"query": long_query}).status_code == 422

    def test_index_runs_in_background_and_refuses_concurrent_run(self, monkeypatch):
        ran = []
        monkeypatch.setattr(router._PASSAGES_CFG, "index_fn", lambda: ran.append(1))
        r = client.post("/v1/passages/index")
        assert r.status_code == 200 and ran == [1]
        monkeypatch.setitem(router._PASSAGES_CFG.state, "status", "running")
        assert client.post("/v1/passages/index").status_code == 409

    def test_status_reports_indexed_count(self):
        router._PASSAGES_CFG.store.upsert([_passage("a", 0, "chat")])
        body = client.get("/v1/passages/status").json()
        assert body["indexed"] == 1

    def test_status_survives_store_error(self, monkeypatch):
        class _Broken:
            def count(self):
                raise RuntimeError("qdrant down")

        monkeypatch.setattr(router._PASSAGES_CFG, "store", _Broken())
        body = client.get("/v1/passages/status").json()
        assert body["indexed"] is None and "qdrant down" in body["store_error"]

    def test_router_wiring_reads_processed_texts(self, tmp_path, monkeypatch):
        (tmp_path / "doc1.txt").write_text("chat chien", encoding="utf-8")
        monkeypatch.setattr(router, "_DATA_PROCESSED_PATH", tmp_path)
        assert router._load_processed_texts() == {"doc1": "chat chien"}
        monkeypatch.setattr(router, "_DATA_PROCESSED_PATH", tmp_path / "absent")
        assert router._load_processed_texts() == {}

    def test_store_selection_follows_qdrant_url(self, monkeypatch):
        monkeypatch.setattr(router, "_QDRANT_URL", "")
        assert isinstance(router._make_passage_store(), LocalVectorStore)
        monkeypatch.setattr(router, "_QDRANT_URL", "http://qdrant:6333")
        assert isinstance(router._make_passage_store(), QdrantVectorStore)

    def test_index_then_search_end_to_end_with_fake_encoder(self, tmp_path, monkeypatch):
        processed = tmp_path / "processed"
        processed.mkdir()
        (processed / "animaux.txt").write_text("chat chien chat", encoding="utf-8")
        (processed / "transport.txt").write_text("voiture avion", encoding="utf-8")
        monkeypatch.setattr(router, "_DATA_PROCESSED_PATH", processed)
        monkeypatch.setattr(router, "encode_texts", _fake_encode)
        router._index_passages()
        hits = router._search("avion", 1)
        assert hits[0].doc == "transport"
