from fastapi import FastAPI
from pydantic import BaseModel

from . import config
from .embedder import get_embedder
from .generate import answer
from .store import get_collection

app = FastAPI(title="RAG Légifrance")


class Ask(BaseModel):
    question: str
    k: int = config.TOP_K


@app.get("/health")
def health():
    return {"chunks": get_collection().count()}


@app.post("/ask")
def ask(body: Ask):
    return answer(get_collection(), get_embedder(), body.question, body.k)
