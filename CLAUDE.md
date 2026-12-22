# CLAUDE.md — rag-legifrance-sante

Démarré depuis atlas le 2026-12-22 (`/start-project`). Projet personnel de recherche
d'information sur le Code de la santé publique. Dépôt **public** : rien de confidentiel,
aucun nom de client, nom d'auteur public « Steven Moire ».

---

## Contrat comportemental

**1 — Périmètre d'abord, action ensuite.**
Avant de commencer, énoncer les fichiers et services impactés. Si le périmètre touche plus d'un service ou est ambigu → formuler ce qui va être touché et attendre confirmation.

**2 — Les frontières de service sont des lignes rouges.**
Zéro import Python direct entre services. Toute communication inter-service passe par HTTP `/v1/`. Si l'implémentation semble demander une traversée de frontière autrement → STOP, proposer une alternative.

**3 — Zéro refactoring passant.**
Toucher uniquement ce qui est directement lié à la demande. Si un nettoyage est pertinent → le signaler explicitement, jamais l'appliquer en silence.

**4 — "Done" = critères objectifs.**
Done = lint ≥ 7/10 + tests verts + coverage ≥ seuils + aucune quality gate abaissée + `git status` propre.

**5 — Lire le code courant, jamais la mémoire.**
Avant toute affirmation sur un chemin, port, config ou fonction : lire le fichier. Le CLAUDE.md est un point de départ — le code en cours d'exécution est la seule source de vérité.

**6 — Tout ce qui est mis de côté doit être tracé et reproposé.**
Dès qu'une décision "je laisse ça de côté pour l'instant" est prise en cours de travail, la noter explicitement et la reproposer **à la fin de chaque réponse** tant qu'elle n'est pas traitée ou explicitement écartée par l'utilisateur.

**7 — Toute réponse à l'utilisateur est en français.**
Le code, les commentaires, le README et les messages de commit du dépôt restent en anglais (dépôt public).

## Validation humaine obligatoire

Avant toute action irréversible, **stopper et demander une confirmation explicite** :

- `git push`, `git pull`, `git merge`, `git reset`, `git rebase` — **une branche + une PR par
  session, jamais de push sur `main`, fusion seulement avec l'accord de l'auteur**
- Suppression de fichiers ou répertoires
- Modification de credentials, clés API, `.env`
- Déploiement, ou changement de la source GitHub Pages
- Tout ce qui ajouterait un coût ou une clé côté démo en ligne (elle est gratuite et sans clé exprès)

---

## Projet

