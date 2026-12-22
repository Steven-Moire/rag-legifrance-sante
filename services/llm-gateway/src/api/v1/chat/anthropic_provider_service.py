"""Fournisseur cloud : API Messages de Claude via le SDK officiel `anthropic`.

- Non streaming, max_tokens plafonné par la passerelle (16 000 par défaut).
- API stable uniquement (aucun en-tête beta). Un refus du modèle remonte tel
  quel (`stop_reason == "refusal"`) : à l'appelant de le journaliser et de
  s'arrêter, jamais de nouvel essai automatique sur un autre modèle.
- Blocs de contenu renvoyés tels que l'API les produit (thinking compris) : un
  agent doit les renvoyer inchangés au tour suivant.
- Timeouts et nouvelles tentatives (429, 5xx, réseau) gérés par le SDK.
"""

from __future__ import annotations

from typing import Any

import anthropic

from src.api.v1.chat.chat_model import ChatRequest, ChatResult, ProviderError


class AnthropicProvider:
    """Implémentation Claude de ChatProvider."""

    name = "anthropic"

    def __init__(
        self,
        model: str,
        timeout_s: float,
        max_retries: int,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        """Client SDK : credentials lus dans l'environnement (ANTHROPIC_API_KEY)."""
        self._model = model
        self._client = client or anthropic.Anthropic(timeout=timeout_s, max_retries=max_retries)

    def chat(self, request: ChatRequest, max_tokens: int) -> ChatResult:
        """Un tour de conversation (outils compris)."""
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": [m.model_dump() for m in request.messages],
        }
        if request.system:
            kwargs["system"] = request.system
        if request.tools:
            kwargs["tools"] = [t.model_dump() for t in request.tools]
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.BadRequestError as exc:
            raise ProviderError(400, f"Requête refusée par l'API Claude : {exc.message}") from exc
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ProviderError(502, "Credentials Claude invalides ou insuffisants.") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError(429, "Quota API Claude atteint — réessayer plus tard.") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(502, f"Erreur de l'API Claude ({exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:  # inclut APITimeoutError
            raise ProviderError(504, "API Claude injoignable ou trop lente.") from exc
        return ChatResult(
            provider=self.name,
            model=response.model,
            stop_reason=response.stop_reason or "",
            content=[b.model_dump(mode="json", exclude_none=True) for b in response.content],
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        )
