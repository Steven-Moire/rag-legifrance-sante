import pytest
from httpx import ASGITransport, AsyncClient

import src.api.v1.embed.embed_router as embed_module
from src.api.v1.embed.embed_service import MlInferenceUnavailableError
from src.main import app


@pytest.mark.asyncio
async def test_embed_without_configured_url_returns_503(monkeypatch):
    monkeypatch.setattr(embed_module.settings, "ml_inference_service_url", None)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/embed", json={"texts": ["hello"]})
    assert response.status_code == 503


@pytest.mark.asyncio
async def test_embed_returns_vectors_from_ml_inference_service(monkeypatch):
    monkeypatch.setattr(
        embed_module.settings, "ml_inference_service_url", "http://ml-inference-service:8000"
    )

    async def fake_get_embeddings(texts, base_url):
        assert base_url == "http://ml-inference-service:8000"
        return [[0.1, 0.2] for _ in texts]

    monkeypatch.setattr(embed_module, "get_embeddings", fake_get_embeddings)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/embed", json={"texts": ["hello", "world"]})

    assert response.status_code == 200
    assert response.json() == {"vectors": [[0.1, 0.2], [0.1, 0.2]]}


@pytest.mark.asyncio
async def test_embed_propagates_ml_inference_unavailable_as_503(monkeypatch):
    monkeypatch.setattr(
        embed_module.settings, "ml_inference_service_url", "http://ml-inference-service:8000"
    )

    async def failing_get_embeddings(texts, base_url):
        raise MlInferenceUnavailableError("ml-inference-service injoignable")

    monkeypatch.setattr(embed_module, "get_embeddings", failing_get_embeddings)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/embed", json={"texts": ["hello"]})

    assert response.status_code == 503
