from typing import Annotated

from fastapi import FastAPI
from pydantic import BaseModel, Field, StringConstraints

from . import config
from .embedder import get_embedder
from .generate import answer
from .store import get_collection

app = FastAPI(title="RAG Légifrance")

MAX_QUESTION_CHARS = 500
MAX_K = 20


class Ask(BaseModel):
    # Bounded inputs: an empty or huge question, or a huge k, is rejected with a 422 before any work is done.
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)]
    k: int = Field(default=config.TOP_K, ge=1, le=MAX_K)


@app.get("/health")
def health():
    return {"chunks": get_collection().count()}


@app.post("/ask")
def ask(body: Ask):
    return answer(get_collection(), get_embedder(), body.question, body.k)
