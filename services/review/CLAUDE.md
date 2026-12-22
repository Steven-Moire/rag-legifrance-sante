# CLAUDE.md — review-app

## Service

**Name:** review-app
**Port:** 8000 (configurable via `.env` → `PORT`, voir `main.py`/`uvicorn`)
**Role:** Review-queue + audit trail génériques — FastAPI seul (API `/v1/*` + vues serveur
Jinja2), à brancher sur n'importe quel pipeline produisant des candidats à validation humaine.
Fusion de deux services historiques (`source-api` FastAPI + `source-ui` Flask, reliés par un
proxy HTTP) en un seul process — Starlette `SessionMiddleware` remplace `flask.session`,
`Jinja2Templates` remplace le rendu Flask. Porté et sanitisé depuis un projet client source (voir
`README.md`).
**Venv:** `review-app/.venv`

## Dependencies

Zéro import Python direct depuis/vers un autre service — ce service ne communique avec rien
d'autre par défaut. Si branché dans une architecture microservices, exposer en
`http://localhost:PORT/v1/`.

## Architecture — 4 verticales + auth, un seul point d'entrée FastAPI

```
main.py                     # 48L — FastAPI(), CORS/health/swagger (app_setup), SessionMiddleware,
                              # app.state.rec (DI edge=1, R12), register_routers()
routers_setup.py              # register_routers(app) — câble auth (public) + views/API v1
                              # (protégés par require_login), extrait de main.py pour la limite 50L
app_setup.py                   # register_cors / register_health / register_dark_swagger_docs

auth/
├── auth_service.py           # challenge-window anti-bot + rate-limit IP/global, hash temps constant
├── users_bootstrap_utils.py  # contenu initial de users.json (mots de passe générés), pur
└── auth_router.py             # /login /logout /heartbeat + require_login()/require_admin() (Depends)

views/router.py                # /review — rendu serveur Jinja2 (plus de proxy HTTP interne)

api/v1/
├── recommendations/           # review-queue : io_service (persistance JSON) + service (KPIs,
│                                filtres, décisions) + router (6 endpoints /v1/recommendations/*)
├── audit/                      # audit trail : io.py (persistance) + service.py + stats_service.py
│                                + pdf.py (export) + router.py — export CSV/PDF/JSON, soft-delete
├── clustering/                  # vue clustering + export PDF/image/CSV (service + pdf + router)
│                                 #   proxy -> ml-inference-service /v1/clusters/{result,umap}
│                                 #   (EMBEDDING_SERVICE_URL, arête déclarée dans service-graph.yaml)
└── associated_docs/              # graphe de références croisées + export PDF (pdf + router)
                                  #   OPTIONNEL : DATA_SERVICE_URL vide = désactivé, aucun
                                  #   fournisseur dans atlas (dépendance du projet source)
```

**Les 4 verticales sont complètes** — `README.md` (daté du portage initial, 2026-08-22) dit encore
"pas encore porté" pour `audit/`/`clustering/`/`associated_docs/` ; ce n'est plus vrai, les 3 ont
depuis leur `router.py`/`service.py`/`pdf.py` et sont câblées dans `routers_setup.py`. Se fier à ce
fichier et au code, pas au README pour l'état d'avancement.

## require_login — un seul point de garde pour API et vues

```python
# routers_setup.register_routers()
protected = [Depends(require_login)]
app.include_router(views_router, tags=["views"], dependencies=protected)
app.include_router(recommendation_api_router, prefix="/v1", ..., dependencies=protected)
```

Remplace les `@bp.before_request` par blueprint de la source Flask — une seule dépendance
FastAPI, injectée au niveau `include_router()`, couvre API et vues serveur identiquement.
`require_admin` (même fichier) ajoute la vérification de rôle par-dessus pour les routes admin.

## Auth — bootstrap sans mot de passe en dur (fix vs la source)

La source avait un mot de passe admin par défaut en dur, jamais corrigé (defect connu, pas réglé
côté client). Ici : `INITIAL_ADMIN_PASSWORD`/`INITIAL_USER_PASSWORD` lus depuis l'environnement,
sinon mot de passe aléatoire généré et loggé **une seule fois** au premier boot
(`auth_service._bootstrap_users`). Le mécanisme de sécurité lui-même (double-frappe anti-bot via
timestamp de session, rate-limit par IP + global, `secrets.compare_digest` pour le hash) est
générique et conservé tel quel de la source — rien à y retoucher.

## CSRF — vérifié à la main, pas de middleware générique

`auth_router._csrf_token`/`verify_csrf` : token stocké en session, vérifié explicitement dans
`login_submit` via `secrets.compare_digest`. Pas de middleware CSRF global FastAPI — si une
nouvelle route `POST`/`PUT`/`DELETE` est ajoutée côté vues serveur (formulaire HTML, pas API JSON
pure), lui appliquer le même pattern explicite plutôt que de supposer une protection globale qui
n'existe pas.

## XSS corrigé — `audit_trail.html` (regression testée statiquement)

La source avait une stored XSS confirmée : `e.commentaire`/`e.validateur` (et champs similaires)
injectés dans `innerHTML` sans échappement. Reproduite à l'identique dans ce template avant
correction, puis fixée. `tests/test_views_router.py::TestXssEscapingRegression` ne peut pas
exécuter de JS (pas de runtime JS dans la suite pytest) — il vérifie **statiquement** que
l'échappement (`escHtml()`) est bien présent dans le HTML servi, suffisant pour détecter un retrait
accidentel.

## CORS — `allow_credentials` conditionnel (pas de `*` + credentials)

`app_setup.register_cors` : `allow_credentials = cors_origins != ["*"]` — jamais `*` combiné à
`allow_credentials=True` (RFC 6454, Starlette remplacerait silencieusement `*` par l'origin de la
requête sinon). Voir `.claude/rules/python/sonarqube.md` § CORS.

## mypy — dérogation documentée sur les 3 fichiers `pdf.py`

`fpdf2` déclare le paramètre `ln` de `cell()` comme `Literal["DEPRECATED"]`-only dans ses propres
stubs, alors que la lib accepte toujours un bool à l'exécution (warning de dépréciation, pas une
erreur) — lacune de stub, pas un vrai bug. `ignore_errors` ciblé sur `review_app.api.v1.*.pdf`
(`pyproject.toml`), les autres findings mypy du repo sont corrigés, pas masqués.

## Monitoring

`GET /v1/metrics` (format Prometheus, `app_setup.register_metrics`) + logging JSON
structuré (`src/review_app/logging_config.py`, niveau via `LOG_LEVEL`). Voir `CLAUDE.md`
racine § Monitoring (local) pour la stack Prometheus/Grafana de validation locale
(`make monitoring-up`).

## Run locally

```bash
cd review-app
pip install -e ".[dev]"
cp .env.example .env
uvicorn review_app.main:app --reload --port 8000 --app-dir src
```

## Quality

```bash
PYTHONPATH=src pytest tests/    # 184 tests, coverage ≥70% (--cov-fail-under=70)
ruff check src/                  # linting (B008 ignoré — pattern DI FastAPI, pas un bug)
mypy src/                        # pdf.py ×3 exclu, voir § mypy ci-dessus
bandit -c pyproject.toml -r src/
```
