"""llm-gateway — routes v1 (composition).

Seul importeur de chat_config et des fournisseurs (edge=1, cf.
.claude/rules/python/import_cascade.md R12) : construit les fournisseurs
configurés (Ollama si OLLAMA_URL, Claude si ANTHROPIC_API_KEY) et la politique
de routage, puis les injecte via _CHAT_CFG — l'objet que les tests patchent.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.api.v1.chat.anthropic_provider_service import AnthropicProvider
from src.api.v1.chat.chat_config import (
    _ALLOWED_PROVIDERS,
    _ANTHROPIC_ENABLED,
    _ANTHROPIC_MAX_RETRIES,
    _ANTHROPIC_MODEL,
    _ANTHROPIC_TIMEOUT_S,
    _MAX_TOKENS_CAP,
    _OLLAMA_MODEL,
    _OLLAMA_TIMEOUT_S,
    _OLLAMA_URL,
    _PUBLIC_PROVIDER,
    _ZERO_CLOUD,
)
from src.api.v1.chat.chat_model import ChatProvider
from src.api.v1.chat.chat_router import ChatRoutesConfig, register_chat_routes
from src.api.v1.chat.ollama_provider_service import OllamaProvider
from src.api.v1.chat.routing_service import RoutingPolicy

api_router = APIRouter()


def _build_providers() -> dict[str, ChatProvider]:
    """Fournisseurs réellement configurés — ZERO_CLOUD n'instancie même pas Claude."""
    providers: dict[str, ChatProvider] = {}
    if _OLLAMA_URL:
        providers["ollama"] = OllamaProvider(_OLLAMA_URL, _OLLAMA_MODEL, _OLLAMA_TIMEOUT_S)
    if _ANTHROPIC_ENABLED and not _ZERO_CLOUD:
        providers["anthropic"] = AnthropicProvider(
            _ANTHROPIC_MODEL, _ANTHROPIC_TIMEOUT_S, _ANTHROPIC_MAX_RETRIES
        )
    return providers


_PROVIDERS = _build_providers()

_CHAT_CFG = ChatRoutesConfig(
    providers=_PROVIDERS,
    policy=RoutingPolicy(
        configured=frozenset(_PROVIDERS),
        allowed=_ALLOWED_PROVIDERS,
        zero_cloud=_ZERO_CLOUD,
        public_provider=_PUBLIC_PROVIDER,
    ),
    max_tokens_cap=_MAX_TOKENS_CAP,
)

register_chat_routes(api_router, _CHAT_CFG)
