"""Answer generation with ONE tool (function calling): get_article.

The model first sees the top-k passages. If it needs the text of an article
a passage refers to, it can call get_article(article). Without ANTHROPIC_API_KEY
the code falls back to returning the passages only (no generation).
"""
import os

from . import config
from .retrieve import get_article, search

MAX_ROUNDS = 3  # at most 2 tool rounds, then the model must answer: no open-ended agent loop

SYSTEM = (
    f"Tu réponds en français à des questions de droit à partir du {config.CODE_NAME}. "
    "Réponds uniquement à partir des articles fournis. Cite chaque affirmation sous la forme "
    "(article L1234-5). Si les articles ne contiennent pas la réponse, dis-le. "
    "Ce n'est pas un avis juridique."
)

TOOLS = [{
    "name": "get_article",
    "description": "Retourne le texte exact d'un article du code à partir de son numéro (ex: 'L5121-1'). "
                   "À utiliser quand un article cité ou renvoyé par un autre article doit être lu en entier.",
    "input_schema": {
        "type": "object",
        "properties": {"article": {"type": "string"}},
        "required": ["article"],
    },
}]


def format_context(passages: list[dict]) -> str:
    return "\n\n".join(f"[article {p['article']}] ({p['hierarchy']})\n{p['text']}" for p in passages)


def run_tool(col, block) -> dict:
    if block.name != "get_article":
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": f"outil inconnu : {block.name}"}
    found = get_article(col, str(block.input.get("article", "")))
    return {"type": "tool_result", "tool_use_id": block.id,
            "content": format_context(found) or "article introuvable"}


def answer(col, embedder, question: str, k: int = config.TOP_K, client=None) -> dict:
    passages = search(col, embedder, question, k)
    if client is None and not os.getenv("ANTHROPIC_API_KEY"):
        return {"answer": None, "passages": passages, "note": "no LLM key: retrieval only"}
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    messages = [{"role": "user", "content": f"Articles :\n{format_context(passages)}\n\nQuestion: {question}"}]
    tool_calls = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    for round_ in range(MAX_ROUNDS):
        last = round_ == MAX_ROUNDS - 1
        resp = client.beta.messages.create(
            model=config.LLM_MODEL,
            max_tokens=4000,                      # thinking tokens count here too: keep room for the answer
            output_config={"effort": "low"},      # short Q&A over given passages
            system=SYSTEM,
            tools=TOOLS,
            tool_choice={"type": "none"} if last else {"type": "auto"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                  # on a safety refusal, the API retries on a fallback model
            messages=messages,
        )
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens
        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for b in resp.content:
                if b.type == "tool_use":
                    tool_calls.append(dict(b.input))
                    results.append(run_tool(col, b))
            messages.append({"role": "user", "content": results})
            continue
        text = "".join(b.text for b in resp.content if b.type == "text")
        out = {"answer": text or None, "passages": passages, "tool_calls": tool_calls,
               "model": resp.model, "usage": usage}
        if resp.stop_reason != "end_turn":   # refusal, max_tokens...: say it instead of pretending
            out["note"] = f"stopped: {resp.stop_reason}"
        return out
    return {"answer": None, "passages": passages, "tool_calls": tool_calls, "usage": usage,
            "note": "tool loop limit reached"}
