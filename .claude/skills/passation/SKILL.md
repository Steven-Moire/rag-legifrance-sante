---
name: passation
description: Génère un document de passation complet et daté — inventaire structure, architecture, état déploiement, ce qui a été fait, ce qui reste, pièges connus, guide reprise de zéro. Inclut un résumé non-technique pointant vers docs/GUIDE-DEBUTANT.md pour public non-technique/débutant total. Réutilisable sur tout projet.
origin: project
---

# /passation — Document de passation complet

Génère un snapshot exhaustif du projet à un instant T pour permettre à quelqu'un
d'autre (ou à toi dans 6 mois) de reprendre le projet sans perte d'information.

**Output** : `docs/passation/YYYY-MM-DD_passation.md` daté et versionné.

---

## Déclencheur

`/passation` — avant un départ en congés, un handover d'équipe, une mise en prod
majeure, ou simplement pour documenter l'état du projet à un jalon.

---

## Séquence d'exécution

### Phase 1 — Inventaire structure (Bash, ~5 min)

**Générique par construction** : ne jamais hardcoder de nom de service, de
dossier de déploiement ou de plage de ports — ce skill tourne sur n'importe
quel projet. Toujours *découvrir* la structure avant de la décrire.

```bash
# Arborescence complète trackée par git — fonctionne sur tout repo, reflète
# uniquement le produit réel (tout ce qui est vendored/personnel/généré et
# non pertinent doit déjà être hors tracking git, pas à filtrer ici)
git ls-files | sort | head -400

# Découverte des services/modules — ne pas supposer une liste de noms.
# Un "service" = un dossier avec son propre manifeste de dépendances.
find . -maxdepth 2 \( -name "pyproject.toml" -o -name "package.json" \
  -o -name "go.mod" -o -name "Cargo.toml" -o -name "requirements.txt" \) \
  -not -path "*/node_modules/*" 2>/dev/null

# Ports — chercher dans le Makefile/docker-compose/.env.example, jamais
# supposer une plage. Un Makefile bien fait a souvent des variables PORT_*.
grep -n "PORT" Makefile docker-compose*.yml .env.example 2>/dev/null | head -40

# Variables d'environnement nécessaires
cat .env.example 2>/dev/null || echo "pas de .env.example trouvé"

# État git
git log --oneline -20
git status --short

# CI/CD — découvrir les workflows, ne pas supposer un nom de fichier
find .github/workflows -name "*.yml" -o -name "*.yaml" 2>/dev/null
# puis lire chaque fichier trouvé : grep -E "job|name:|image:|on:" <fichier> | head -60

# Manifests de déploiement — chercher les emplacements usuels, aucun n'est garanti
find . -maxdepth 3 \( -iname "kubernetes" -o -iname "k8s" -o -iname "manifests" \
  -o -iname "helm" -o -iname "terraform" \) -type d 2>/dev/null
# si trouvé : grep -rh "image:" <dossier>/ 2>/dev/null | sort -u

# Dépendances — pour chaque service découvert à l'étape "Découverte" ci-dessus
for f in $(find . -maxdepth 2 -name "pyproject.toml" 2>/dev/null); do
  echo "=== $f ===" && grep -A20 "\[project\]" "$f" | head -25
done

# Coverage actuel — chercher les rapports générés, format variable selon l'outil
find . -maxdepth 2 -name "*.cov.xml" -o -maxdepth 2 -name "coverage.xml" 2>/dev/null
```

---

### Phase 2 — Lecture des fichiers clés (~10 min)

Lire dans cet ordre (adapter selon ce qui existe dans le projet) :

1. `CLAUDE.md` (ou équivalent — `AGENTS.md`, `.cursorrules`...) — contexte
   projet, architecture, règles (notamment une section "Structure du repo" si
   elle existe — évite de confondre du tooling annexe avec le produit)
2. `README.md` — description publique
3. Le(s) fichier(s) CI/CD trouvé(s) en Phase 1 — pipeline complet
4. `Makefile` (ou équivalent — `justfile`, `package.json` scripts...) —
   commandes disponibles
5. Le(s) dossier(s) de manifests de déploiement trouvé(s) en Phase 1, s'il y
   en a — pas tous les projets ne déploient pas sur K8s
6. Chaque manifeste de dépendances découvert en Phase 1 — dépendances et
   seuils qualité
