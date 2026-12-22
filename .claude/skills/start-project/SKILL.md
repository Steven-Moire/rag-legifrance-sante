---
name: start-project
description: Démarre un projet à partir d'atlas — détecte si le CLAUDE.md est encore celui du template, pose les questions qui conditionnent l'architecture (type de projet, données sensibles, GPU, LLM local/API/hybride, agent planifié), remplit la section Projet, active les options et propose les templates à garder. À lancer en premier dans tout clone d'atlas.
origin: project
---

# /start-project — Démarrer un projet depuis atlas

atlas est un catalogue de templates. Un projet commence par un clone d'atlas, puis
ce skill transforme le `CLAUDE.md` générique en `CLAUDE.md` du projet. Sans ce
passage, Claude travaille avec les règles d'atlas lui-même (catalogue, pas produit)
et des placeholders (`[ton projet]`) — c'est ce que le skill évite.

## Déclencheur

`/start-project` — juste après le clone, avant toute ligne de code. Relançable :
sur un projet déjà configuré, il propose une mise à jour au lieu de tout refaire.

## Principe

- **Détecter avant d'agir** : on ne réécrit pas un `CLAUDE.md` de projet.
- **Questions groupées** (`AskUserQuestion`, 4 max par appel), réponses par défaut
  raisonnables, jamais de choix d'architecture fait à la place de l'utilisateur.
- **Rien d'irréversible sans confirmation** : aucune suppression de template, aucun
  changement de remote git, aucun push sans accord explicite (CLAUDE.md § Validation
  humaine).
- **Ne pas vider le CLAUDE.md** : les sections génériques (contrat comportemental,
  qualité, sécurité) restent valables ; seules la section « Projet » et ce qui
  dépend des réponses changent.

---

## Étape 0 — Où suis-je ? (détection, ~1 min)

```bash
head -1 CLAUDE.md                                # "# CLAUDE.md — atlas" ?
grep -c "\[ton projet\]" CLAUDE.md               # placeholder encore là ?
git remote get-url origin 2>/dev/null            # pointe encore vers atlas ?
ls templates/ 2>/dev/null                        # catalogue complet ?
```

| Constat | État | Action |
|---|---|---|
| Titre « atlas » + placeholder `[ton projet]` + remote = dépôt atlas | **Dépôt atlas lui-même** | **STOP** : « Tu es dans atlas, pas dans un projet. Clone-le d'abord (`git clone … mon-projet`) et relance `/start-project` dans le clone. » Ne rien modifier. |
| Titre « atlas » ou placeholder `[ton projet]`, remote ≠ atlas (ou absent) | **Clone non configuré** | Dérouler les étapes 1 à 6. |
| Section « Projet » remplie, titre ≠ atlas | **Projet déjà configuré** | Afficher la configuration actuelle (section Projet), demander ce qui change, ne modifier que ça. |

Cas ambigu (ex. placeholder rempli mais titre « atlas ») → le dire et demander.

---

## Étape 1 — Questions (2 appels `AskUserQuestion` maximum)

**Appel 1 — le projet**
1. **Nom du projet** (texte libre via « Other »).
2. **Type** : RAG (questions sur des documents) · Agent (tâches autonomes, ex. une
   fois par jour) · RAG puis agent · ML classique (classification, clustering…) ·
   Autre.
3. **Données sensibles ?** (données client, personnelles, confidentielles) : Oui →
   option « Zéro cloud » · Non · Mixte (certaines sources seulement).
4. **Matériel** : GPU NVIDIA ≥ 8 Go VRAM · GPU plus petit · CPU seulement.

**Appel 2 — le LLM et l'exécution** (seulement si le type implique un LLM)
1. **Fournisseur LLM** — dans tous les cas via `llm-gateway` (un seul endpoint
   `/v1/chat`, même format quel que soit le fournisseur) :
   - **Local** (Ollama derrière la passerelle, GPU si présent sinon CPU) —
     obligatoire si « Zéro cloud » (`ZERO_CLOUD=true`) ;
   - **API** (Claude) — meilleure fiabilité d'appel d'outils pour un agent ;
   - **Les deux** — local par défaut (`sensitivity: "sensitive"`), API seulement
     pour les requêtes déclarées `public`. Choix recommandé si « Données
     sensibles = Mixte ».
   `llm-inference-service` reste pour la génération par lots sur GPU avec des
   prompts versionnés, pas pour un agent conversationnel.
2. **Exécution planifiée ?** (agent quotidien) : Oui (CronJob k8s / tâche
   planifiée) · Non · Plus tard.
3. **Base vectorielle** (si RAG) : Qdrant (recommandé) · pgvector (si Postgres déjà
   prévu) · À décider.
4. **Corpus / dataset** : texte libre court (nature, volume, format).

