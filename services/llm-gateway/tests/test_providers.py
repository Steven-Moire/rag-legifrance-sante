"""Fournisseurs Ollama (transport httpx simulé) et Claude (client SDK simulé)."""

import json
from typing import Any
from unittest.mock import MagicMock

import anthropic
import httpx
import httpx2
import pytest
from anthropic.types import Message

from src.api.v1.chat.anthropic_provider_service import AnthropicProvider
from src.api.v1.chat.chat_model import ChatMessage, ChatRequest, ProviderError, ToolSpec
from src.api.v1.chat.ollama_provider_service import OllamaProvider

_REQUEST = ChatRequest(
    messages=[ChatMessage(role="user", content="Bonjour")],
    system="Sois bref.",
    tools=[ToolSpec(name="meteo")],
)


# ── Ollama ────────────────────────────────────────────────────────────────────


def _ollama(handler: Any) -> OllamaProvider:
    """OllamaProvider branché sur un transport simulé."""
    client = httpx.Client(base_url="http://ollama:11434", transport=httpx.MockTransport(handler))
    return OllamaProvider("http://ollama:11434", "qwen-test", 5.0, client=client)


def test_ollama_chat_success() -> None:
    """Corps envoyé (non streaming, num_predict, outils) et réponse normalisée."""
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "qwen-test",
                "message": {"role": "assistant", "content": "Salut"},
                "done_reason": "stop",
                "prompt_eval_count": 7,
                "eval_count": 2,
            },
        )

    result = _ollama(handler).chat(_REQUEST, 123)
    assert sent["stream"] is False
    assert sent["options"] == {"num_predict": 123}
    assert sent["messages"][0] == {"role": "system", "content": "Sois bref."}
    assert sent["tools"][0]["function"]["name"] == "meteo"
    assert result.provider == "ollama"
    assert result.stop_reason == "end_turn"
    assert result.content == [{"type": "text", "text": "Salut"}]
    assert result.usage == {"input_tokens": 7, "output_tokens": 2}


def test_ollama_default_client_is_built() -> None:
    """Sans client injecté, un httpx.Client est construit sur l'URL donnée."""
    provider = OllamaProvider("http://ollama:11434", "m", 1.0)
    assert str(provider._client.base_url) == "http://ollama:11434"


@pytest.mark.parametrize(
    ("handler", "status"),
    [
        (lambda r: httpx.Response(500, json={"error": "boom"}), 502),
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("lent", request=r)), 504),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("down", request=r)), 502),
    ],
)
def test_ollama_errors_are_translated(handler: Any, status: int) -> None:
    """Erreur HTTP -> 502, timeout -> 504, injoignable -> 502."""
    with pytest.raises(ProviderError) as exc:
        _ollama(handler).chat(_REQUEST, 10)
    assert exc.value.status_code == status


# ── Claude ────────────────────────────────────────────────────────────────────

_HTTP_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _status_error(cls: type[anthropic.APIStatusError], code: int) -> anthropic.APIStatusError:
    """Exception de statut du SDK, construite comme le SDK le fait."""
    return cls("erreur", response=httpx2.Response(code, request=_HTTP_REQUEST), body=None)


def _message(**overrides: Any) -> Message:
    """Réponse de l'API (thinking + text), avec surcharges éventuelles."""
    data: dict[str, Any] = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [
            {"type": "thinking", "thinking": "…", "signature": "sig"},
            {"type": "text", "text": "Salut"},
        ],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 11, "output_tokens": 3},
    }
    data.update(overrides)
    return Message.model_validate(data)


def test_anthropic_chat_success() -> None:
    """Paramètres envoyés (API stable, sans beta) et blocs renvoyés inchangés."""
    client = MagicMock()
    client.messages.create.return_value = _message()
    result = AnthropicProvider("claude-opus-5-5", 5.0, 0, client=client).chat(_REQUEST, 500)

    kwargs = client.messages.create.call_args.kwargs
    assert kwargs["model"] == "claude-opus-5-5"
    assert kwargs["max_tokens"] == 500
    assert "betas" not in kwargs
    assert "fallbacks" not in kwargs
    assert kwargs["system"] == "Sois bref."
    assert kwargs["tools"][0]["name"] == "meteo"
    assert result.content[0] == {"type": "thinking", "thinking": "…", "signature": "sig"}
    assert result.usage == {"input_tokens": 11, "output_tokens": 3}
    assert result.stop_reason == "end_turn"


def test_anthropic_minimal_request_omits_optional_fields() -> None:
    """Sans system ni outils, ces champs ne sont pas envoyés."""
    client = MagicMock()
    client.messages.create.return_value = _message(stop_reason="refusal")
    request = ChatRequest(messages=[ChatMessage(role="user", content="x")])
    result = AnthropicProvider("m", 5.0, 0, client=client).chat(request, 10)
    kwargs = client.messages.create.call_args.kwargs
    assert "system" not in kwargs
    assert "tools" not in kwargs
    assert result.stop_reason == "refusal"


def test_anthropic_default_client_is_built(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans client injecté, le client SDK est construit (clé lue dans l'environnement)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    provider = AnthropicProvider("m", 3.0, 1)
    assert isinstance(provider._client, anthropic.Anthropic)


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (_status_error(anthropic.BadRequestError, 400), 400),
        (_status_error(anthropic.AuthenticationError, 401), 502),
        (_status_error(anthropic.PermissionDeniedError, 403), 502),
        (_status_error(anthropic.RateLimitError, 429), 429),
        (_status_error(anthropic.InternalServerError, 500), 502),
        (anthropic.APIConnectionError(request=_HTTP_REQUEST), 504),
        (anthropic.APITimeoutError(request=_HTTP_REQUEST), 504),
    ],
)
def test_anthropic_errors_are_translated(error: Exception, status: int) -> None:
    """Chaque exception typée du SDK a son statut HTTP de passerelle."""
    client = MagicMock()
    client.messages.create.side_effect = error
    with pytest.raises(ProviderError) as exc:
        AnthropicProvider("m", 5.0, 0, client=client).chat(_REQUEST, 10)
    assert exc.value.status_code == status
