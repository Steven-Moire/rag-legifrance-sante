"""Review-app v1 — graphe de références croisées : proxy vers data-service + export PDF.

Fonctionnalité OPTIONNELLE : aucun template atlas ne fournit
GET /v1/associated-docs/graph (dépendance héritée du projet source). Sans
DATA_SERVICE_URL, elle est désactivée proprement — aucun appel réseau, réponse
{available: False}. À brancher sur un service externe qui respecte ce contrat ;
l'arête correspondante est alors à déclarer dans service-graph.yaml.
"""

import os
from datetime import UTC, datetime

import requests
from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from review_app.api.v1.associated_docs.pdf import build_associated_docs_pdf

associated_docs_api_router = APIRouter()

DATA_SERVICE_URL = os.getenv("DATA_SERVICE_URL", "")
_http = requests.Session()
_http.verify = os.environ.get("REQUESTS_CA_BUNDLE", True)
_ERR_DATA_SERVICE_DOWN = "Service data indisponible"
_ERR_NOT_CONFIGURED = "Fonction désactivée : DATA_SERVICE_URL non configuré"

_TS_FORMAT = "%Y%m%d_%H%M%S"
_MEDIA_PDF = "application/pdf"
_DISPOSITION = "Content-Disposition"


class RefLabel(BaseModel):
    """Référence croisée vers un document du corpus (id + titre lisible)."""

    id: str
    titre: str = ""


class AssociatedDocNode(BaseModel):
    """Un document du corpus avec son statut et ses listes entrantes/sortantes."""

    id: str
    titre: str = ""
    type_doc: str = ""
    status: str = "isolated"
    in_docs: list[RefLabel] = []
    out_docs_corpus: list[RefLabel] = []
    out_refs_external: list[RefLabel] = []


class AssociatedDocsExportBody(BaseModel):
    """Payload pour générer le rapport PDF entrants/sortants par document."""

    built_at: str = ""
    stats: dict = {}
    nodes: list[AssociatedDocNode] = []


def _fetch_graph() -> tuple[dict | None, str | None]:
    """Récupère le graphe depuis data-service. Retourne (graphe, message d'erreur)."""
    if not DATA_SERVICE_URL:
        return None, _ERR_NOT_CONFIGURED
    try:
        resp = _http.get(f"{DATA_SERVICE_URL}/v1/associated-docs/graph", timeout=10)
        if resp.status_code == 404:
            return None, "Graphe non calculé"
        resp.raise_for_status()
        return resp.json(), None
    except requests.RequestException:
        return None, _ERR_DATA_SERVICE_DOWN


@associated_docs_api_router.get("/associated-docs/graph")
def associated_docs_graph() -> dict:
    """Proxy vers data-service GET /v1/associated-docs/graph."""
    graph, error = _fetch_graph()
    if graph is None:
        return {"available": False, "error": error}
    return {"available": True, **graph}


@associated_docs_api_router.get("/associated-docs/export/pdf")
def export_associated_docs_pdf() -> Response:
    """Récupère le graphe (data-service) et génère le PDF."""
    graph, error = _fetch_graph()
    if graph is None:
        return Response(content=error, status_code=503)
    pdf_bytes = build_associated_docs_pdf(
        {
            "built_at": graph.get("built_at", ""),
            "stats": graph.get("stats", {}),
            "nodes": graph.get("nodes", []),
        }
    )
    ts = datetime.now(UTC).strftime(_TS_FORMAT)
    return Response(
        content=pdf_bytes,
        media_type=_MEDIA_PDF,
        headers={_DISPOSITION: f"attachment; filename=documents_associes_{ts}.pdf"},
    )