Règles de cohérence à appliquer avant d'écrire (et à signaler, pas à imposer) :
- « Données sensibles = Oui » + « Fournisseur = API » → contradiction : le dire,
  proposer Local ou Les deux avec règle de routage.
- « CPU seulement » + « Local » → prévenir : génération lente (Ollama CPU), agent
  multi-étapes peu réaliste ; proposer Les deux.
- « Agent » + « Local » avec un petit modèle → prévenir : appel d'outils peu fiable.

---

## Étape 2 — Récapitulatif et confirmation

Afficher le plan **avant** toute écriture :
- section « Projet » telle qu'elle sera écrite ;
- options activées (Zéro cloud, LLM, planification) ;
- templates conseillés (voir étape 4) et ceux qui deviendraient inutiles ;
- allègement du contexte proposé (étape 4b) : règles rendues conditionnelles, skills,
  commandes et agents archivés ;
- termes confidentiels à ajouter (liste du projet + `~/.claude/`) ;
- fichiers de démarrage créés (`backlog.yaml`, `docs/INDEX.md`,
  `PROCHAINES-SESSIONS.md`, `docs/archive/sessions-faites.md`) ;
- historique git neuf ou non (étape 5).

Attendre un « ok » explicite.

---

## Étape 3 — Écrire le CLAUDE.md du projet

1. Titre : `# CLAUDE.md — <nom du projet>` (+ une ligne « Démarré depuis atlas le
   <date> »).
2. Section **Projet** : remplacer chaque placeholder par les réponses (Nom, Domaine,
   Stack principale — ajouter la base vectorielle, Contraintes spécifiques, Corpus).
3. **Option Zéro cloud** : si choisie, la marquer **ACTIVE** en tête de sous-section
   et rappeler le pattern `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` ; sinon la marquer
   « non active » (ne pas supprimer le texte : il sert si le besoin change).
4. Ajouter une sous-section **« LLM et exécution »** : fournisseur retenu (local /
   API / les deux + règle de routage), réglages `llm-gateway` correspondants
   (`ZERO_CLOUD`, `ALLOWED_PROVIDERS`, `PUBLIC_PROVIDER`), modèle visé, planification (oui/non, fréquence),
   et pour un agent les garde-fous à prévoir dès le départ : budget par exécution,
   journal des actions, validation humaine avant toute action irréversible,
   interrupteur de désactivation.
   Si « Exécution planifiée = Oui » : préciser le déploiement prévu — chart
   `charts/generic-service` en `workload: cronjob` (`cronjob.schedule`,
   `cronjob.command`), dont `cronjob.suspend` (interrupteur),
   `concurrencyPolicy: Forbid` et `activeDeadlineSeconds` (budget temps)
   couvrent déjà une partie des garde-fous ci-dessus.
5. Ajouter une courte section **« Où lire »** (méthode de reprise, étape 6) :
   « `docs/INDEX.md` d'abord, puis seulement la section utile. `PROCHAINES-SESSIONS.md`
   ne contient que ce qui reste à faire. Une conversation par sujet ; au hook de budget
   de contexte, proposer un découpage seulement si la suite se sépare. »
6. Ne pas toucher aux autres sections (contrat comportemental, qualité, sécurité,
   modes opératoires).

---

## Étape 4 — Templates : garder, adapter, retirer (proposition seulement)

| Type de projet | Templates utiles |
|---|---|
| RAG | document-ingestion-service, ml-inference-service (embeddings), microservice (squelette du service `/v1/ask`), llm-gateway (génération), review-app (évaluation des réponses) |
| Agent | microservice (squelette du job), llm-gateway (LLM local et/ou API), review-app (journal et validation des actions) |
| ML classique | ml-inference-service, document-ingestion-service si documents |

`dashboard` est utile partout (backlog, diagrammes, passation).

Lister les templates qui ne servent pas et **demander** avant de les supprimer
(suppression = validation humaine obligatoire). Ne rien supprimer par défaut : un
template inutilisé ne coûte que de la place.

---

## Étape 4b — Alléger le contexte de Claude (proposition, ~10 min)

Chaque requête envoie `CLAUDE.md`, les règles sans `paths:` et les descriptions de
toutes les skills, commandes et agents. Atlas démarre à ~80 k tokens de contexte, dont
~30 k qui viennent de lui (mesuré le 2026-11-24). Un projet n'utilise qu'une partie
de ce catalogue, et le reste est payé à chaque tour et par chaque sous-agent : les
voix de `/conseil`, par exemple. Retour d'expérience : un projet issu d'atlas a gagné
~17 k tokens par requête avec ce tri.

