"""Câblage FastAPI générique : CORS, health, métriques Prometheus, Swagger sombre.

Même pattern que services/review/src/review_app/app_setup.py — extrait
de main.py pour rester sous la limite de 50 lignes (voir
.claude/rules/common/coding-style.md § Python — limites par type de fichier).
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator

from src.swagger_theme_config import DARK_CSS


def register_cors(app: FastAPI) -> None:
    """Active CORS — allow_credentials seulement si origins explicites (jamais avec '*')."""
    cors_origins = os.getenv("CORS_ORIGINS", "*").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )


def register_health(app: FastAPI, service_name: str) -> None:
    """Ajoute GET /v1/health."""

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        """Health check."""
        return {"status": "healthy", "service": service_name}


def register_metrics(app: FastAPI) -> None:
    """Ajoute GET /v1/metrics (format Prometheus) — latence, compteurs, codes par route."""
    Instrumentator().instrument(app).expose(app, endpoint="/v1/metrics", include_in_schema=False)


def register_dark_swagger_docs(app: FastAPI, root_path: str) -> None:
    """Ajoute /docs avec thème sombre (app doit avoir docs_url=None).

    root_path : ne PAS lire req.scope.get("root_path") dans la route /docs —
    uvicorn force scope["root_path"] = "" et Starlette.setdefault() ne
    l'écrase jamais. Utiliser directement le paramètre ci-dessus.
    """

    @app.get("/docs", include_in_schema=False)
    async def swagger_ui_dark() -> HTMLResponse:
        """Swagger UI avec thème sombre."""
        base = get_swagger_ui_html(
            openapi_url=root_path.rstrip("/") + (app.openapi_url or ""),
            title=app.title,
            swagger_ui_parameters={"syntaxHighlight.theme": "monokai"},
        )
        html = bytes(base.body).decode("utf-8").replace("</head>", DARK_CSS + "\n</head>", 1)
        return HTMLResponse(html)
