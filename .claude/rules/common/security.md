# Security Guidelines

## Mandatory Security Checks

Before ANY commit:
- [ ] No hardcoded secrets (API keys, passwords, tokens)
- [ ] All user inputs validated
- [ ] SQL injection prevention (parameterized queries)
- [ ] XSS prevention (sanitized HTML)
- [ ] CSRF protection enabled
- [ ] Authentication/authorization verified
- [ ] Rate limiting on all endpoints
- [ ] Error messages don't leak sensitive data

## Secret Management

- NEVER hardcode secrets in source code
- ALWAYS use environment variables or a secret manager
- Validate that required secrets are present at startup
- Rotate any secrets that may have been exposed

## Security Response Protocol

If security issue found:
1. STOP immediately
2. Use **security-reviewer** agent
3. Fix CRITICAL issues before continuing
4. Rotate any exposed secrets
5. Review entire codebase for similar issues

## Résidus client / anti-fuite entre projets

atlas est cloné et réutilisé d'un client/projet à l'autre. Un nom de client,
de dataset, ou de projet interne codé en dur dans `scripts/` ou `templates/`
fuit vers l'engagement suivant à chaque clone — ce n'est pas hypothétique :
le nom d'un dataset client a été committé et poussé sur
`origin/main` dans `scripts/log_dataset_mlflow.py`, alors qu'un chantier de
sanitisation dédié venait tout juste de se terminer sur ce repo.

**Règle** : aucune valeur identifiant un client/projet/dataset précis ne doit
apparaître en dur dans `scripts/` ou `templates/` — toujours via variable
d'environnement (`os.getenv("DATASET_NAME", "example-dataset")`) ou valeur
générique explicite (`example-*`, `your-project-name`).

**Garde-fou automatique** : le hook `.claude/hooks/client-residue-guard.js`
(PreToolUse sur `Bash` et `PowerShell`) diffe le contenu de tout
`git commit`/`git push` (y compris `commit -a`, `git -C <dir>`, commandes
chaînées) contre deux listes de termes confidentiels, et **bloque** (exit 2)
en cas de correspondance :

- `~/.claude/known-sensitive-terms.json` — **tous les clients passés**, sur la
  machine, jamais dans un repo. Ajouter les termes de chaque nouvel
  engagement, ne jamais en retirer (le filtre s'élargit, il ne rétrécit jamais).
- `.claude/known-sensitive-terms.json` — les termes du **projet en cours**
  seulement ; **vide dans atlas**. Ce n'est pas une liste d'interdits
  supplémentaires : un ancien client va dans la liste globale, jamais ici.

Les termes appliqués dépendent de la zone du diff :

| Zone | Termes |
|---|---|
| Code, docs, tout le reste | globale ∪ projet |
| Contexte : `.claude/`, tout `CLAUDE.md` (racine et imbriqués) | globale − projet |
| `.claude/known-sensitive-terms.json` | aucun (c'est la liste) |

Le projet en cours peut donc se nommer dans son contexte Claude (section
« Projet » du `CLAUDE.md`), mais pas un client passé. Un client de retour
sur un nouveau projet : le déclarer dans la liste projet le réautorise dans
le contexte, sans toucher à la liste globale.

Quand il bloque, le hook n'affiche **jamais le terme** (sa sortie atterrit
dans la conversation) : seulement sa liste, son index et le fichier en cause.

Pourquoi la zone contexte (2026-10-17) : `.claude/` et `CLAUDE.md` étaient
exclus en bloc du diff, et un `CLAUDE.md` nommant des clients passés a été
committé dans un autre repo issu d'atlas sans que le hook le voie.

Pourquoi deux listes (2026-10-14) : la liste des clients commitée dans atlas
partait dans chaque clone, donc chez le client suivant — le garde-fou
anti-fuite était lui-même une fuite (le hook exclut cette liste de son diff,
il ne pouvait pas la voir). Pour la même raison, un projet démarré depuis
atlas repart d'un **historique git neuf** (`/start-project`, étape 5) : vider
la liste ne retire pas les anciens commits qui la contiennent.

Le hook vit exclusivement sous `.claude/` (jamais dans `scripts/` ni
`templates/`) précisément parce qu'il doit survivre au clonage d'atlas vers
un nouveau projet. Ne pas
committer les vraies valeurs à distinguer dans un manifeste de sanitisation
séparé (`scripts/sanitize_manifests/`) : ce mécanisme-là gère des secrets
génériques via regex, pas les identifiants de projet en clair.
