# microservice

Template de référence FastAPI pour un nouveau microservice — à cloner et renommer. Contrairement
aux 4 autres templates (`ml-inference-service`, `llm-inference-service`, `document-ingestion-
service`, `review-app`), ce n'est pas un service déjà construit avec un rôle métier précis : c'est
le **scaffold minimal** qui montre la structure attendue (`api/v1/<domaine>/<domaine>_router.py` +
`_service.py`, `core/config.py`, `core/database.py`), plus un exemple vertical fonctionnel
(`embed/`) qui démontre le seul pattern non trivial — appeler un autre service via HTTP `/v1/` en
respectant la frontière de service déclarée dans `service-graph.yaml`.

**En créant un nouveau service depuis ce template :** remplir `CLAUDE.md` (nom, port, rôle,
dépendances), renommer `embed/` en votre propre domaine métier (ou le supprimer avec son appel
sortant si pas pertinent), adapter `core/config.py`.

## Structure

```
src/
├── main.py                   # 36L — crée l'app FastAPI, CORS, lifespan, include_router()
├── api/
│   ├── dependencies.py       # re-exports FastAPI (Depends, AsyncSession, get_db) pour les routes
│   └── v1/
│       ├── embed/             # verticale d'exemple — appel sortant vers ml-inference-service
│       │   ├── embed_router.py   # POST /v1/embed — endpoints uniquement
│       │   └── embed_service.py  # client HTTP get_embeddings() — seule dépendance sortante déclarée
│       └── ops/
│           └── ops_router.py     # /v1/health, /v1/health/db, /v1/status
├── core/
│   ├── config.py              # Settings (pydantic-settings) — app_name, port, cors, DB, URLs externes
│   └── database.py            # setup SQLAlchemy async
├── schemas/base.py             # scaffolding générique (schémas Pydantic partagés)
└── models/, utils/              # vides à dessein — remplir selon le domaine du nouveau service
```

Frontière de service : `embed_service.py` n'appelle QUE `ml-inference-service`, uniquement via
`/v1/` — jamais d'import Python cross-service. Voir `service-graph.yaml` à la racine du repo pour
la déclaration du graphe, et `integration-tests/` pour le test qui vérifie que ce graphe correspond
à la réalité du réseau.

## Lancer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r dev-requirements.txt   # deps runtime + outillage (lock hashé)
cp .env.example .env
uvicorn src.main:app --reload --port 8000
```

Avec `docker compose up`, renseigner aussi `POSTGRES_DB`/`POSTGRES_USER`/`POSTGRES_PASSWORD`
dans `.env` (le service `db` en dépend) ; `DATABASE_URL` pointe alors vers l'hôte `db`, pas
`localhost`. Sans `DATABASE_URL`, `/v1/health/db` répond 503.

## Qualité

```bash
pytest              # 18 tests, coverage ~90%
ruff check src/      # linting
mypy src/            # type checking
bandit -r src/       # sécurité statique
```
