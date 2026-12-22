# Index des docs — à lire en premier

Lire celui-ci d'abord, puis seulement la section utile d'un doc (titre cherché avec Grep, lecture
avec offset/limit), jamais un doc entier sans raison.

## État du projet en une minute (2026-12-22)
- `main` : ancien paquet `rag/` (Chroma + e5-large + `/ask`), évaluation 28 questions publiée.
- PR #1 `demo-pages` : démo 100 % navigateur dans `docs/` (BM25, e5-small, hybride). Ouverte.
- PR `atlas-kit` (session 1) : socle atlas — `CLAUDE.md`, `.claude/` trié, 4 templates sous
  `services/` (tests verts), CI d'atlas, licences. Ouverte, base `demo-pages`.
- Prochaine étape : session 2, recherche sur `services/retrieval` + Qdrant (`PROCHAINES-SESSIONS.md`).

## CLAUDE.md — règles du projet (court)
| Section (titre à chercher) | Contenu | Statut |
|---|---|---|
| `## Projet` | corpus, contraintes, décisions (LLM au 3e temps, pas d'hébergement avec clé) | à jour |
| `## Architecture` | `services/*`, ancien `rag/` | à jour |
| `## Qualité — seuils à ne jamais abaisser` | gates CI | à jour |

## README.md — vitrine publique (anglais, moyen)
| Section | Contenu | Statut |
|---|---|---|
| `## Results` | chiffres des 3 modes + e5-large | dépassé dès la session 2 (découpage atlas) |
| `## What was verified` | ce qui a vraiment tourné | à jour |

## REVIEW.md — revue de la démo (moyen)
| Section | Contenu | Statut |
|---|---|---|
| `P1` | faits (✅) et restants | P1 du conseil à reprendre (`PROCHAINES-SESSIONS.md`) |

## services/<svc>/CLAUDE.md — un par service (long : lire par section)
`retrieval` (ml-inference-service), `ask` (microservice), `llm-gateway`, `review` (review-app).
