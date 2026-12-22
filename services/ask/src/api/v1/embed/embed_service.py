"""Client HTTP pour l'unique dépendance sortante déclarée de ce service.

Frontière de service : microservice-template n'a le droit d'appeler QUE
ml-inference-service, et uniquement via `/v1/`. Voir service-graph.yaml à la
racine du repo pour la déclaration, et integration-tests/ pour le test qui
vérifie que ce graphe correspond à la réalité du réseau.
"""

from __future__ import annotations

from typing import cast

import httpx

_ENCODE_PATH = "/v1/embeddings/encode"
_TIMEOUT_SECONDS = 10.0


class MlInferenceUnavailableError(Exception):
    """Levée quand ml-inference-service ne répond pas ou répond en erreur."""


async def get_embeddings(
    texts: list[str], base_url: str, prefix: str = "query"
) -> list[list[float]]:
    """Encode une liste de textes en appelant POST /v1/embeddings/encode.

    `base_url` vient de settings.ml_inference_service_url — jamais construit
    depuis une entrée utilisateur.
    """
    if not texts:
        return []

    url = f"{base_url.rstrip('/')}{_ENCODE_PATH}"
    payload = {"texts": texts, "prefix": prefix}

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise MlInferenceUnavailableError(
            f"ml-inference-service a répondu {exc.response.status_code}"
        ) from exc
    except httpx.HTTPError as exc:
        raise MlInferenceUnavailableError("ml-inference-service injoignable") from exc

    data = response.json()
    return cast(list[list[float]], data["vectors"])
