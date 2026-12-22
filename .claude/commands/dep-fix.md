# /dep-fix — Corrige les violations de dépendances une par une

Lit `tmp/audit_deps.txt`, prend la première violation non corrigée,
l'analyse, la corrige, puis met à jour le fichier.

## Ce que tu dois faire

1. Lis `tmp/audit_deps.txt`.

2. Trouve la première violation marquée `status  : [ ] à corriger`
   en commençant par les **CYCLES** (bloquants), puis **CASCADE RISK avec état**,
   puis **CASCADE RISK pur**, enfin **CODE MORT**.

3. Pour chaque violation, applique le bon fix selon son type :

### CASCADE RISK — module avec `_State` ou `configure()`
Le module a du state et est importé par plusieurs fichiers. Fix :
- Vérifie que le module a déjà le pattern `_State` + `configure()`
- Si non : ajoute `_State` + `configure(some_value: ...) → None` dans le module
- Pour chaque importeur hors main.py : supprime l'import direct, ajoute `_State` + `configure()` dans ce module
- Dans `main.py` : ajoute l'import + l'appel `configure_<module>(valeur_depuis_AppConfig)`
- Règle : après le fix, ce module ne doit plus être importé que depuis `main.py`

### CASCADE RISK — module pur (🟡 constantes / dataclass)
Le module n'a pas de state mutable. Deux sous-cas :
- **2–3 importeurs** dans le même layer (ex: routes/core) → acceptable, pas de fix nécessaire.
  Marque `[~] ignoré — module pur, couplage faible`
- **4+ importeurs ou layers différents** → risque réel. Même fix que ci-dessus mais
  la "valeur injectée" est la référence au module entier ou à la constante

### DEAD CODE
Un fichier n'est jamais importé. Deux cas :
- Lis le fichier. S'il contient `def `, `class `, des fonctions utilisables :
  cherche qui devrait l'importer. Propose le câblage dans le bon module.
- S'il est vide, obsolète, ou remplacé par un autre module :
  propose sa suppression (`git rm`) et explique pourquoi.

### CIRCULAR
Un cycle A → B → A existe. Fix :
- Identifie quelle interface est mutuellement dépendante
- Extrait cette interface dans un module tiers `<nom>_protocol.py` ou `<nom>_types.py`
- A et B importent le module tiers, plus l'un l'autre

4. Après chaque fix :
   - Marque la violation `[x] corrigé` dans `tmp/audit_deps.txt`
   - Vérifie la syntaxe du module modifié : `python -c "import ast; ast.parse(open('<fichier>').read())"`
   - Affiche : `Violation [N] corrigée — X restantes`

5. Propose de relancer `/dep-fix` pour la violation suivante.

## Règle absolue

Ne corrige qu'**une seule violation par invocation**.
Demande confirmation avant de passer à la suivante.

## Ordre de priorité

1. 🔴 CYCLES (crash potentiel au démarrage)
2. 🔴 CASCADE singletons avec 5+ importeurs
3. 🔴 CASCADE singletons avec 2–4 importeurs
4. 🟡 CASCADE modules purs avec 4+ importeurs
5. 🟡 DEAD CODE (dette technique)
6. 🟡 CASCADE modules purs avec 2–3 importeurs dans le même layer → souvent ignoré
