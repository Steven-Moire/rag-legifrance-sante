"""Contrat de la passerelle : requête/réponse /v1/chat, résultat et interface fournisseur.

Format des messages et des blocs de contenu : celui de l'API Messages de Claude
(text, tool_use, tool_result…) — le plus riche des deux fournisseurs. Le
fournisseur local (Ollama) convertit vers/depuis son propre format ; les blocs
qu'il ne connaît pas (thinking…) sont ignorés à l'aller.

Règle pour un agent : renvoyer au tour suivant le `content` d'une réponse
**tel quel** (y compris les blocs thinking de Claude), sans le réécrire — les
modèles récents refusent un historique modifié.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

Sensitivity = Literal["sensitive", "public"]
ProviderName = Literal["ollama", "anthropic"]

LOCAL_PROVIDERS: frozenset[str] = frozenset({"ollama"})
CLOUD_PROVIDERS: frozenset[str] = frozenset({"anthropic"})


class ToolSpec(BaseModel):
    """Outil exposé au modèle (schéma JSON des arguments)."""

    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})


class ChatMessage(BaseModel):
    """Un tour de conversation : texte simple ou liste de blocs de contenu."""

    role: Literal["user", "assistant"]
    content: str | list[dict[str, Any]]


class ChatRequest(BaseModel):
    """Corps de POST /v1/chat."""

    messages: list[ChatMessage] = Field(min_length=1)
    system: str | None = None
    tools: list[ToolSpec] = Field(default_factory=list)
    max_tokens: int = Field(default=4096, ge=1)
    # Défaut prudent : une requête sans classification est traitée comme sensible
    # (fournisseur local uniquement) — jamais de bascule implicite vers le cloud.
    sensitivity: Sensitivity = "sensitive"
    provider: ProviderName | None = None


class ProviderError(Exception):
    """Échec d'un fournisseur, traduit en statut HTTP de la passerelle."""

    def __init__(self, status_code: int, detail: str) -> None:
        """status_code : 400 (requête refusée), 429 (quota), 502/504 (fournisseur)."""
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class ChatResult:
    """Réponse normalisée d'un fournisseur."""

    provider: str
    model: str
    stop_reason: str  # end_turn | tool_use | max_tokens | refusal | …
    content: list[dict[str, Any]]
    usage: dict[str, int] = field(default_factory=dict)


class ChatProvider(Protocol):
    """Interface commune aux fournisseurs (Ollama, Anthropic)."""

    name: str

    def chat(self, request: ChatRequest, max_tokens: int) -> ChatResult:
        """Exécute un tour de conversation (non streaming)."""
        ...
