"""review-app — point d'entrée unique (API /v1/* + vues serveur, fusion FE+BE).

Anciennement 2 services séparés (source-api FastAPI + source-ui Flask,
reliés par un proxy HTTP + WSGIMiddleware pour le préfixe SCRIPT_NAME). Fusionnés
en un seul service FastAPI : Jinja2Templates remplace Flask pour le rendu HTML,
Starlette SessionMiddleware remplace flask.session — un seul process, une
seule session, zéro appel réseau interne entre "API" et "UI".
"""

import os

from fastapi import FastAPI

from review_app.api.v1.recommendations import service as _rec_service
from review_app.app_setup import (
    register_cors,
    register_dark_swagger_docs,
    register_health,
    register_metrics,
    register_session,
)
from review_app.logging_config import configure_logging
from review_app.routers_setup import register_routers

configure_logging("review-app")

root_path = os.getenv("APPLICATION_URL_PREFIX", "")

app = FastAPI(
    title=os.getenv("APP_TITLE", "Review App"),
    version="0.1.0",
    description="Review-queue + audit trail generique — a brancher sur n'importe quel pipeline",
    root_path=root_path,
    docs_url=None,
)

register_session(app)
register_cors(app)
register_health(app, "review-app")
register_metrics(app)
register_dark_swagger_docs(app, root_path)

# edge=1 (cf. import_cascade R12) : seul main.py importe le module service,
# il l'expose via app.state pour que les routers y accèdent sans import direct.
app.state.rec = _rec_service

register_routers(app)
