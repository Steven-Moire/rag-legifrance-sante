from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from src.api.v1.embed import embed_router
from src.api.v1.ops import ops_router
from src.core.config import settings
from src.core.logging_config import configure_logging

configure_logging(settings.app_name)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Initialisation au démarrage (connexion DB, cache, etc.)
    yield
    # Nettoyage à l'arrêt


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    # root_path permet au service de fonctionner derrière un ingress Kubernetes
    root_path=settings.application_url_prefix,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ops_router.router, prefix="/v1", tags=["ops"])
app.include_router(embed_router.router, prefix="/v1", tags=["embed"])

# GET /v1/metrics (format Prometheus) — latence, compteurs, codes par route.
Instrumentator().instrument(app).expose(app, endpoint="/v1/metrics", include_in_schema=False)