**Rien n'est supprimé.** Claude Code ne charge que `.claude/{rules,skills,commands,agents}/`.
Archiver un élément, c'est le déplacer dans le dossier frère `*-atlas/`
(`.claude/skills-atlas/`, `commands-atlas/`, `agents-atlas/`, `rules-atlas/`). Pour le
réactiver, on le remet en place.

1. **Mesurer avant** : contexte de départ de cette conversation (fonctions du hook) :
   ```bash
   node -e "const h=require('./.claude/hooks/context-budget.js');const f=process.argv[1];console.log(Math.round(h.baselineTokens(f)/1000)+' k')" "$(ls -t ~/.claude/projects/<dossier-du-projet>/*.jsonl | head -1)"
   ```
   (`<dossier-du-projet>` : chemin du projet, chaque caractère hors lettre et chiffre
   remplacé par `-`). Pour le détail par élément : skill `context-budget`.
2. **Règles : les rendre conditionnelles plutôt que les archiver.** Une règle qui ne
   concerne qu'un type de fichier reçoit un frontmatter `paths:`. Elle n'est alors
   chargée que lorsque Claude touche ces fichiers. Candidates, toujours chargées
   aujourd'hui alors qu'elles ne servent qu'à certains fichiers :
   `python/import_cascade.md` et `python/sonarqube.md` → `paths: ["**/*.py"]`,
   `common/github-actions-security.md` → `paths: [".github/workflows/**"]`.
   On archive seulement une règle qui ne sert pas du tout : `node.md`, propre au code
   d'ECC, si le projet ne maintient pas ECC.
3. **Skills, commandes, agents : proposer un tri selon le type de projet.**

   | Garder | Éléments |
   |---|---|
   | Socle (tous projets) | `start-project`, `conseil`, `friday`, `monday`, `passation`, `python-patterns`, `python-testing`, `fastapi-patterns`, `docker-patterns`, `deployment-patterns`, `security-review`, `security-scan`, `santa-method`, `search-first`, `verification-loop`, `tdd-workflow`, `architecture-decision-records`, `context-budget` ; tout ce que `friday` appelle (`repo-scan`, `production-audit`, `skill-comply`, `skill-stocktake`, `rules-distill`, `eval-harness`) |
   | RAG | `iterative-retrieval`, `regex-vs-llm-structured-text`, `cost-aware-llm-pipeline`, `prompt-optimizer`, `benchmark` |
   | Agent | `agentic-engineering`, `agentic-security`, `agent-harness-construction`, `agent-introspection-debugging`, `autonomous-loops`, `safety-guard`, `mcp-server-patterns`, `cost-aware-llm-pipeline` |
   | ML classique | `mle-workflow`, `pytorch-patterns`, `benchmark` |
   | Selon la stack | `postgres-patterns`, `redis-patterns`, `database-migrations`, `e2e-testing`, `web-rules` (front) |

   À archiver par défaut : les autres langages (commandes `cpp-*`, `go-*`, `rust-*`,
   `typescript-rules`), les domaines absents (santé, `scientific-*`, `recsys-*`,
   `quality-nonconformance`), la maintenance d'ECC lui-même (`configure-ecc`,
   `ecc-guide`, `everything-claude-code`, `ecc-tools-cost-audit`, `agent-sort`,
   `gan-*`…), et les agents des domaines absents. Les commandes suivent les skills
   qu'elles lancent.
4. **Vérifier les dépendances avant de déplacer** : pour chaque élément à archiver,
   `grep -rl "<nom>" .claude/{skills,commands,agents,rules} CLAUDE.md` parmi ce qui
   reste. S'il est cité, on le garde ou on le signale.
5. Montrer la liste (gardés / archivés / règles rendues conditionnelles) et **attendre
   l'accord**. Ensuite, déplacer avec `git mv` et écrire un `LISEZMOI.md` dans chaque
   dossier `*-atlas/` (pourquoi, date, comment réactiver).
6. **Tracer dans le `CLAUDE.md` du projet** : une ligne « Contexte allégé le <date> :
   X k → Y k, voir `.claude/*-atlas/LISEZMOI.md`. Ne pas réimporter les éléments
   archivés lors d'une mise à jour depuis atlas. » Mesurer *Y* dans une conversation
   neuve, avec la commande de l'étape 1.

Dépôt public et outillage à ne pas publier : proposer d'ajouter les `*-atlas/` au
`.gitignore` au lieu de les versionner.

---

## Étape 5 — Sécurité du nouveau projet

- Termes confidentiels (cf. `.claude/rules/common/security.md` § Résidus client) :
  proposer d'ajouter les noms du client, du projet et des datasets sensibles cités
  dans les réponses **aux deux listes** — `.claude/known-sensitive-terms.json` du
  projet, et `~/.claude/known-sensitive-terms.json` (tous les clients, hors repo,
  pour que les projets suivants restent protégés). Si la liste du projet contient
  des termes d'un autre client (atlas ancien, avant 2026-10-14), proposer de la vider.
