# /service-health — Santé et complétude des microservices

Vérifie que chaque microservice est structurellement complet et
syntaxiquement valide. Analyse statique uniquement (pas d'exécution).

## Ce que tu dois faire

1. Exécute le script de santé :
   ```
   python scripts/check_services.py
   ```
   Pour un seul service : `python scripts/check_services.py --service data-service`

2. Lis le rapport généré dans `docs/quality/service_health.txt`.

3. Présente un résumé par service avec son statut :
   - Structure : `src/`, `src/main.py`, `pyproject.toml`/`requirements.txt` présents
   - Syntaxe : aucun `SyntaxError` dans les fichiers `.py` du service
   - CRITICAL/HIGH remontés par le script

4. Les entrées de `SERVICES` dans `scripts/check_services.py` (`backend`,
   `frontend`, `data-service`, `embedding-service`) sont des **placeholders**
   à adapter une fois les vrais services du projet en place sous
   `services/` (voir `CLAUDE.md` § Architecture microservices) — le point
   d'entrée attendu est `src/main.py`, conforme à la structure des templates
   de ce repo (`templates/*/src/main.py`).

## Ce que le script vérifie réellement

| Check | Sévérité | Description |
|-------|----------|-------------|
| Structure | CRITICAL/HIGH | `src/`, `src/main.py`, `pyproject.toml` ou `requirements.txt` |
| Syntaxe | CRITICAL | `SyntaxError` dans tout `.py` du service |

`scripts/check_services.py` ne fait **pas** d'analyse de dépendances entre
services (pas de détection de cross-import, de singleton, ni de migration
`configure()`) — c'est un contrôle de structure/syntaxe minimal. Si ce
niveau de détail est nécessaire un jour, c'est à construire, pas déjà
présent dans le script actuel (corrigé le 2026-09-16 : cette commande
décrivait une version antérieure et plus riche du script qui n'existe plus).

## Complément : vérifier que les services tournent vraiment

Ce script fait de l'analyse statique uniquement.
Pour vérifier qu'ils démarrent : `make start` ou `make test`.
Pour vérifier un service isolément : `cd services/<service> && uvicorn <pkg>.main:app --port <port>`.
