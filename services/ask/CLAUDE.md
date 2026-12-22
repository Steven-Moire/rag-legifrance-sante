# CLAUDE.md — {service-name}

> Fill in this file when you create a new service from this template.

## Service

**Name:** {service-name}  
**Port:** XXXX  
**Role:** [what this service does in one sentence]  
**Venv:** `{service-name}/.venv`

## Dependencies

This service communicates with:
- [other-service] via `http://localhost:PORT/v1/`

It does NOT import Python code from other services directly.

## Stack

- FastAPI + Pydantic v2
- [add: Qdrant / Postgres / Redis / ...]
- pytest, coverage ≥ 70%

## Data

```
data/
├── raw/      # input data — read-only, never modified by the service
└── sandbox/  # working copies, intermediate outputs
```

## Monitoring

`GET /v1/metrics` (format Prometheus, câblé directement dans `src/main.py` — pas
d'`app_setup.py` dans ce template) + logging JSON structuré (`src/core/logging_config.py`,
niveau via `LOG_LEVEL`). Voir `CLAUDE.md` racine § Monitoring (local) pour la stack
Prometheus/Grafana de validation locale (`make monitoring-up`).

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r dev-requirements.txt
cp .env.example .env  # fill in values
uvicorn src.main:app --reload --port XXXX
```

## Quality

```bash
pytest            # tests + coverage
ruff check src/   # linting
mypy src/         # type checking
bandit -r src/    # static security scan
```
