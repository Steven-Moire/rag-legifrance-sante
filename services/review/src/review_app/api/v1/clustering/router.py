"""Review-app v1 — clustering : proxy vers ml-inference-service + exports CSV/PDF/image.

Fournisseur : services/retrieval (GET /v1/clusters/result et
/v1/clusters/umap), via EMBEDDING_SERVICE_URL. Arête déclarée dans
service-graph.yaml (review-app -> ml-inference-service), testée par
integration-tests/review-app-ml-inference/.

Fusion : les routes qui étaient un proxy Flask (source-ui/views_clustering.py)
vers un source-api séparé sont maintenant directement ici — un seul saut réseau
vers EMBEDDING_SERVICE_URL au lieu de deux (browser -> source-ui -> source-api).
"""

import os
from datetime import UTC, datetime

import requests
from fastapi import APIRouter, Form
from fastapi.responses import Response
from pydantic import BaseModel

from review_app.api.v1.clustering.pdf import build_clustering_pdf
from review_app.api.v1.clustering.service import (
    build_clusters_csv,
    decode_base64_image,
    fetch_cluster_result,
)

clustering_api_router = APIRouter()

EMBEDDING_SERVICE_URL = os.getenv("EMBEDDING_SERVICE_URL", "http://localhost:8002")
_http = requests.Session()
_http.verify = os.environ.get("REQUESTS_CA_BUNDLE", True)
_ERR_EMBEDDING_DOWN = "Service embedding indisponible"

_TS_FORMAT = "%Y%m%d_%H%M%S"
_MEDIA_PDF = "application/pdf"
_DISPOSITION = "Content-Disposition"


class ClusterItem(BaseModel):
    """Un cluster déjà calculé par le service d'embedding, envoyé pour export."""

    id: int
    label: str
    doc_count: int
    coherence_score: float = 0.0
    keywords: list[str] = []
    docs: list[str] = []


class ClusteringExportBody(BaseModel):
    """Payload pour générer le rapport PDF (tableau clusters + image de projection)."""

    n_clusters: int = 0
    n_noise: int = 0
    doc_count: int = 0
    built_at: str = ""
    clusters: list[ClusterItem] = []
    noise_docs: list[str] = []
    image_base64: str = ""


def _proxy_embedding_get(path: str) -> dict:
    """Proxy GET vers embedding-service — {available: False} si le service est down."""
    try:
        resp = _http.get(f"{EMBEDDING_SERVICE_URL}{path}", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return {"available": False, "error": _ERR_EMBEDDING_DOWN}


@clustering_api_router.get("/clustering/data/result")
def clustering_data_result() -> dict:
    """Proxy vers embedding-service GET /v1/clusters/result."""
    return _proxy_embedding_get("/v1/clusters/result")


@clustering_api_router.get("/clustering/data/projection")
def clustering_data_projection() -> dict:
    """Proxy vers ml-inference-service GET /v1/clusters/umap (points 2D de projection)."""
    return _proxy_embedding_get("/v1/clusters/umap")


@clustering_api_router.get("/clustering/export/csv")
def export_clustering_csv() -> Response:
    """Télécharge le tableau des clusters en CSV (données re-fetchées depuis embedding-service)."""
    data = fetch_cluster_result(_http, EMBEDDING_SERVICE_URL)
    if data is None:
        return Response(content=_ERR_EMBEDDING_DOWN, status_code=503)
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=build_clusters_csv(data),
        media_type="text/csv",
        headers={_DISPOSITION: f"attachment; filename=clustering_{ts}.csv"},
    )


@clustering_api_router.post("/clustering/export/image")
def export_clustering_image(image_base64: str = Form(...)) -> Response:
    """Télécharge l'image de projection (rendue côté client) avec en-tête de téléchargement.

    Soumis via <form target="_blank"> plutôt que fetch+Blob : un Blob n'a pas de
    Content-Disposition, le navigateur l'affiche au lieu de le télécharger.
    """
    image_bytes = decode_base64_image(image_base64)
    if image_bytes is None:
        return Response(content="Image manquante ou invalide", status_code=400)
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=image_bytes,
        media_type="image/jpeg",
        headers={_DISPOSITION: f"attachment; filename=clustering_projection_{ts}.jpg"},
    )


@clustering_api_router.post("/clustering/export/pdf")
def export_clustering_pdf(body: ClusteringExportBody) -> Response:
    """Génère le PDF combiné (tableau clusters + image de projection fournie par le client)."""
    pdf_bytes = build_clustering_pdf(body.model_dump())
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=pdf_bytes,
        media_type=_MEDIA_PDF,
        headers={_DISPOSITION: f"attachment; filename=clustering_{ts}.pdf"},
    )