- **Historique git neuf** : le clone porte tout l'historique d'atlas (anciens
  commits, traces de projets précédents, anciennes versions de la liste de termes).
  Livrer ou pousser ce projet chez le client le livrerait aussi. Proposer, **avec
  confirmation explicite** (suppression de `.git`, irréversible) :
  ```bash
  rm -rf .git && git init -b main
  ```
  Le premier commit de l'étape 6 devient alors le seul commit du projet, et il n'y a
  plus de remote : proposer `git remote add origin <nouveau-dépôt>` sans l'exécuter.
  Si l'utilisateur refuse (garder l'historique), au minimum : si `origin` pointe
  encore vers le dépôt atlas, **le signaler** et proposer
  `git remote set-url origin <nouveau-dépôt>` sans l'exécuter — pousser le projet
  dans atlas mélangerait les deux.

---

## Étape 6 — Démarrage

- Créer `backlog.yaml` à la racine (format de `templates/dashboard/backlog.yaml`)
  avec un premier sprint tiré du type de projet (ex. RAG : ingestion → embeddings
  par passage → recherche → `/v1/ask` → évaluation).
- Créer les trois fichiers de la **méthode de reprise** (squelettes ci-dessous).
  Le backlog dit *quoi* construire (stories, points, lu par `/monday`). Cette méthode
  dit *comment reprendre* : chaque conversation repart d'un résumé d'une page et d'un
  prompt prêt à coller, sans relire l'historique ni les docs en entier. C'est ce qui
  rend le découpage proposé par le hook `context-budget` bon marché.
- Proposer un premier commit (`chore: démarrer <nom> depuis atlas`) — sans pousser.

### Méthode de reprise : les trois fichiers

**`docs/INDEX.md`**, à lire en premier dans chaque conversation, à tenir à jour à
chaque changement de doc :

```markdown
# Index des docs — à lire en premier

Lire celui-ci d'abord, puis seulement la section utile d'un doc (titre cherché avec
Grep, lecture avec offset/limit), jamais un doc entier sans raison.

## État du projet en une minute (<date>)
- <ce qui marche, ce qui est en cours, la prochaine étape — une puce par sujet>

## <docs/fichier.md> — <rôle> (<court | long : lire par section>)
| Section (titre à chercher) | Contenu | Statut |
|---|---|---|
| `## …` | … | à jour / dépassé / à décider |
```

**`PROCHAINES-SESSIONS.md`**, à la racine, ne contient que ce qui reste à faire :

````markdown
# Prochaines sessions — une conversation par sujet

Chaque conversation repart de `docs/INDEX.md`. Ce qui est fait est archivé dans
`docs/archive/sessions-faites.md`. Ordre conseillé (<date>) : <A → B → C>.

Rappels valables partout : <commandes de vérification, services à lancer>.

## <n>. <Sujet>
**État (<date>)** : <une à trois lignes>.
**Prompt à coller** :
```
Lis docs/INDEX.md, puis <sections précises>. On travaille <sujet>.
1. <tâche> — <contraintes, décisions déjà prises, points mis de côté à reprendre>
Mets à jour <docs> et docs/INDEX.md, commit, demande-moi avant de pousser.
```
````

**`docs/archive/sessions-faites.md`** contient l'historique (« qu'avait-on décidé, et
pourquoi ? »). En **fin de session, dans le même commit** : déplacer le prompt exécuté
et son compte rendu (« Fait le <date> : … ») de `PROCHAINES-SESSIONS.md` vers
l'archive, ne laisser qu'une ligne d'état, écrire le prompt de la session suivante.
Tout point mis de côté pendant la session va dans le prompt de la session qui le
reprendra (contrat comportemental, règle 6).
- Conclure par la **tâche de démarrage recommandée** : une seule, concrète.

## Ce que ce skill ne fait PAS

- Il ne code pas le RAG ni l'agent : il prépare le terrain et les règles.
- Il n'archive aucune skill, commande, agent ou règle sans accord (étape 4b), et
  n'en supprime jamais : il les déplace dans `.claude/*-atlas/`.
- Il ne supprime aucun template, ne réinitialise pas l'historique git, ne change
  aucun remote, ne pousse rien sans accord.
- Il n'installe pas ECC sur un dépôt existant : atlas n'a plus d'installeur
  (retiré le 2026-11-25). Pour transporter ECC ailleurs : `/ecc-export` puis
  `/ecc-import`.

## Voir aussi

- `/friday`, `/monday` — rituels qualité/planification une fois le projet lancé
- `/agentic-engineering`, `/agentic-security`, `/cost-aware-llm-pipeline` — avant
  d'écrire un agent
- `/iterative-retrieval` — réglage de la recherche d'un RAG
