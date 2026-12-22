"""Conversion format Claude (blocs de contenu) <-> format Ollama /api/chat (fonctions pures).

Aller : text -> content ; tool_use (assistant) -> tool_calls ; tool_result
(user) -> messages role "tool". Les blocs propres à Claude (thinking,
…) sont ignorés : Ollama ne les connaît pas.
Retour : content -> bloc text ; tool_calls -> blocs tool_use (id généré).
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from src.api.v1.chat.chat_model import ChatMessage, ToolSpec


def _result_text(block: dict[str, Any]) -> str:
    """Texte d'un bloc tool_result (chaîne ou liste de blocs text)."""
    content = block.get("content", "")
    if isinstance(content, str):
        return content
    return "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict))


def _convert_blocks(
    role: str, blocks: list[dict[str, Any]], tool_names: dict[str, str]
) -> list[dict[str, Any]]:
    """Convertit les blocs d'un message (tool_names : id de tool_use -> nom, complété ici)."""
    texts: list[str] = []
    calls: list[dict[str, Any]] = []
    out: list[dict[str, Any]] = []
    for block in blocks:
        kind = block.get("type")
        if kind == "text":
            texts.append(str(block.get("text", "")))
        elif kind == "tool_use":
            tool_names[str(block["id"])] = str(block["name"])
            calls.append({"function": {"name": block["name"], "arguments": block.get("input", {})}})
        elif kind == "tool_result":
            out.append(
                {
                    "role": "tool",
                    "tool_name": tool_names.get(str(block.get("tool_use_id")), ""),
                    "content": _result_text(block),
                }
            )
    if texts or calls:
        msg: dict[str, Any] = {"role": role, "content": "\n".join(texts)}
        if calls:
            msg["tool_calls"] = calls
        out.append(msg)
    return out


def to_ollama_messages(system: str | None, messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Historique au format Ollama (system en tête si fourni)."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    tool_names: dict[str, str] = {}
    for m in messages:
        if isinstance(m.content, str):
            out.append({"role": m.role, "content": m.content})
        else:
            out.extend(_convert_blocks(m.role, m.content, tool_names))
    return out


def to_ollama_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    """Outils au format « function » d'Ollama."""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.input_schema,
            },
        }
        for t in tools
    ]


def from_ollama_message(
    message: dict[str, Any], done_reason: str | None
) -> tuple[list[dict[str, Any]], str]:
    """Réponse Ollama -> (blocs de contenu au format Claude, stop_reason)."""
    content: list[dict[str, Any]] = []
    text = str(message.get("content") or "")
    if text:
        content.append({"type": "text", "text": text})
    calls = message.get("tool_calls") or []
    for call in calls:
        fn = call.get("function", {})
        args = fn.get("arguments", {})
        content.append(
            {
                "type": "tool_use",
                "id": f"toolu_ollama_{uuid.uuid4().hex[:16]}",
                "name": fn.get("name", ""),
                "input": json.loads(args) if isinstance(args, str) else args,
            }
        )
    if calls:
        return content, "tool_use"
    return content, "max_tokens" if done_reason == "length" else "end_turn"
