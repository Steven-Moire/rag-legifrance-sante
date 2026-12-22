# review-app

Review-queue + audit trail génériques, fusion FE+BE en un seul service FastAPI.

Porté et sanitisé depuis deux services d'un projet client source (`source-api`
FastAPI + `source-ui` Flask, noms génériques). Deux services Flask+FastAPI
reliés par un proxy HTTP → un seul service FastAPI (Jinja2Templates pour les
vues, Starlette SessionMiddleware pour la session).

## Statut (mis à jour 2026-10-02 — voir `CLAUDE.md` pour le détail architecture)

Les 4 verticales API sont complètes et testées (`PYTHONPATH=src pytest`, 184 tests, coverage
≥70%) : `recommendations/` (review-queue), `audit/` (audit trail + export CSV/PDF/JSON,
soft-delete générique, statistiques), `clustering/` (vue + export PDF/image/CSV),
`associated_docs/` (graphe de références croisées + export PDF). `auth/` corrige le defect de
mot de passe en dur de la source (`INITIAL_ADMIN_PASSWORD`/`INITIAL_USER_PASSWORD` en env, sinon
mot de passe aléatoire généré et loggé une fois au premier boot) tout en gardant le mécanisme
challenge-window + rate-limiting, déjà générique et solide.

**Vocabulaire généricisé** : `pair_id`→`item_id`, statuts FR→EN
(`pending`/`accepted`/`rejected`), tout identifiant de client/projet source retiré,
`data-service/data/analysis/` → chemins configurables via env
(`CANDIDATES_PATH` etc.), format candidats généralisé (`label_a`/`label_b`/
`score` au lieu de `doc_a`/`doc_b`/`score_similarite`).

**Fonctionnalités backportées vers `templates/dashboard/`** (identifiées comme absentes de
l'existant lors du portage initial, désormais faites) : proxy même-origine générique
(`proxy_service.py`), markdown→docx (`md_to_docx.py`), stats data-lake
(`data_stats_service.py`), pattern backlog agile + docs de passation
(`backlog_service.py`/`passation_router.py`).

## Lancer en local

```bash
cd review-app
pip install -e ".[dev]"
cp .env.example .env
uvicorn review_app.main:app --reload --port 8000 --app-dir src
```
