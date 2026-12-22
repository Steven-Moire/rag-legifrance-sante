"""llm-gateway — endpoints /v1/chat et /v1/providers.

POST /v1/chat      : un tour de conversation (outils compris), routé vers le
                     fournisseur autorisé par la politique (routing_service)
GET  /v1/providers : fournisseurs configurés et politique active (diagnostic)

Chaque appel écrit une ligne de journal d'audit (fournisseur, modèle,
sensibilité, stop_reason, tokens, durée) — jamais le contenu des messages.

Pas de `from __future__ import annotations` ici — même raison que dans les
autres templates : casse `typing.get_type_hints()` sur un handler enregistré
via `functools.partial` (le corps Pydantic ne serait plus reconnu -> 422).
"""

import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any

from fastapi import APIRouter, HTTPException

from src.api.v1.chat.chat_model import ChatProvider, ChatRequest, ProviderError
from src.api.v1.chat.routing_service import RoutingError, RoutingPolicy, choose_provider

logger = logging.getLogger(__name__)


@dataclass
class ChatRoutesConfig:
    """Dépendances des endpoints (construites par router.py, lues à chaque appel)."""

    providers: Mapping[str, ChatProvider]
    policy: RoutingPolicy
    max_tokens_cap: int


def _chat_handler(cfg: ChatRoutesConfig, body: ChatRequest) -> dict[str, Any]:
    """Route la requête, appelle le fournisseur, renvoie la réponse normalisée."""
    try:
        name = choose_provider(cfg.policy, body.sensitivity, body.provider)
    except RoutingError as exc:
        logger.warning("chat refusé : %s", exc.detail)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    max_tokens = min(body.max_tokens, cfg.max_tokens_cap)
    start = time.monotonic()
    try:
        result = cfg.providers[name].chat(body, max_tokens)
    except ProviderError as exc:
        logger.error("chat échec provider=%s status=%s : %s", name, exc.status_code, exc.detail)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    # Faux positif : « tokens » = nombre de tokens consommés (entiers), aucun secret.
    # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure  # noqa: E501 — identifiant de règle non sécable
    logger.info(
        "chat provider=%s model=%s sensitivity=%s stop_reason=%s input_tokens=%s "
        "output_tokens=%s duration_ms=%d",
        result.provider,
        result.model,
        body.sensitivity,
        result.stop_reason,
        result.usage.get("input_tokens"),
        result.usage.get("output_tokens"),
        (time.monotonic() - start) * 1000,
    )
    return {
        "provider": result.provider,
        "model": result.model,
        "stop_reason": result.stop_reason,
        "content": result.content,
        "usage": result.usage,
        "max_tokens": max_tokens,
    }


def _providers_handler(cfg: ChatRoutesConfig) -> dict[str, Any]:
    """Fournisseurs configurés et politique de routage active."""
    return {
        "configured": sorted(cfg.policy.configured),
        "allowed": sorted(cfg.policy.allowed),
        "zero_cloud": cfg.policy.zero_cloud,
        "public_provider": cfg.policy.public_provider,
        "max_tokens_cap": cfg.max_tokens_cap,
    }


def register_chat_routes(router: APIRouter, cfg: ChatRoutesConfig) -> None:
    """Enregistre /chat et /providers sur router."""
    router.add_api_route("/chat", partial(_chat_handler, cfg), methods=["POST"])
    router.add_api_route("/providers", partial(_providers_handler, cfg), methods=["GET"])
