"""Routes /v1/chat et /v1/providers, et composition des fournisseurs (router.py)."""

import logging
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import src.api.v1.router as router_module
from src.api.v1.chat.chat_model import ChatRequest, ChatResult, ProviderError
from src.api.v1.chat.routing_service import RoutingPolicy
from src.main import app

_LOCAL = RoutingPolicy(
    configured=frozenset({"ollama"}),
    allowed=frozenset({"ollama", "anthropic"}),
    zero_cloud=False,
    public_provider="anthropic",
)
_BODY = {"messages": [{"role": "user", "content": "contenu confidentiel"}], "max_tokens": 50000}


class _FakeProvider:
    """Fournisseur de test : enregistre l'appel, renvoie une réponse fixe ou lève."""

    name = "ollama"

    def __init__(self, error: ProviderError | None = None) -> None:
        """error : exception à lever au lieu de répondre."""
        self.error = error
        self.calls: list[tuple[ChatRequest, int]] = []

    def chat(self, request: ChatRequest, max_tokens: int) -> ChatResult:
        """Enregistre l'appel et renvoie une réponse fixe."""
        self.calls.append((request, max_tokens))
        if self.error:
            raise self.error
        return ChatResult(
            provider="ollama",
            model="qwen-test",
            stop_reason="end_turn",
            content=[{"type": "text", "text": "ok"}],
            usage={"input_tokens": 4, "output_tokens": 1},
        )


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Client HTTP de l'application."""
    with TestClient(app) as test_client:
        yield test_client


def _install(monkeypatch: pytest.MonkeyPatch, provider: _FakeProvider) -> None:
    """Remplace fournisseurs et politique dans _CHAT_CFG (R13 : lus à chaque appel)."""
    monkeypatch.setattr(router_module._CHAT_CFG, "providers", {"ollama": provider})
    monkeypatch.setattr(router_module._CHAT_CFG, "policy", _LOCAL)
    monkeypatch.setattr(router_module._CHAT_CFG, "max_tokens_cap", 1000)


def test_chat_routes_and_caps_max_tokens(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Réponse normalisée, max_tokens plafonné, journal d'audit sans le contenu."""
    provider = _FakeProvider()
    _install(monkeypatch, provider)
    with caplog.at_level(logging.INFO):
        resp = client.post("/v1/chat", json=_BODY)
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "ollama"
    assert body["max_tokens"] == 1000
    assert body["content"] == [{"type": "text", "text": "ok"}]
    assert provider.calls[0][1] == 1000
    assert "provider=ollama" in caplog.text
    assert "confidentiel" not in caplog.text


def test_chat_policy_refusal_is_403(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fournisseur cloud demandé pour une donnée sensible : 403, aucun appel."""
    provider = _FakeProvider()
    _install(monkeypatch, provider)
    resp = client.post("/v1/chat", json={**_BODY, "provider": "anthropic"})
    assert resp.status_code == 403
    assert provider.calls == []


def test_chat_provider_error_is_forwarded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ProviderError -> statut HTTP correspondant."""
    _install(monkeypatch, _FakeProvider(error=ProviderError(504, "trop lent")))
    resp = client.post("/v1/chat", json=_BODY)
    assert resp.status_code == 504
    assert resp.json()["detail"] == "trop lent"


def test_chat_rejects_empty_messages(client: TestClient) -> None:
    """Validation Pydantic : au moins un message."""
    assert client.post("/v1/chat", json={"messages": []}).status_code == 422


def test_providers_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Politique active exposée."""
    _install(monkeypatch, _FakeProvider())
    body = client.get("/v1/providers").json()
    assert body == {
        "configured": ["ollama"],
        "allowed": ["anthropic", "ollama"],
        "zero_cloud": False,
        "public_provider": "anthropic",
        "max_tokens_cap": 1000,
    }


def test_health(client: TestClient) -> None:
    """Health check."""
    assert client.get("/v1/health").json() == {"status": "healthy", "service": "llm-gateway"}


def test_build_providers_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ollama si OLLAMA_URL, Claude si clé présente."""
    anthropic_cls = MagicMock()
    monkeypatch.setattr(router_module, "AnthropicProvider", anthropic_cls)
    monkeypatch.setattr(router_module, "_OLLAMA_URL", "http://ollama:11434")
    monkeypatch.setattr(router_module, "_ANTHROPIC_ENABLED", True)
    monkeypatch.setattr(router_module, "_ZERO_CLOUD", False)
    assert set(router_module._build_providers()) == {"ollama", "anthropic"}


def test_build_providers_zero_cloud_never_builds_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    """ZERO_CLOUD : le client Claude n'est même pas instancié."""
    anthropic_cls = MagicMock()
    monkeypatch.setattr(router_module, "AnthropicProvider", anthropic_cls)
    monkeypatch.setattr(router_module, "_OLLAMA_URL", "")
    monkeypatch.setattr(router_module, "_ANTHROPIC_ENABLED", True)
    monkeypatch.setattr(router_module, "_ZERO_CLOUD", True)
    assert router_module._build_providers() == {}
    anthropic_cls.assert_not_called()
