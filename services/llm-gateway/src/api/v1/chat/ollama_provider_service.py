"""Fournisseur local : Ollama (/api/chat, non streaming) — GPU si présent, sinon CPU.

Les données ne quittent pas l'infrastructure : c'est le seul fournisseur
autorisé pour une requête "sensitive" ou avec ZERO_CLOUD. Choisir un modèle
qui gère l'appel d'outils (ex. qwen2.5, llama3.1) pour un usage agent.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from src.api.v1.chat.chat_model import ChatRequest, ChatResult, ProviderError
from src.api.v1.chat.ollama_convert_utils import (
    from_ollama_message,
    to_ollama_messages,
    to_ollama_tools,
)


class OllamaProvider:
    """Implémentation Ollama de ChatProvider."""

    name = "ollama"

    def __init__(
        self, url: str, model: str, timeout_s: float, client: httpx.Client | None = None
    ) -> None:
        """url : base de l'API Ollama (ex. http://ollama:11434)."""
        self._model = model
        self._client = client or httpx.Client(
            base_url=url,
            timeout=timeout_s,
            verify=os.environ.get("REQUESTS_CA_BUNDLE", True),
        )

    def chat(self, request: ChatRequest, max_tokens: int) -> ChatResult:
        """Un tour de conversation (outils compris)."""
        body: dict[str, Any] = {
            "model": self._model,
            "messages": to_ollama_messages(request.system, request.messages),
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        if request.tools:
            body["tools"] = to_ollama_tools(request.tools)
        try:
            resp = self._client.post("/api/chat", json=body)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(502, f"Ollama a répondu {exc.response.status_code}.") from exc
        except httpx.TimeoutException as exc:
            raise ProviderError(504, "Ollama trop lent (timeout).") from exc
        except httpx.RequestError as exc:
            raise ProviderError(502, "Ollama injoignable.") from exc
        data = resp.json()
        content, stop_reason = from_ollama_message(data.get("message", {}), data.get("done_reason"))
        return ChatResult(
            provider=self.name,
            model=str(data.get("model", self._model)),
            stop_reason=stop_reason,
            content=content,
            usage={
                "input_tokens": int(data.get("prompt_eval_count", 0)),
                "output_tokens": int(data.get("eval_count", 0)),
            },
        )
