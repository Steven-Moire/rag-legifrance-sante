# Revue du projet (cyber, back, front, architecture)

Revue faite sur la copie locale du code, sans accès au dépôt GitHub ni test dans Safari/Firefox/mobile. Chaque point
est classé : **P1** à corriger avant d'exposer quoi que ce soit, **P2** bonne pratique à faire, **P3** amélioration.
Rien de ceci n'a été corrigé, sauf mention contraire.

## Architecture
- **Choix actuel (fait) :** la démo publique est 100 % statique (GitHub Pages) et la recherche tourne dans le navigateur. Aucun serveur, aucune clé, aucun coût, rien à attaquer.
- **P1 si tu veux la génération LLM en ligne :** ne jamais mettre de clé dans le JS. Il faut un proxy (Cloudflare Worker ou équivalent) avec clé en secret, limitation de débit par IP, plafond de dépense côté fournisseur, Turnstile ou équivalent. C'est un coût et un compte : décision à toi, rien n'est prévu dans le code.
- **P3 :** séparer proprement trois parties : `rag/` (bibliothèque), `rag/api.py` (service, jamais exposé tel quel), `docs/` (site). Le site ne dépend pas de l'API.
- **P3 :** le texte embeddé contient la hiérarchie : à garder, mais à tester par ablation (avec/sans) sur les mêmes questions.

## Back (FastAPI, `rag/`)
- **P1** `/ask` sans authentification ni limitation de débit : si le service est exposé, n'importe qui consomme ta clé LLM. Ajouter auth (clé d'API en en-tête) + rate limit (slowapi ou en amont) avant tout déploiement.
- **P1** Entrées non bornées : `k` n'a pas de borne (mettre 1 à 20), `question` n'a pas de longueur maximale (ex. 500 caractères) dans `Ask`.
- **P2** `get_collection()` est appelé à chaque requête : ouvrir le client Chroma une seule fois (lifespan FastAPI).
- **P2** Aucune gestion d'erreur autour de l'appel LLM (timeout, quota, réponse vide) : try/except, timeout explicite, message générique côté client, pas de trace renvoyée.
- **P2** Injection de prompt : la question de l'utilisateur est dans le prompt. L'outil `get_article` est en lecture seule sur un corpus public, donc l'impact est faible, mais garder la limite de 3 tours, ne jamais ajouter d'outil qui écrit ou qui appelle le réseau, et ne jamais loguer ni exécuter la sortie du modèle.
- **P2** Vie privée : les questions peuvent contenir des données de santé. Ne pas les journaliser, et dire clairement que les questions partent chez le fournisseur du LLM si la génération est activée.
- **P2** CORS non configuré : si un front appelle un jour l'API, liste blanche explicite, jamais `*`.
- **P3** Tests manquants pour `api.py`, `generate.py` (client LLM simulé), `retrieve.py` (petit magasin Chroma en mémoire avec faux embedder).

## Chaîne d'approvisionnement
- **P1** `ingest.download` télécharge le parquet depuis Hugging Face sans révision figée ni somme de contrôle : figer la révision (SHA du commit du jeu de données) et vérifier un SHA-256.
- **P2** `requirements.txt` non figé : générer un fichier verrouillé (`pip-compile` ou `uv lock`), ajouter `pip-audit` et Dependabot.
- **P2** Docker : tourne en root, pas de `HEALTHCHECK`, image jamais construite, ni la base ni le modèle n'y sont. Utilisateur non root, volume pour `data/chroma`, modèle téléchargé au premier lancement ou cuit dans l'image.
- **P2** Licence : le jeu de données est une copie tierce de Légifrance (Licence Ouverte). Citer la source et la date dans le README (c'est fait), vérifier la licence du dépôt source avant de republier les textes dans `docs/data/chunks.json`.

## Front (`docs/`)
- **Déjà en place :** CSP dans `index.html`, texte inséré avec `textContent` (jamais `innerHTML`), bibliothèque transformers.js copiée dans le dépôt (version 3.8.1), révision du modèle figée, thème clair/sombre, FR/EN, `lang` mis à jour, libellés accessibles.
- **P2** Le moteur ONNX (fichiers wasm, 21 Mo) est chargé depuis cdn.jsdelivr.net au runtime, sans contrôle d'intégrité possible. Pour supprimer cette dépendance : copier `ort-wasm-simd-threaded.jsep.mjs/.wasm` dans `docs/vendor/` et régler `env.backends.onnx.wasm.wasmPaths`. 21 Mo passent sur GitHub Pages.
- **P2** Rien n'a été testé dans un vrai navigateur pour le mode sémantique (seulement en Node, avec le même modèle et le même code de recherche). Tester Chrome, Firefox, Safari iOS, avec connexion lente. Prévoir un bouton de confirmation avant le téléchargement de 118 Mo sur mobile.
- **P2** Contrastes, focus, lecteur d'écran : non audités (Lighthouse + axe à lancer).
- **P3** Le mode mots-clés est faible sur les questions de définition ; le mode hybride est le défaut conseillé et il est sélectionné par défaut.

## Évaluation
- **P1 (honnêteté)** 28 questions écrites par la même personne qui a lu le début des articles : score optimiste. Ajouter 30 questions écrites sans regarder les articles, par quelqu'un d'autre si possible, et ne jamais régler le système sur ce second jeu.
- **P2** Donner un intervalle (bootstrap) ou au moins écrire « ±1 question = 3,6 points » (c'est dans la page).
- **P2** La génération (fidélité, citations correctes) n'est pas évaluée du tout.
