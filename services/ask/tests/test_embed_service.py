import httpx
import pytest

from src.api.v1.embed.embed_service import (
    MlInferenceUnavailableError,
    get_embeddings,
)


def _client_with_transport(transport: httpx.MockTransport) -> type[httpx.AsyncClient]:
    """Monkeypatch target: httpx.AsyncClient bound to a fixed MockTransport."""

    class _PatchedAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    return _PatchedAsyncClient


async def test_returns_empty_list_without_calling_network():
    result = await get_embeddings([], base_url="http://ml-inference-service:8000")
    assert result == []


async def test_returns_vectors_on_success(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/embeddings/encode"
        return httpx.Response(200, json={"vectors": [[0.1, 0.2]], "count": 1})

    monkeypatch.setattr(
        "src.api.v1.embed.embed_service.httpx.AsyncClient",
        _client_with_transport(httpx.MockTransport(handler)),
    )

    result = await get_embeddings(["hello"], base_url="http://ml-inference-service:8000")
    assert result == [[0.1, 0.2]]


async def test_raises_on_http_error_status(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"detail": "boom"})

    monkeypatch.setattr(
        "src.api.v1.embed.embed_service.httpx.AsyncClient",
        _client_with_transport(httpx.MockTransport(handler)),
    )

    with pytest.raises(MlInferenceUnavailableError):
        await get_embeddings(["hello"], base_url="http://ml-inference-service:8000")


async def test_raises_on_connection_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    monkeypatch.setattr(
        "src.api.v1.embed.embed_service.httpx.AsyncClient",
        _client_with_transport(httpx.MockTransport(handler)),
    )

    with pytest.raises(MlInferenceUnavailableError):
        await get_embeddings(["hello"], base_url="http://ml-inference-service:8000")
