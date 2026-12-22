---
name: conseil
description: Réunit un conseil de voix indépendantes (sous-agents à neuf, en parallèle) quand plusieurs réponses crédibles existent — choix d'architecture, d'outil, de découpage, go / no-go. Trois modes - générique (5 voix transverses), domaine (back, front, ml, sécu, infra - 5 voix spécialisées), étendu (8 à 10 voix, rare, rapport daté, fin de sprint). Rend les positions brutes, le désaccord le plus fort et une recommandation ; la décision revient toujours à l'utilisateur.
origin: project
---

# /conseil — décider à plusieurs voix

Pour les **décisions ouvertes** : plusieurs chemins crédibles, pas de gagnant évident,
risque d'ancrage sur la conversation en cours. La valeur n'est pas l'unanimité, c'est
de rendre le désaccord lisible avant de choisir.

Reprend le `council` d'ECC (extraction de la question, position d'abord, garde-fous de
synthèse, tours de suivi), étendu aux modes domaine et étendu, avec les agents d'atlas.

## Quand ne PAS l'utiliser

| Au lieu du conseil | Utiliser |
|---|---|
| Question de fait (que fait ce code, quel port…) | lire le fichier, lancer la commande |
| Vérifier qu'une sortie est correcte | `santa-method` |
| Découper une fonctionnalité en étapes | agent `planner` |
| Relire du code (bugs, sécurité) | `code-reviewer`, `security-reviewer`, `/code-review` |
| Tâche d'exécution évidente | la faire |

## Étape 1 — Choisir le mode (et dire pourquoi, en une ligne)

Le mode peut être imposé par la demande (`/conseil back : …`, `/conseil étendu : …`),
par un prompt de session ou par une ligne de backlog. Sinon, le choisir et l'annoncer
**avant** de lancer : « Mode domaine back : la question ne touche que la persistance. »

| Mode | Voix (sous-agents) | Quand | Coût indicatif* |
|---|---|---|---|
| **générique** (défaut) | 5 | Décision transverse : plusieurs couches ou services touchés | ~200–350 k tokens |
| **domaine** `back` `front` `ml` `sécu` `infra` | 5 | Décision profonde dans un seul domaine | ~200–350 k tokens |
| **étendu** | 8 à 10 | Décision lourde ou difficile à défaire (architecture, premier déploiement, choix de stockage), fin de sprint | ~400–700 k tokens |

\* Mesuré le 2026-11-24 : un sous-agent démarre entre 40 et 70 k tokens de contexte
(system prompt, CLAUDE.md, règles, question et extraits). Le coût suit le nombre de
voix : ne pas prendre un mode plus large « pour être sûr ».

**Étendu : toujours confirmer avant de lancer** (`AskUserQuestion`), avec le coût
indicatif et les voix retenues. Pertinent seulement si une mauvaise décision coûterait
plus cher que le conseil : sinon, générique ou domaine.

## Étape 2 — Extraire la vraie question

Réduire la demande à une question explicite : que décide-t-on, quelles contraintes
comptent (règles de `CLAUDE.md`, frontières de services, seuils qualité, budget),
qu'est-ce qu'un succès ? Si la question est floue : **une** question de clarification
à l'utilisateur, puis on lance.

