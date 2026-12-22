"""Enregistrement des routeurs API v1 — extrait de main.py pour rester sous
la limite de 50 lignes (voir CLAUDE.md § Stack & conventions).

Ne concerne pas l'invariant R12 documenté dans main.py (edge=1 sur le module
review_app.api.v1.recommendations.service, exposé via app.state) — les
routeurs eux-mêmes n'ont qu'un seul importeur, ici, qu'ils soient câblés
depuis main.py ou depuis ce module.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI

from review_app.api.v1.associated_docs.router import associated_docs_api_router
from review_app.api.v1.audit.router import audit_api_router
from review_app.api.v1.clustering.router import clustering_api_router
from review_app.api.v1.recommendations.router import recommendation_api_router
from review_app.auth.auth_router import auth_router, require_login
from review_app.views.router import views_router


def register_routers(app: FastAPI) -> None:
    """Câble auth (public) + views/API v1 (protégés par require_login)."""
    protected = [Depends(require_login)]
    app.include_router(auth_router, tags=["auth"])
    app.include_router(views_router, tags=["views"], dependencies=protected)
    app.include_router(
        recommendation_api_router,
        prefix="/v1",
        tags=["recommendations"],
        dependencies=protected,
    )
    app.include_router(
        audit_api_router,
        prefix="/v1",
        tags=["audit"],
        dependencies=protected,
    )
    app.include_router(
        clustering_api_router,
        prefix="/v1",
        tags=["clustering"],
        dependencies=protected,
    )
    app.include_router(
        associated_docs_api_router,
        prefix="/v1",
        tags=["associated-docs"],
        dependencies=protected,
    )
