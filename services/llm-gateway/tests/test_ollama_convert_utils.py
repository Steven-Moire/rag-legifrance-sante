"""Conversion format Claude <-> format Ollama."""

from src.api.v1.chat.chat_model import ChatMessage, ToolSpec
from src.api.v1.chat.ollama_convert_utils import (
    from_ollama_message,
    to_ollama_messages,
    to_ollama_tools,
)


def test_plain_text_messages_with_system() -> None:
    """Texte simple : recopié, system placé en tête."""
    out = to_ollama_messages("Sois bref.", [ChatMessage(role="user", content="Bonjour")])
    assert out == [
        {"role": "system", "content": "Sois bref."},
        {"role": "user", "content": "Bonjour"},
    ]


def test_tool_round_trip_blocks() -> None:
    """tool_use -> tool_calls ; tool_result -> message role tool avec le nom de l'outil."""
    messages = [
        ChatMessage(role="user", content="Météo à Paris ?"),
        ChatMessage(
            role="assistant",
            content=[
                {"type": "thinking", "thinking": "…", "signature": "sig"},
                {"type": "text", "text": "Je regarde."},
                {"type": "tool_use", "id": "toolu_1", "name": "meteo", "input": {"ville": "Paris"}},
            ],
        ),
        ChatMessage(
            role="user",
            content=[
                {
                    "type": "tool_result",
                    "tool_use_id": "toolu_1",
                    "content": [{"type": "text", "text": "18°C"}],
                }
            ],
        ),
    ]
    out = to_ollama_messages(None, messages)
    assert out[1] == {
        "role": "assistant",
        "content": "Je regarde.",
        "tool_calls": [{"function": {"name": "meteo", "arguments": {"ville": "Paris"}}}],
    }
    assert out[2] == {"role": "tool", "tool_name": "meteo", "content": "18°C"}
    assert len(out) == 3  # le bloc thinking est ignoré


def test_tool_result_with_string_content_and_unknown_id() -> None:
    """tool_result en chaîne, id inconnu : nom vide mais contenu conservé."""
    out = to_ollama_messages(
        None,
        [
            ChatMessage(
                role="user",
                content=[{"type": "tool_result", "tool_use_id": "x", "content": "ok"}],
            )
        ],
    )
    assert out == [{"role": "tool", "tool_name": "", "content": "ok"}]


def test_tools_to_function_format() -> None:
    """Outils au format function d'Ollama."""
    schema = {"type": "object", "properties": {"ville": {"type": "string"}}}
    tools = [ToolSpec(name="meteo", description="Météo", input_schema=schema)]
    assert to_ollama_tools(tools) == [
        {
            "type": "function",
            "function": {"name": "meteo", "description": "Météo", "parameters": schema},
        }
    ]


def test_from_ollama_text_end_turn() -> None:
    """Réponse texte simple : un bloc text, end_turn."""
    content, stop = from_ollama_message({"content": "Salut"}, "stop")
    assert content == [{"type": "text", "text": "Salut"}]
    assert stop == "end_turn"


def test_from_ollama_length_is_max_tokens() -> None:
    """done_reason=length : max_tokens."""
    _, stop = from_ollama_message({"content": "tronqu"}, "length")
    assert stop == "max_tokens"


def test_from_ollama_tool_calls() -> None:
    """tool_calls -> blocs tool_use (arguments JSON en chaîne décodés), stop tool_use."""
    content, stop = from_ollama_message(
        {
            "content": "",
            "tool_calls": [
                {"function": {"name": "meteo", "arguments": {"ville": "Lyon"}}},
                {"function": {"name": "heure", "arguments": '{"tz": "UTC"}'}},
            ],
        },
        "stop",
    )
    assert stop == "tool_use"
    assert [b["name"] for b in content] == ["meteo", "heure"]
    assert content[1]["input"] == {"tz": "UTC"}
    assert all(b["id"].startswith("toolu_ollama_") for b in content)
    assert content[0]["id"] != content[1]["id"]
