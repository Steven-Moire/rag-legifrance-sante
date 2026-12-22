from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.api.v1.embed.embed_service import (
    MlInferenceUnavailableError,
    get_embeddings,
)
from src.core.config import settings

router = APIRouter()


class EmbedRequest(BaseModel):
    """Corps de la requête POST /v1/embed."""

    texts: list[str]


class EmbedResponse(BaseModel):
    """Réponse de POST /v1/embed."""

    vectors: list[list[float]]


@router.post("/embed")
async def embed(body: EmbedRequest) -> EmbedResponse:
    """Délègue l'encodage à ml-inference-service — seule dépendance sortante autorisée."""
    if not settings.ml_inference_service_url:
        raise HTTPException(status_code=503, detail="ML_INFERENCE_SERVICE_URL non configurée.")
    try:
        vectors = await get_embeddings(body.texts, settings.ml_inference_service_url)
    except MlInferenceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return EmbedResponse(vectors=vectors)
