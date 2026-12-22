# CLAUDE.md — ml-inference-service

## Service

**Name:** ml-inference-service
**Port:** 8000 (configurable via `.env` → `PORT`)
**Role:** Vectorisation locale de documents (sentence-transformers), similarité cosine par paires,
clustering non supervisé (HDBSCAN/UMAP), et **retrieval par passage** pour un RAG (`/v1/passages/*`)
— service FastAPI d'inférence ML, sans dépendance cloud.
**Venv:** `ml-inference-service/.venv`

## Dependencies

**Qdrant (optionnel)** : si `QDRANT_URL` est défini, les passages sont stockés dans Qdrant (API
REST via `httpx`, profil compose `qdrant`, exemple k8s `k8s/qdrant.yaml.example`). C'est une
base de données du service, au même titre que Postgres pour `microservice` — pas une arête de
`service-graph.yaml`. Sans `QDRANT_URL` : stockage fichier local (`PASSAGES_PATH`).

Ce service ne communique avec aucun autre service par défaut — il lit ses fichiers texte source
depuis `DATA_TEXTS_PATH` (local par défaut) et ne fait aucun appel HTTP sortant vers un autre
service du repo. Si vous le branchez dans une architecture microservices, exposez-le en
`http://localhost:PORT/v1/` — zéro import Python direct depuis/vers un autre service.

**Zéro appel réseau externe pendant l'inférence** : `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`
sont positionnés avant tout import de `sentence_transformers` (voir `src/api/v1/router.py`) — le
modèle doit être présent dans le cache HuggingFace local (`huggingface-cli download <model>` en
amont, ou premier run avec accès réseau puis coupure).

## Stack

- FastAPI + Pydantic v2
- numpy (calcul cosine/PCA), sentence-transformers (extra `[inference]`, lazy-importé),
  umap-learn + scikit-learn (extra `[clustering]`, lazy-importé)
- pytest, coverage ≥ 70%

## Architecture — 3 domaines, pattern DI edge=1

```
src/api/v1/
├── router.py              # SEUL importeur cross-domaine — compose les 3 sous-routeurs,
│                           # injecte une XxxRoutesConfig (dataclass) à chacun
├── embeddings/             # build (background task) + encode (synchrone) + PCA viz 2D/3D
│   ├── build_config.py / build_service.py / embeddings_router.py
│   ├── text_cleanup_utils.py   # placeholder générique — VOTRE nettoyage de texte va ici
│   └── encode_service.py
├── similarity/              # similarité cosine par blocs, seuils configurables
│   ├── similarity_config.py / similarity_service.py
│   ├── similarity_summary_utils.py / similarity_router.py
└── clustering/               # UMAP → HDBSCAN → labels c-TF-IDF
    ├── cluster_config.py / cluster_service.py / cluster_utils.py / clustering_router.py
    │   + cluster_keywords_utils.py (mots-clés c-TF-IDF, cohérence — importé par cluster_utils seul)
└── passages/                 # retrieval RAG : un vecteur PAR PASSAGE (pas de moyenne par document)
    ├── passages_config.py / passages_service.py / passages_router.py
    ├── chunking_utils.py / passages_model.py (Passage, SearchHit, contrat VectorStore)
    └── local_store_service.py (fichiers, défaut) / qdrant_store_service.py (si QDRANT_URL)
```

**Embeddings par document vs par passage** : `embeddings/` fait la moyenne des morceaux d'un
document (un vecteur par document — similarité, clustering) ; `passages/` garde un vecteur par
morceau (retrouver l'extrait précis qui répond à une question). Flux RAG :
`POST /v1/embeddings/build` (textes nettoyés) → `POST /v1/passages/index` →
`POST /v1/passages/search {"query": "...", "top_k": 5}`.

**Règle edge=1** (`.claude/rules/python/import_cascade.md` R12) : chaque module bas niveau
(`build_service.py`, `similarity_service.py`, `cluster_service.py`, `encode_service.py`) n'est
importé QUE par `router.py`, qui injecte les fonctions/état nécessaires via une dataclass
`XxxRoutesConfig`. Les routers eux-mêmes déclarent leurs handlers en fonctions **top-level** liées
via `functools.partial` — jamais de closures imbriquées dans `register_*_routes()` (ça fait
remonter la complexité cognitive de chaque handler dans le score de la fonction englobante).

## ⚠️ Piège corrigé — `from __future__ import annotations` casse les handlers `partial()`

Bug réel trouvé et corrigé le 2026-10-02 (13 tests en échec sur 66, tous les endpoints `POST`
prenant un `BackgroundTasks` ou un corps Pydantic renvoyaient 422 au lieu du comportement attendu :
`/embeddings/build`, `/embeddings/encode`, `/embeddings/delete`, `/similarity/compute`,
`/clustering/build`).

**Cause** : `embeddings_router.py`/`similarity_router.py`/`clustering_router.py` avaient
`from __future__ import annotations` (PEP 563, convention du reste du repo) — ça transforme les
annotations en chaînes, que FastAPI résout via `typing.get_type_hints()`. Cet appel échoue
silencieusement sur un objet `functools.partial` (pas de `__globals__` exploitable comme sur une
fonction normale) ; FastAPI retombe alors sur un paramètre scalaire de requête pour tout type non
trivial, d'où le 422 "field required" sur `background_tasks`/le corps.

**Fix** : retirer `from __future__ import annotations` de ces 3 fichiers spécifiquement — sans cet
import, les annotations restent des objets vivants au moment de la définition, résolus
correctement même à travers un `partial`. Vérifié par reproduction minimale isolée (repro à 3
lignes hors de ce repo) avant d'appliquer le fix ici.

**Règle** : tout fichier qui enregistre des routes FastAPI via `functools.partial(handler, cfg)`
(plutôt que des closures) ne doit PAS avoir `from __future__ import annotations` — les deux sont
incompatibles dès qu'un handler a un paramètre `BackgroundTasks`/Pydantic/tout type non-scalaire.

## Le point d'extension attendu : `text_cleanup_utils.py`

`src/api/v1/embeddings/text_cleanup_utils.py` est volontairement un placeholder trivial
(normalisation d'espaces + `_SKIP_LINES` vide). **C'est le seul fichier que ce template s'attend
à vous voir réécrire** : branchez-y votre logique de nettoyage de texte propre à votre corpus
(suppression de boilerplate récurrent, en-têtes/pieds de page, etc.). Ne touchez pas à
`build_service.py` pour ça — il appelle `_clean_text()` sans connaître son implémentation.

## Data

```
data/
├── raw/      # textes source (.txt) — input, jamais modifié par le service
└── sandbox/  # embeddings.npy, mapping.json, similarity_*.{csv,json}, clusters.json — générés
```

## Monitoring

`GET /v1/metrics` (format Prometheus, `app_setup.register_metrics`) + logging JSON
structuré (`src/logging_config.py`, niveau via `LOG_LEVEL`). Voir `CLAUDE.md` racine
§ Monitoring (local) pour la stack Prometheus/Grafana de validation locale
(`make monitoring-up`).

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,inference,clustering]"
cp .env.example .env  # fill in values
uvicorn src.main:app --reload --port 8000
```

## Quality

```bash
pytest              # tests + coverage (mock sentence_transformers/umap/sklearn — pas besoin
                     # des extras [inference]/[clustering] pour lancer la suite)
ruff check src/      # linting
mypy src/            # type checking
bandit -r src/       # sécurité statique
pip-audit            # CVE des dépendances installées
```
