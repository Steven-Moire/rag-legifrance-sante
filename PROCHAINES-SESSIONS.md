# Prochaines sessions — une conversation par sujet

Chaque conversation repart de `docs/INDEX.md`. Ce qui est fait est archivé dans
`docs/archive/sessions-faites.md`. Ordre conseillé (2026-12-22) : PR #1 → 2 → 3 → 4 → 5.
Une branche + une PR par session, jamais de push sur `main`, fusion seulement avec l'accord de
l'auteur.

Rappels valables partout : par service, `ruff check src`, `ruff format --check .`,
`mypy src --config-file pyproject.toml`, `bandit -c pyproject.toml -r src`,
`PYTHONPATH=. pytest tests/ --cov=src --cov-fail-under=70` ; racine : `python -m pytest tests`,
`node --test tests/core.test.mjs`, `node .claude/hooks/<hook>.test.js`.

## À faire par l'auteur
- Relire les 28 questions `eval/questions.jsonl` (générées avec Claude). Les mesures sont à
  relancer ensuite.

## 1b. Finir la PR #1 (démo navigateur)
**État (2026-12-22)** : démo testée dans Edge ; points P1 du conseil pas encore faits.
**Prompt à coller** :
```
Lis docs/INDEX.md puis REVIEW.md. Sur demo-pages, un commit par sujet : BM25 (ignorer les scores
nuls, garder les numéros d'articles entiers, dans docs/core.js et scripts/build_demo.py) puis
relancer build_demo.py et eval_browser.mjs ; mots-clés instantanés puis hybride sur un bouton
« ~118 Mo » ; phrase de confidentialité exacte (un lien ?q= passe par GitHub, HF et jsDelivr
voient l'IP) ; balises og: + capture ; README lisible en 30 s ; lang limité à fr/en, « Modèle
prêt » traduit, r.ok ; CSP jsDelivr limitée à @huggingface/transformers@3.8.1/dist/. Retester
dans Edge. À la fusion : Settings > Pages > Source = GitHub Actions. Demande avant de fusionner.
```

## 2. Recherche sur services/retrieval + Qdrant
**État** : template en place, non branché sur le corpus.
**Prompt à coller** :
```
Lis docs/INDEX.md puis services/retrieval/CLAUDE.md. Ingestion du parquet épinglé (révision +
SHA-256, voir rag/config.py et rag/ingest.py) vers les textes d'articles lus par
services/retrieval ; passages dans Qdrant (binaire portable Windows sous _tools sur ce PC,
profil docker compose ailleurs). Relance l'évaluation des 28 questions par HTTP et publie les
nouveaux chiffres (le découpage change). Gates atlas sans rien abaisser. Demande avant de pousser.
```

## 3. /v1/ask, review, BM25
```
Lis docs/INDEX.md, services/ask/CLAUDE.md, services/review/CLAUDE.md. services/ask : /v1/ask =
recherche hybride (BM25 corrigé) via HTTP vers services/retrieval, + /v1/metrics.
services/review : file de relecture des 28 questions. Mesures avant/après, README fidèle.
```

## 4. Helm, monitoring, README, fusion
```
Un values-k8s.yaml par service validé en CI (aucun cluster : le dire). Prometheus/Grafana locaux
sur les 4 services. README en 30 s. Supprimer rag/ et tests/ legacy. Demander avant de fusionner.
```

## 5. LLM (plus tard)
Choisir le fournisseur de llm-gateway (API Claude / Ollama / les deux). Pas d'hébergement en
ligne avec clé sans décision explicite.

## Points mis de côté (à reproposer)
- Atlas : noms de clients encore dans l'historique git du dépôt privé (réécriture = décision de
  l'auteur, destructive).
- Atlas lui-même : `validate-*.js` non branchés et pointant vers `skills/` au lieu de `.claude/`,
  lien mort `/start-project` dans `ecc-guide` (corrigé ici par adaptation, pas dans atlas).
- SonarCloud (compte + jeton) : non mis en place.
