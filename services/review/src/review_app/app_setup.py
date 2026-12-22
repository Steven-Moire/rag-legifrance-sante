"""Câblage FastAPI générique : session, CORS, health, métriques Prometheus, Swagger sombre."""

from __future__ import annotations

import os
import secrets

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.middleware.sessions import SessionMiddleware

_DARK_CSS = """<style>
body{background:#0f1117;color:#e2e8f0}
.swagger-ui{filter:invert(0.92) hue-rotate(180deg)}
.swagger-ui .topbar{display:none}
</style>"""


def register_cors(app: FastAPI) -> None:
    """Active CORS — allow_credentials seulement si origins explicites (jamais avec '*')."""
    cors_origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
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
    def health() -> dict:
        """Health check du service."""
        return {"status": "healthy", "service": service_name}


def register_session(app: FastAPI) -> None:
    """Session signée (cookie) — remplace flask.session depuis la fusion FE+BE.

    Sans SESSION_SECRET_KEY, clé aléatoire par process : les sessions ne
    survivent pas à un redémarrage (et ne sont pas partagées entre workers).
    """
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.getenv("SESSION_SECRET_KEY", secrets.token_hex(32)),
        same_site="lax",
        max_age=int(os.getenv("SESSION_MAX_AGE_SEC", str(15 * 60))),
    )


def register_metrics(app: FastAPI) -> None:
    """Ajoute GET /v1/metrics (format Prometheus) — latence, compteurs, codes par route."""
    Instrumentator().instrument(app).expose(app, endpoint="/v1/metrics", include_in_schema=False)


def register_dark_swagger_docs(app: FastAPI, root_path: str) -> None:
    """Ajoute /docs avec thème sombre (app doit avoir docs_url=None)."""

    @app.get("/docs", include_in_schema=False)
    async def swagger_ui_dark() -> HTMLResponse:
        """Swagger UI thème sombre."""
        openapi_url = app.openapi_url or "/openapi.json"
        base = get_swagger_ui_html(
            openapi_url=root_path.rstrip("/") + openapi_url,
            title=app.title,
            swagger_ui_parameters={"syntaxHighlight.theme": "monokai"},
        )
        html = bytes(base.body).decode("utf-8").replace("</head>", _DARK_CSS + "\n</head>", 1)
        return HTMLResponse(html)
