# CLAUDE.md — llm-gateway

## Service

**Name:** llm-gateway
**Port:** 8000 (configurable via `.env` → `PORT`)
**Role:** Passerelle LLM unique pour les autres services et les agents : un seul endpoint
`POST /v1/chat`, routé soit vers un **LLM local** (Ollama, les données ne quittent pas
l'infrastructure), soit vers l'**API Claude** (SDK officiel `anthropic`), selon la sensibilité
déclarée de la requête et la politique configurée. Format d'entrée/sortie aligné sur l'API
Messages de Claude (blocs `text` / `tool_use` / `tool_result`) quel que soit le fournisseur —
un agent écrit sa boucle une fois et change de fournisseur sans toucher son code.
**Venv:** `llm-gateway/.venv`

Différence avec `templates/llm-inference-service` : celui-ci charge lui-même un modèle
HuggingFace sur GPU (génération par lots, prompts JSON versionnés). La passerelle ne charge
aucun modèle : elle délègue à Ollama ou à l'API, et porte la politique de routage.

## Dependencies

- **Ollama** (optionnel, `OLLAMA_URL`) : infrastructure, au même titre que Qdrant ou Postgres —
  pas une arête de `service-graph.yaml`. Profil compose `ollama`.
- **API Claude** (optionnel, `ANTHROPIC_API_KEY`) : appel sortant vers `api.anthropic.com`.
- Aucun autre service atlas. Les consommateurs l'appellent en HTTP `/v1/chat` — jamais d'import
  Python direct.

## Politique de routage — `routing_service.choose_provider`

| Cas | Résultat |
|---|---|
| `sensitivity: "sensitive"` (défaut) | fournisseurs locaux uniquement |
| `sensitivity: "public"` | `PUBLIC_PROVIDER` s'il est disponible, sinon un local, sinon un cloud |
| `ZERO_CLOUD=true` | aucun cloud, quelle que soit la requête — Claude n'est même pas instancié |
| `provider` demandé hors politique | 403, avec la raison (non configuré, absent de `ALLOWED_PROVIDERS`, ZERO_CLOUD, données sensibles) |
| aucun fournisseur disponible | 503 |

**Règle** : le défaut est `sensitive`. Un appelant doit déclarer explicitement `public` pour
qu'une donnée parte vers le cloud — jamais l'inverse. Ne pas changer ce défaut.

Chaque appel écrit une ligne de journal d'audit (fournisseur, modèle, sensibilité, stop_reason,
tokens, durée) — **jamais le contenu des messages**.

## Fournisseur Claude — points d'attention

- Modèle par défaut `claude-opus-5-5`, non streaming, `max_tokens` plafonné par `MAX_TOKENS_CAP`.
- API stable uniquement (`client.messages.create`, aucun en-tête beta). Un refus du modèle
  remonte tel quel (`stop_reason == "refusal"`) : un agent le journalise et s'arrête, la
  passerelle ne rejoue jamais la requête sur un autre modèle.
- Les blocs de contenu (thinking compris) sont renvoyés tels que l'API les produit. Un agent
  doit les renvoyer **inchangés** au tour suivant : l'historique s'ajoute, il ne se réécrit pas.
- Timeouts et nouvelles tentatives (429, 5xx, réseau) gérés par le SDK
  (`ANTHROPIC_TIMEOUT_S`, `ANTHROPIC_MAX_RETRIES`).

## Fournisseur Ollama — points d'attention

- `/api/chat` non streaming ; conversion des blocs dans `ollama_convert_utils.py` (fonctions
  pures). Les blocs propres à Claude (thinking…) sont ignorés à l'aller.
- Pour un agent, choisir un modèle qui gère l'appel d'outils (qwen2.5, llama3.1…).
- GPU si présent sur le pod/la machine Ollama, sinon CPU (plus lent, mais fonctionnel).

## Architecture — DI edge=1

```
src/api/v1/
├── router.py                       # SEUL importeur de chat_config et des fournisseurs :
│                                   # construit les fournisseurs configurés + RoutingPolicy,
│                                   # injecte _CHAT_CFG (R12/R13)
└── chat/
    ├── chat_config.py              # variables d'environnement
    ├── chat_model.py               # ChatRequest, ChatResult, ProviderError, protocole ChatProvider
    ├── routing_service.py          # choose_provider() — la politique, pure et testée en matrice
    ├── anthropic_provider_service.py
    ├── ollama_provider_service.py
    ├── ollama_convert_utils.py     # format Claude <-> format Ollama
    └── chat_router.py              # /chat, /providers — endpoints uniquement
```

Ajouter un fournisseur : une classe `*_provider_service.py` qui respecte `ChatProvider`, son nom
dans `ProviderName` et dans `LOCAL_PROVIDERS` ou `CLOUD_PROVIDERS` (`chat_model.py`), sa
construction dans `router._build_providers()`.

## Monitoring

`GET /v1/metrics` (format Prometheus, `app_setup.register_metrics`) + logging JSON
structuré (`src/logging_config.py`, niveau via `LOG_LEVEL`). Voir `CLAUDE.md` racine
§ Monitoring (local).

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # OLLAMA_URL et/ou ANTHROPIC_API_KEY
uvicorn src.main:app --reload --port 8000
```

## Quality

```bash
pytest              # tests + coverage — Ollama et l'API Claude sont simulés, aucun appel réel
ruff check src/ tests/
mypy src/
bandit -r src/
pip-audit
```
