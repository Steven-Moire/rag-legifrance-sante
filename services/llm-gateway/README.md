# llm-gateway

Passerelle LLM : un seul endpoint `POST /v1/chat`, routé vers un LLM local (Ollama) ou vers
l'API Claude selon la sensibilité des données. Voir `CLAUDE.md` pour la politique de routage
et l'architecture.

## Lancer en local

```bash
cp .env.example .env
# LLM local :
docker compose --profile ollama up -d
docker compose exec ollama ollama pull qwen2.5:7b-instruct
# puis OLLAMA_URL=http://ollama:11434 dans .env
# API Claude : renseigner ANTHROPIC_API_KEY dans .env
docker compose up --build app
```

## Exemple

```bash
# Données sensibles (défaut) : toujours en local
curl -s localhost:8000/v1/chat -H 'content-type: application/json' -d '{
  "messages": [{"role": "user", "content": "Résume ce contrat : ..."}]
}'

# Données publiques : PUBLIC_PROVIDER (Claude par défaut)
curl -s localhost:8000/v1/chat -H 'content-type: application/json' -d '{
  "sensitivity": "public",
  "messages": [{"role": "user", "content": "Explique le RAG en trois phrases."}]
}'

# Politique active
curl -s localhost:8000/v1/providers
```

Réponse : `{provider, model, stop_reason, content: [blocs], usage, max_tokens}`. Avec des
`tools`, `stop_reason == "tool_use"` : exécuter les outils demandés, ajouter la réponse de
l'assistant (blocs inchangés) puis un message `user` de blocs `tool_result`, et rappeler
`/v1/chat`.