7. `docs/` — toute doc existante (friday-audits, standards internes extraits, etc.)
8. `.env.example` — variables d'environnement
9. `docs/GUIDE-DEBUTANT.md` s'il existe — ne pas le régénérer (contenu stable,
   pédagogique, pas daté), juste vérifier qu'il existe encore pour le référencer en
   Section 0 du document généré. S'il n'existe pas et que le projet a un public
   non-technique ou de nouveaux arrivants (peu importe leur statut — stagiaire,
   alternant, salarié, prestataire externe), proposer explicitement à l'utilisateur
   de le créer — ne jamais l'écrire sans validation, ce n'est pas un inventaire mais
   un contenu pédagogique qui engage une forme éditoriale. Rédiger ce guide de façon
   générique : jamais de personne nommée, jamais de rôle supposé du lecteur (pas de
   "tu es le tuteur/l'alternant") — le lecteur réel n'est jamais connu à l'avance et
   change avec le temps.

Pour chaque service, lire aussi son `src/*/main.py` pour comprendre le point d'entrée.

---

### Phase 3 — Analyse de l'état (~5 min)

```bash
# Checkmarx — dernier rapport local s'il existe (voir aussi Phase 3.6,
# qui couvre la vérification complète, pas seulement la lecture)
find . -iname "CodeGuard*.md" -path "*checkmarx*" 2>/dev/null | xargs cat 2>/dev/null | head -80

# SonarQube — dernière analyse (si disponible localement)
cat sonar-project.properties 2>/dev/null

# Tests — état actuel, pour chaque service découvert en Phase 1
for f in $(find . -maxdepth 2 -name "pyproject.toml" 2>/dev/null); do
  d=$(dirname "$f")
  echo "=== $d ===" && (cd "$d" && python3 -m pytest --tb=no -q 2>/dev/null | tail -3)
done

# DVC — seulement si le projet l'utilise
if [ -f .dvc/config ] || [ -f *.dvc ] 2>/dev/null || find . -maxdepth 3 -name "*.dvc" -print -quit 2>/dev/null | grep -q .; then
  dvc status 2>/dev/null | head -20
fi

# Backlog / suivi de sprint — chercher les emplacements usuels, aucun n'est garanti
find . -maxdepth 3 -iname "backlog.yaml" -o -iname "backlog.yml" -o -iname "BACKLOG.md" 2>/dev/null
```

---

### Phase 3.5 — Vérification Checkmarx (ou l'outil de scan équivalent) complète

**Ne jamais se contenter de copier le rapport tel quel dans le document.** Un
rapport de scan brut liste des symptômes ; la passation doit dire ce qui est
réel, ce qui est un faux positif vérifié, et ce qui est accepté comme risque —
avec preuve pour chaque catégorie. C'est ce qui évite à l'utilisateur de se
faire challenger sans réponse par un tuteur, un auditeur ou un successeur.

**Où trouver le rapport** : demander à l'utilisateur de le coller (format
habituel : export Checkmarx CodeGuard ou équivalent), ou chercher un fichier
local (`find . -iname "*codeguard*" -o -iname "*checkmarx*"`). Toujours noter
le **scan id** et la **date d'exécution exacte** — c'est la preuve citable
si quelqu'un demande "d'où vient cette info ?".

Pour **chaque finding**, appliquer cette procédure avant de le classer :

1. **SCA (dépendance vulnérable)** :
   - Identifier le paquet et la version exacte flaggée.
   - `pip index versions <paquet>` (ou équivalent npm/cargo/go) — si le paquet
     flaggé est déjà la dernière version publiée, aucun correctif de code
     n'est possible → candidat **"risk accepted"**, documenter pourquoi le
     contexte réel limite l'exploitabilité (accès réseau requis ? donnée
     jamais exposée ? fonction vulnérable jamais appelée par ce code ?).
   - Si une version plus récente existe → vérifier si elle corrige
     spécifiquement la CVE citée avant de recommander un bump (ne jamais
     supposer qu'une version plus récente = corrigée sans vérifier, et ne
     jamais bump sans tester derrière).

