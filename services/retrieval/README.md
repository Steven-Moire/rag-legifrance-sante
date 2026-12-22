# ml-inference-service

Vectorisation locale de documents (sentence-transformers), similarité cosine par paires,
clustering non supervisé (UMAP → HDBSCAN) — service FastAPI d'inférence ML, zéro dépendance
cloud. Voir `CLAUDE.md` pour l'architecture complète (3 domaines, pattern DI edge=1).

## Lancer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,inference,clustering]"
cp .env.example .env
uvicorn src.main:app --reload --port 8000
```

## Retrieval par passage (base d'un RAG)

```bash
curl -X POST localhost:8000/v1/embeddings/build      # produit les textes nettoyés
curl -X POST localhost:8000/v1/passages/index        # 1 vecteur par passage (tâche de fond)
curl localhost:8000/v1/passages/status
curl -X POST localhost:8000/v1/passages/search -H "Content-Type: application/json"      -d '{"query": "ma question", "top_k": 5}'
```

Stockage fichier local par défaut ; Qdrant si `QDRANT_URL` est défini
(`docker compose --profile qdrant up`, puis `QDRANT_URL=http://qdrant:6333`).

## Le point d'extension attendu

`src/api/v1/embeddings/text_cleanup_utils.py` — placeholder trivial à réécrire avec votre propre
logique de nettoyage de texte (boilerplate, en-têtes/pieds de page récurrents). Voir `CLAUDE.md`.

## ⚠️ Bug réel corrigé le 2026-10-02

13 tests en échec sur 66 — `from __future__ import annotations` combiné à des handlers enregistrés
via `functools.partial()` cassait l'injection FastAPI pour tout paramètre `BackgroundTasks`/corps
Pydantic (422 au lieu du comportement attendu) sur `/embeddings/build`, `/embeddings/encode`,
`/embeddings/delete`, `/similarity/compute`, `/clustering/build`. Trouvé en vérifiant réellement
les chiffres de tests avant de les documenter ici, pas par simple lecture. Détail complet de la
cause et du fix dans `CLAUDE.md` § Piège.

## Qualité

```bash
pytest              # 66 tests (tous verts après le fix du 2026-10-02) — mock
                     # sentence_transformers/umap/sklearn, pas besoin des extras
                     # [inference]/[clustering] pour lancer la suite
ruff check src/      # linting
mypy src/            # type checking
bandit -r src/       # sécurité statique
pip-audit            # CVE des dépendances installées
```

**Point non vérifié ici** : `mypy src/` remonte 14 erreurs "Missing type arguments for generic
type ndarray" dans cet environnement de dev (numpy 2.0.2 installé localement, alors que ce service
pin `numpy==2.5.2`) — pas confirmé si c'est un vrai problème sur la version pinnée réellement
utilisée en CI ou un artefact de version locale. À vérifier avec le numpy pinné avant de le traiter
comme un vrai finding.