Contexte à donner aux voix : seulement ce qui change la réponse (extraits de fichiers,
sortie d'une commande, chiffres). **Jamais toute la conversation** : c'est le mécanisme
anti-ancrage.

## Étape 3 — Ta position d'abord

Avant de lire les autres voix, écrire : ta position, ses trois meilleures raisons, son
principal risque. Sinon la synthèse ne fait que refléter les voix externes.

## Étape 4 — Lancer les voix, à neuf, en parallèle

Un seul message, tous les appels `Agent` ensemble, `model: sonnet` sauf demande
contraire. Le **sceptique est dans tous les modes** et reçoit le contexte le plus
nu (jamais un verdict précédent).

### Voix du mode générique

| Voix | `subagent_type` | Regard |
|---|---|---|
| Architecte | `architect` | Justesse, maintenabilité, conséquences à long terme, frontières de services (`/v1/`) |
| Back | `fastapi-reviewer` | API, données, erreurs, performance côté serveur |
| Front / UX | `code-reviewer` | Ce que voit et vit l'utilisateur : clarté, accessibilité, parcours |
| Sécurité | `security-reviewer` | Surface d'attaque, données sensibles, secrets, option zéro cloud |
| Sceptique | `general-purpose` | Le problème existe-t-il ? Une option plus simple, ou ne rien faire ? Une hypothèse fausse ? |

### Voix des modes domaine (4 spécialistes + le sceptique)

| Domaine | Voix (`subagent_type` — angle) |
|---|---|
| `back` | `fastapi-reviewer` — API et Pydantic · `database-reviewer` — schéma, requêtes, migrations · `performance-optimizer` — latence, charge · `silent-failure-hunter` — erreurs avalées, replis trompeurs |
| `front` | `code-reviewer` — structure et état de l'UI · `e2e-runner` — parcours critiques testables · `general-purpose` — accessibilité et lisibilité · `performance-optimizer` — rendu, poids des pages |
| `ml` | `mle-reviewer` — données, entraînement, serving, rollback · `general-purpose` — évaluation (métriques, jeux de test, fuite) · `performance-optimizer` — coût et latence d'inférence · `security-reviewer` — fuite de données, appels cloud |
| `sécu` | `security-reviewer` — OWASP, entrées, secrets · `general-purpose` avec `agentic-security` — agents, hooks, MCP · `database-reviewer` — injection, droits · `silent-failure-hunter` — échecs qui laissent passer |
| `infra` | `general-purpose` avec `docker-patterns` / `deployment-patterns` — conteneurs, k8s, CI · `general-purpose` — exploitation (observabilité, alertes, reprise) · `security-reviewer` — durcissement, secrets, réseau · `performance-optimizer` — ressources, coûts |

Un domaine absent du tableau : choisir 4 agents de `.claude/agents/` dont le rôle
colle à la question, et le dire à l'utilisateur.

### Voix du mode étendu (8 à 10)

Les 5 voix du générique, plus 3 à 5 parmi :
- les spécialistes des domaines que la question touche (tableau ci-dessus) ;
- **le mainteneur** (`general-purpose`) : l'équipe dans six mois, sans la conversation —
  ça se comprend ? une commande de plus à retenir ? un piège à la reprise ?
- **le pragmatique** (`general-purpose`) : ce qui marche aujourd'hui sur la vraie
  machine et la vraie CI — coût d'installation, reproductibilité, réseau nécessaire.

### Consigne envoyée à chaque voix

```text
Tu es <VOIX> dans un conseil de décision à plusieurs voix. Lecture seule : ne modifie
aucun fichier, ne lance aucune commande qui écrit.

Question : <question>
Contraintes : <contraintes>
Contexte : <extraits utiles seulement>

Réponds en moins de 300 mots :
1. Position — 1 à 2 phrases
2. Raisons — 3 puces courtes
3. Risque — le principal risque de ta recommandation
4. Angle mort — une chose que les autres voix risquent de rater
Sois direct, sans précautions oratoires.
```

## Étape 5 — Synthèse, avec garde-fous

Tu es à la fois participant et synthétiseur :
- ne jamais écarter une voix sans dire pourquoi ;
- si une voix a changé ta recommandation, le dire explicitement ;
- toujours montrer le désaccord le plus fort, même rejeté ;
- deux voix ou plus alignées contre ta position initiale = un vrai signal ;
- les positions brutes restent visibles avant le verdict.

## Étape 6 — Rendu (lisible sur un téléphone)

```markdown
## Conseil (<mode>) : <titre court>

**Toi :** <position> — <pourquoi, une ligne>
**<Voix 2> :** <position> — <pourquoi>
… (une ligne par voix)

### Verdict
- **Consensus :** <où elles convergent>
- **Désaccord le plus fort :** <le plus important>
- **Prémisse :** <le sceptique a-t-il remis la question en cause ?>
- **Recommandation :** <le chemin proposé> — la décision revient à l'utilisateur
```

## Persistance

- **Générique / domaine** : rien d'écrit par défaut. Si la décision change quelque chose
  de durable → ADR (`architecture-decision-records`, dossier `.claude/decisions/` s'il
  existe), ou une ligne du backlog / de `PROCHAINES-SESSIONS.md`.
- **Étendu** : rapport daté `docs/conseils/YYYY-MM-DD_<sujet>.md` (question, voix,
  positions brutes, verdict, décision de l'utilisateur une fois prise). Pas de commit
  automatique.
- Jamais de notes dans `~/.claude/notes` ou un autre chemin parallèle.

## Tours de suivi

Un tour par défaut. Pour un deuxième : question resserrée, verdict précédent seulement
s'il est indispensable, sceptique toujours relancé à neuf.

## Rythme : fin de sprint

À la fin de chaque sprint, `/friday` (Phase 6b) recense les questions ouvertes du sprint
et propose un `/conseil étendu` sur les **1 à 3** qui le méritent, et seulement
celles-là. Aucune n'en vaut la peine : on l'écrit dans le rapport (« conseil étendu non
lancé : aucune question ouverte qui le justifie ») et on passe. Le rituel, c'est de se
poser la question à chaque fin de sprint, pas de lancer un conseil à chaque fois.

## Anti-patterns

- Utiliser le conseil pour relire du code ou exécuter une tâche
- Donner toute la conversation aux voix (ancrage)
- Prendre l'étendu par défaut « pour être sûr » (coût ×2 pour rien)
- Cacher le désaccord dans le verdict
- Lancer l'étendu sans confirmation ni coût annoncé

## Voir aussi

- `santa-method` — vérification adverse d'une sortie
- `architecture-decision-records` — formaliser une décision durable
- `search-first` — rassembler des références externes avant le conseil
- `friday` / `monday` — rituel de fin de sprint (Phase 6b / Étape 3)
