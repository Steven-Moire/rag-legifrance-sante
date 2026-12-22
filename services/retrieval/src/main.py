"""ml-inference-service — FastAPI d'inférence ML locale (embeddings/similarité/clustering)."""

import os

from fastapi import FastAPI

from src.api.v1.router import api_router
from src.app_setup import (
    register_cors,
    register_dark_swagger_docs,
    register_health,
    register_metrics,
)
from src.logging_config import configure_logging

configure_logging("ml-inference-service")

root_path = os.getenv("APPLICATION_URL_PREFIX", "")

app = FastAPI(
    title=os.getenv("APP_NAME", "ml-inference-service"),
    version="0.1.0",
    root_path=root_path,
    docs_url=None,
)

register_cors(app)
register_health(app, "ml-inference-service")
register_metrics(app)
register_dark_swagger_docs(app, root_path)

app.include_router(api_router, prefix="/v1")
