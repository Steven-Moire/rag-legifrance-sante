# Sessions faites

## Session 1 — Socle atlas (2026-12-22)
Fait : décision de reconstruire le RAG sur atlas (`/start-project`). Réponses : type RAG, données
publiques non sensibles, CPU seulement, Qdrant, templates ml-inference-service → `services/retrieval`,
microservice → `services/ask`, llm-gateway, review-app → `services/review` (review-app et une partie
de ml-inference-service portés d'un projet client : accepté par l'auteur, aucun nom de client au
scan), LLM décidé au 3e temps, exécution planifiée plus tard, nom public « Steven Moire ».
`.claude/` trié selon l'étape 4b (archivés dans `.claude/*-atlas/`, hors git). Validateurs
`scripts/ci/validate-*.js` repointés sur `.claude/` (atlas ne les lançait pas) ; scripts non
branchés retirés. Hook `py-lint-guard` adapté à `services/`. Contrôles locaux : 4 services
ruff/format/mypy/bandit OK, tests 88/18/43/187, couverture 90/90/98/95 %.
Pourquoi : le boilerplate atlas existe pour qu'un projet démarre outillé ; la première version
du dépôt avait été écrite sans lui.
CI GitHub : 11/11 jobs verts sur `44900ae` (premier passage : `ask` échouait faute du lock d'exécution, corrigé comme dans atlas). Le validateur de sécurité des workflows d'atlas a imposé `persist-credentials: false`. PR #2 ouverte, base `demo-pages`.
