"""Health check, DB health check, et déclaration de capabilities du service.

Extrait de main.py pour rester sous la limite de 50 lignes (voir CLAUDE.md
§ Stack & conventions) — mêmes conventions que src/api/v1/embed/embed_router.py.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_db

router = APIRouter()


def _require_database_url() -> None:
    """503 explicite si DATABASE_URL est absente, au lieu de la 500 levée par get_db()."""
    if settings.database_url is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL non configurée.")


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


# Les dépendances du décorateur sont résolues avant celles de la signature :
# _require_database_url passe donc avant get_db().
@router.get("/health/db", dependencies=[Depends(_require_database_url)])
async def health_db(db: AsyncSession = Depends(get_db)) -> dict[str, str]:  # noqa: B008 — FastAPI DI idiom
    await db.execute(text("SELECT 1"))
    return {"status": "ok", "service": settings.app_name, "db": "connected"}


@router.get("/status")
async def status() -> dict[str, Any]:
    """Déclare les capabilities exposées par ce service."""
    return {
        "service": settings.app_name,
        "version": "0.1.0",
        "env": settings.app_env,
        # Lister ici les fonctionnalités exposées — aide les autres services
        # à découvrir ce que ce service sait faire
        "capabilities": [],
    }