2. **SAST (code applicatif)** — vérifier le code réel à la ligne citée avant
   de conclure quoi que ce soit, ne jamais classer sur la seule base du nom
   du finding :
   - **XSS (reflected/stored)** : le moteur de template auto-échappe-t-il par
     défaut (Jinja2, la plupart des moteurs modernes le font) ? Chercher
     `|safe`, `Markup(`, `dangerouslySetInnerHTML`, `v-html`, `innerHTML =` —
     leur absence totale est une preuve de faux positif à citer.
   - **DoS / ressource non fermée** : le code utilise-t-il déjà un context
     manager (`with ... as x:`) ou équivalent ? Si oui, faux positif — le
     scanner ne détecte pas toujours ce pattern correctement.
   - **SSRF / taint** : la valeur utilisateur transite-t-elle déjà par une
     validation (allowlist, comparaison stricte) avant l'usage sensible ? Si
     oui mais que l'URL/commande est construite avec la variable brute plutôt
     que la valeur validée, c'est un vrai défaut d'hygiène de taint (fixable
     en une ligne : utiliser la valeur validée, pas l'entrée brute).
   - **Open Redirect** : la cible peut-elle réellement contenir un scheme/host
     externe (`http://`, `//host`) ? Si le framework ne parse que le path
     (ex. `request.path` Flask) ou si une regex bloque déjà `:`/`//`, faux
     positif à documenter avec la preuve du garde-fou existant.
   - **Communication over HTTP** : le trafic est-il strictement loopback
     (`127.0.0.1`/`localhost`) ou interne à un cluster ? Si oui, ajouter du
     TLS n'apporte aucune protection MITM réelle — accepté, pas à corriger.

3. **Legal / licences** :
   - Identifier la dépendance directe qui tire le paquet sous licence
     copyleft (GPL/LGPL/AGPL...), transitive ou non.
   - Chercher la policy open-source de l'organisation si elle existe
     (demander à l'utilisateur ou chercher dans une base de connaissance
     interne) — beaucoup de policies autorisent l'usage interne non distribué
     de composants copyleft, la restriction ne s'appliquant qu'à la
     publication/distribution/commercialisation. Ne jamais présumer que
     "Legal HIGH" = blocage total sans avoir vérifié la policy réelle.
   - **Ne jamais trancher soi-même une question légale.** Documenter l'usage
     réel (modifié ? redistribué ? interne uniquement ?) et le contact à
     saisir (OSPO ou équivalent), et signaler explicitement à l'utilisateur
     qu'il doit lui-même initier la démarche si le projet est déjà en
     production (un rapport de scan qui classe quelque chose "NO-GO for
     production" sur une appli déjà déployée n'est pas une simple case à
     cocher — voir Phase 3quater si l'utilisateur veut rédiger le contact).

4. **Corrections réelles** : si un finding est un vrai défaut corrigible sans
   risque (ex. message d'erreur qui fuite un détail technique au client, taint
   hygiene), le signaler à l'utilisateur avec le fix proposé et **attendre
   validation avant de toucher au code** — Phase 3.5 vérifie et classe, elle
   ne corrige jamais en silence.

Produire un tableau récapitulatif (catégorie, nombre, statut, preuve) à
inclure dans la section 5 du document généré — voir le gabarit Phase 4.

---

### Phase 3.6 — Rédaction d'un mail de contact si nécessaire (uniquement sur demande explicite)

Si un point Legal/SCA nécessite de contacter une équipe interne (OSPO,
sécurité...) et que l'utilisateur demande de l'aide pour rédiger le mail :
rester factuel, citer les identifiants exacts (scan id, contrôle de sécurité
concerné si connu, policy citée), poser une question fermée (oui/non plutôt
qu'ouverte) pour faciliter une réponse rapide. Éviter les tournures trop
lissées/génériques qui trahissent un texte généré (ex. tirets cadratins en
série, formules d'ouverture creuses) — un mail professionnel court et direct
passe mieux qu'un mail trop poli. Ne jamais envoyer le mail soi-même : le
rédiger, le donner à l'utilisateur, il l'envoie lui-même.

### Phase 3.7 — Vérification de l'intégration dashboard (obligatoire si un dashboard existe)

Si le projet a un dashboard web (ex. `dashboard/app.py`, `dashboard/src/dashboard/app.py`
ou `dashboard/src/dashboard/main_dashboard.py` selon que le service est à plat, en package avec
point d'entrée `app.py`, ou en package aligné sur la convention `main.py` des autres
services — Flask/FastAPI), vérifier s'il a un onglet/une page dédiée à la passation —
c'est ce qui rend le document consultable par un public non-technique sans passer par
le terminal.

```bash
# Le dashboard a-t-il déjà une route/page passation ? (les conventions possibles)
grep -rln "passation" dashboard/app.py dashboard/src/dashboard/app.py \
  dashboard/src/dashboard/main_dashboard.py dashboard/templates/*.html 2>/dev/null
```

**Trois cas possibles :**

1. **Aucune route trouvée** → signaler le gap à l'utilisateur, proposer de créer une
   page qui liste et permet de lire/télécharger les fichiers de `docs/passation/`
   (et `docs/GUIDE-DEBUTANT.md` s'il existe). Ne jamais créer cette page sans
   validation — c'est du code UI visible, pas un inventaire.

2. **Route trouvée, semble à jour** → rien à faire, le mentionner dans le rapport
   final à l'utilisateur.

3. **Route trouvée, mais contient du contenu figé qui peut diverger** → c'est le piège
   principal à détecter. Symptômes à chercher dans le template HTML :
   - Des tableaux d'état (ex. "Déploiement PROD", statut par service) écrits en dur
     avec des valeurs qui datent de la création de la page, jamais régénérées
   - Des listes de "pièges connus" qui mélangent des règles permanentes (ne périment
     jamais, ex. contraintes d'architecture) et des statuts d'incidents ponctuels
     (peuvent être résolus depuis, ex. "X manque sur le cluster — contacter Y")
   - Vérifier la date du dernier commit qui a touché ce template
     (`git log -3 -- <chemin_template>`) contre la date des événements qu'il décrit —
     si un commit plus récent que le template a résolu ce que le template décrit
     comme "en cours", c'est une preuve de péremption
   Si détecté : signaler explicitement à l'utilisateur (ne jamais corriger en silence,
   c'est un changement de contenu affiché à un public non-technique) avec la preuve
   concrète (quel commit contredit quelle ligne du template), et proposer soit de
   retirer le contenu périmable au profit d'un renvoi vers le document daté le plus
   récent, soit de le régénérer si l'utilisateur préfère garder un aperçu rapide.

---

### Phase 4 — Rédaction du document

Créer `docs/passation/YYYY-MM-DD_passation.md` avec la structure ci-dessous.
Utiliser les données collectées phases 1-3. **Ne pas inventer** : si une information
n'est pas vérifiable dans la session, écrire `[À VÉRIFIER]` plutôt qu'une valeur approximative.

```markdown
# Passation — [Nom du projet] — YYYY-MM-DD

> Généré le YYYY-MM-DD par /passation. Commit de référence : `git rev-parse --short HEAD`.

---

## 0. Résumé non-technique (2 minutes de lecture)

<!-- Pour un public non-technique ou toute personne qui découvre le projet.
     Zéro jargon non expliqué, zéro acronyme sans sa définition entre parenthèses.
     3-5 phrases : (1) à quoi sert le projet en une phrase, (2) où il en est
     concrètement (fonctionnel ? en test ? bloqué sur quoi ?), (3) ce qu'il faut
     retenir en priorité si on n'a que 30 secondes. -->

**Si tu ne connais pas Git, Docker, Kubernetes ou ArgoCD** : lis d'abord
`docs/GUIDE-DEBUTANT.md` (si présent dans le projet — chemin exact variable
selon l'organisation de `docs/`) — il explique tout ce vocabulaire depuis
zéro, une seule fois, sans jamais se périmer. Ce document-ci est un
instantané daté ; le guide débutant est la référence stable.

---

## 1. Contexte et objectif

<!-- Que fait ce projet ? Pour qui ? Quelle contrainte principale ? -->
<!-- Source : CLAUDE.md, README -->

---

## 2. Architecture

### Services

| Service | Port | Rôle | Venv/Env |
|---------|------|------|----------|
| ... | ... | ... | ... |

### Communication inter-services

<!-- Diagramme textuel : A → B via HTTP /v1/... -->
<!-- Règle absolue : zéro import Python direct entre services -->

### Stockage & données

<!-- Où sont les données, quel outil de versionning (DVC, S3...) -->
<!-- Chemins importants -->

---

## 3. État du déploiement (snapshot à la date de passation)

<!-- Une ligne par service découvert en Phase 1. Exemple de forme, à remplacer
     entièrement par les vrais services de CE projet : -->

| Service | Image en prod | État | Problème connu |
|---------|--------------|------|----------------|
| \<service-1\> | v??? | ✅ Healthy / ⚠️ Pending / 🔄 Deploying / \[À VÉRIFIER\] | — |
| \<service-2\> | v??? | ... | ... |

### Accès ArgoCD

<!-- URL ArgoCD, namespace K8s -->

### Secrets Factory configurés

<!-- Liste des secrets dans Factory UI (pas les valeurs !) -->

---

## 4. Ce qui a été fait

### Fonctionnalités implémentées

<!-- Par use case ou user story -->
<!-- Source : git log, backlog.yaml, CLAUDE.md -->

### Décisions d'architecture clés

<!-- Pourquoi ces choix — source : CLAUDE.md, commits -->
<!-- Ex : "microservices séparés car contrainte zéro-cloud" -->

### Historique des commits récents

<!-- git log --oneline -20 -->

---

## 5. Ce qui reste à faire

### Bloquant (à résoudre avant utilisation en prod)

<!-- P1 — bloquants réels avant utilisation en prod, propres à ce projet -->

<!-- Exemple de forme (contenu réel de ce champ pour illustrer le niveau de
     détail attendu) — remplacer par les vrais bloquants de CE projet : -->

| # | Problème | Service | Action requise | Contact |
|---|---------|---------|---------------|---------|
| 1 | \[À VÉRIFIER\] | \[À VÉRIFIER\] | \[À VÉRIFIER\] | \[À VÉRIFIER\] |

### Important (qualité, sécurité)

<!-- P2 — SCA CVE, MEDIUM SAST, dette technique -->

### Backlog sprint

<!-- P3 — US non implémentées, améliorations futures -->
<!-- Source : le fichier de backlog/suivi de sprint trouvé en Phase 3, si applicable -->

---

## 6. Pièges connus et solutions

<!-- Les problèmes rencontrés + leur fix — très important pour la passation -->
<!-- Source : CLAUDE.md, git commit messages, cette session -->

### Exemple de format (illustratif — un piège réel de CE projet doit remplacer ceci)

**Problème** : description courte du symptôme observé
**Symptôme** : message d'erreur exact ou comportement observé
**Fix** : ce qui a résolu le problème, assez précis pour être rejoué
**Commit** : hash du commit qui contient le fix, si applicable

---

## 7. Guide reprise de zéro (< 30 min)

<!-- Toutes les commandes ci-dessous sont des EXEMPLES de forme. Remplacer par
     les vraies cibles Makefile (ou npm scripts, etc.) de CE projet — lues en
     Phase 1/2, jamais supposées. -->

### Prérequis

```bash
# Cloner le repo
git clone <url-repo>
cd <nom-repo>

# Variables d'env
cp .env.example .env
# Éditer .env avec les valeurs locales

# Données (si le projet utilise DVC ou équivalent — sinon supprimer ce bloc)
make dvc-pull    # ou l'équivalent réel du projet

# Enregistrer les ports proxy si le projet en a besoin (workbench interne,
# tunnel, etc. — sinon supprimer ce bloc)
make proxy-all
```

### Lancer en dev local

```bash
# Remplacer par les vraies cibles `make run-*` (ou équivalent) du projet
make run-<service>
```

### Vérifier la qualité avant de commiter

```bash
# Remplacer par les vraies cibles qualité du projet et leurs seuils réels
make lint    # seuil réel du projet
make test    # seuil de coverage réel du projet
```

### Déclencher un déploiement

```bash
# Remplacer par le vrai déclencheur du projet (push sur quelle branche,
# vers quel environnement — lu dans le CI/CD trouvé en Phase 1)
git push origin main
```

---

## 8. Variables d'environnement complètes

<!-- Une ligne par variable réellement trouvée dans .env.example (Phase 1) —
     ne jamais copier les exemples ci-dessous tels quels, ce sont des
     illustrations de forme : -->

| Variable | Service | Description | Exemple |
|----------|---------|-------------|---------|
| \<VAR_1\> | \<service concerné\> | \[À VÉRIFIER\] | \[À VÉRIFIER\] |

<!-- Compléter avec toutes les vars du .env.example réel -->

---

## 9. Contacts et ressources

<!-- Une ligne par contact réel trouvé dans CLAUDE.md, README, ou demandé à
     l'utilisateur — ne jamais copier les exemples ci-dessous tels quels : -->

| Besoin | Contact | Lien |
|--------|---------|------|
| Support plateforme/infra | \[À VÉRIFIER\] | \[À VÉRIFIER\] |
| Sécurité / scan de code | \[À VÉRIFIER\] | \[À VÉRIFIER\] |
| Licence open-source (si applicable) | \[À VÉRIFIER\] | \[À VÉRIFIER\] |

<!-- Remplacer par les contacts réels du projet -->

---

## 10. Standards et références

<!-- Liens vers la doc interne -->

- `docs/GUIDE-DEBUTANT.md` — Git/Docker/K8s/ArgoCD expliqués depuis zéro + glossaire
  complet + section Makefile/scripts autonomes (si présent — voir Phase 2, point 9)
- Standards internes de l'organisation, s'ils existent (chercher un dossier de
  standards extraits, un script de régénération, ou un PDF source — pattern déjà
  observé sur plusieurs projets clients : `docs/<org>-standards/` généré par un
  script d'extraction depuis un PDF source dans `docs/*.pdf`, mais adapter au
  projet réel). Si un PDF source existe, le citer nommément en
  plus du dossier extrait — c'est la référence originale si le texte extrait
  manque de contexte (mise en page, schémas)
- `docs/session-*.md` (si présents) — comptes-rendus de session historiques. Ne pas
  se contenter de dire "voir docs/" : lister le nombre de fichiers et la plage de
  dates trouvée (`ls docs/session-*.md`), c'est souvent la source la plus riche sur
  le "pourquoi" d'une décision technique et elle est facile à oublier de citer
- `CLAUDE.md` (ou équivalent) — Règles projet complètes pour l'agent IA utilisé

---

*Document généré par `/passation` — à mettre à jour à chaque jalon majeur.*
```

---

## Ce que ce skill ne fait PAS

- Il n'applique aucun correctif
- Il ne commit pas le document (l'utilisateur décide)
- Il ne contacte pas le support à la place de l'humain
- Il ne modifie jamais le dashboard (ni ne crée sa page passation) sans validation
  explicite — la Phase 3.7 détecte et signale, elle n'agit pas seule
- Il ne corrige jamais un finding de scan sécurité en silence — la Phase 3.5
  vérifie et classe (réel / faux positif / risque accepté), elle ne touche au
  code qu'après validation explicite de l'utilisateur
- Il n'envoie jamais de mail à la place de l'utilisateur — la Phase 3.6 rédige
  au maximum, jamais n'envoie

## Anti-patterns à éviter

- Écrire une valeur approximative plutôt que `[À VÉRIFIER]`
- Omettre les pièges connus (la section 6 est critique pour la passation)
- Générer sans avoir lu CLAUDE.md et les manifests K8s
- Confondre un dossier de tooling annexe (ex. un framework vendored) avec le produit —
  si `CLAUDE.md` a une section "Structure du repo" ou équivalent, la relire avant de
  décrire l'architecture. Ne jamais classer un dossier "produit" ou "hors scope" sur la
  seule base de son nom — vérifier ses références réelles dans le code
  (`grep`/`git ls-files` fait foi, pas l'intuition)
- Régénérer ou dupliquer le contenu de `docs/GUIDE-DEBUTANT.md` dans le document de
  passation — la Section 0 pointe dessus, elle ne le remplace pas
- Classer un finding de scan sécurité (SCA/SAST/Legal) sur la seule base de son
  nom ou de sa sévérité affichée — toujours vérifier le code réel, la version
  PyPI/npm/etc. disponible, et la policy de l'organisation avant de conclure
  quoi que ce soit (voir Phase 3.5)
- Hardcoder un nom de service, un chemin de déploiement ou une plage de ports
  dans les commandes Bash de ce skill — toujours découvrir dynamiquement
  (Phase 1). Ce skill doit rester copiable tel quel sur un projet totalement
  différent sans aucune adaptation manuelle de son contenu

## Voir aussi

- `/friday` — audit hebdomadaire qualité/sécurité
- `/monday` — plan de semaine depuis le dernier audit
- `docs/GUIDE-DEBUTANT.md` — Git/Docker/K8s/ArgoCD + glossaire, pour public non-technique
  ou nouvel arrivant total débutant (contenu stable, à créer une fois puis maintenir
  seulement si un concept fondamental change)
- `docs/passation/` — historique des passations précédentes
- `scripts/generate_repo_inventory.py` — génère un inventaire markdown de tout
  le repo avec des cases à cocher (utile/pas utile), pour un tri manuel avant
  nettoyage. Complémentaire à `/passation` : la passation dit où en est le
  projet, l'inventaire dit ce qui traîne. Script générique, copiable tel quel
  sur n'importe quel projet (aucun nom de dossier propre à ce repo en dur).