**Nom :** rag-legifrance-sante
**Domaine :** RAG (recherche d'articles + génération citée) sur le Code de la santé publique
**Stack principale :** Python 3.12 · FastAPI · Qdrant · sentence-transformers (e5) · Docker · démo
statique transformers.js sur GitHub Pages
**Contraintes spécifiques :** données publiques (Légifrance / DILA, Licence Ouverte 2.0), aucune
donnée sensible ; CPU seulement (pas de GPU) ; démo en ligne gratuite et sans clé ; ne rien
gonfler (pas de « production », « agents », « fine-tuning ») ; tout chiffre publié doit avoir tourné
**Corpus / dataset :** HF `louisbrulenaudet/code-sante-publique`, révision épinglée `579a5ce…`,
parquet vérifié par SHA-256 (`rag/config.py`). 668 articles (530 L, 136 R, 2 D : partie
réglementaire presque absente de l'instantané). Évaluation : 28 questions générées avec Claude,
**à relire par l'auteur** (`eval/questions.jsonl`)

### Option — Zéro cloud externe : **non active**

Données publiques. Si le besoin change : pattern `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` posé
avant tout import de `sentence_transformers` (`services/retrieval/src/api/v1/router.py`), et
`ZERO_CLOUD=true` dans `services/llm-gateway`.

### LLM et exécution

- **Fournisseur : pas encore choisi** (« troisième temps »). `services/llm-gateway` est en place
  sans fournisseur activé. Choix possibles : API Claude, Ollama local, les deux.
- **Hébergement d'une génération en ligne (proxy avec clé, coût, quota) : décision de l'auteur,
  ne pas l'implémenter sans demande explicite.**
- Exécution planifiée : **plus tard**. Le chart sait déjà faire un CronJob
  (`workload: cronjob`, `cronjob.suspend` comme interrupteur).

### Où lire

`docs/INDEX.md` d'abord, puis seulement la section utile. `PROCHAINES-SESSIONS.md` ne contient que
ce qui reste à faire. Une conversation par sujet ; au hook de budget de contexte, proposer un
découpage seulement si la suite se sépare.

---

## Architecture

```
services/
├── retrieval/    # ml-inference-service d'atlas — embeddings, /v1/passages (Qdrant ou fichier)
├── ask/          # microservice d'atlas — futur /v1/ask (recherche → génération)
├── llm-gateway/  # llm-gateway d'atlas — /v1/chat, aucun fournisseur activé
└── review/       # review-app d'atlas — relecture humaine (28 questions, puis réponses)
docs/             # démo navigateur (GitHub Pages) — indépendante des services
rag/              # ANCIEN paquet (Chroma), remplacé service par service puis supprimé (session 4)
charts/generic-service/   # chart Helm partagé, un values-k8s.yaml par service
monitoring/ + docker-compose.monitoring.yml   # Prometheus + Grafana locaux
```

**Règle d'isolation :** chaque service a son propre `.venv` et ses dépendances hashées.
Communication uniquement via HTTP `/v1/`. Chaque service garde son `CLAUDE.md` (lire celui du
service touché).

`rag/` et ses tests (`tests/`) sont l'ancienne implémentation : testés en CI (pytest) mais hors
matrice `quality`, parce qu'ils sont remplacés. Ne pas y ajouter de fonctionnalité.

---

## Kubernetes / Helm

Manifeste brut par service (`services/<svc>/k8s/`) et chart partagé `charts/generic-service/`
consommé via `services/<svc>/values-k8s.yaml`. CI : `helm lint`, `helm template`,
`kubeconform -strict`. **Aucun cluster, aucun déploiement réel** — le dire partout où c'est cité.
NetworkPolicy, alerting et persistance de review-app : décisions en attente, comme dans atlas.

## Monitoring (local)

Chaque service expose `GET /v1/metrics` (Prometheus) et des logs JSON. 
`docker-compose.monitoring.yml` lance Prometheus + Grafana en local pour valider
l'instrumentation. **Ce n'est pas un monitoring de production** (`monitoring/README.md`).

---

## Skills actifs

| Quand | Skill |
|---|---|
| Réglage de la recherche | `/iterative-retrieval` |
| Mesure, régression | `/benchmark`, `/eval-harness` |
| Coût LLM | `/cost-aware-llm-pipeline` |
| Prompt | `/prompt-optimizer` |
| Regex ou LLM | `/regex-vs-llm-structured-text` |
| Agent / outils | `/agentic-engineering`, `/agent-harness-construction`, `/agentic-security` |
| Python / tests / FastAPI | `/python-patterns`, `/python-testing`, `/fastapi-patterns` |
| Docker / CI / déploiement | `/docker-patterns`, `/deployment-patterns` |
| Revue sécurité | `/security-review` |
| Décision ouverte, plusieurs voies crédibles | `/conseil` |
| Rituels | `/friday` (inventaire), `/monday` (planification), `/passation` |

Éléments archivés (maintenance d'ECC, autres langages, domaines absents) : `.claude/*-atlas/`,
hors git. Voir `LISEZMOI.md` dans chaque dossier.

---

## Qualité — seuils à ne jamais abaisser

- Coverage : `--cov-fail-under=70` minimum par service
- `ruff check` + `ruff format --check` + `mypy --strict` (config de chaque service) + `bandit`,
  tous bloquants (job CI `quality`, matrice sur `services/*`)
- Hook `py-lint-guard` : ruff sur chaque `.py` modifié sous `services/`, retour immédiat, non
  bloquant (la CI reste le juge)
- Limites de lignes par type de fichier : `scripts/check_file_length.py services`
- Dépendances installées avec `--require-hashes --only-binary :all:`
- `verify=False` dans les appels HTTP : **interdit** ; `# noqa` / `# type: ignore` en masse :
  **interdit** ; toute suppression porte sa raison sur la ligne
- Secrets : gitleaks sur tout l'historique ; avant chaque push, vérifier aussi l'absence de noms
  de clients (hook `client-residue-guard`, liste dans `~/.claude/`, jamais dans le dépôt)

## Modes opératoires

Par défaut : mode normal. **Audit** (« audite », « revue ») : lecture seule, constats classés
par sévérité, rituel complet `/friday`. **Refactor** : modifications dans le périmètre annoncé,
chaque changement expliqué, l'humain valide.
