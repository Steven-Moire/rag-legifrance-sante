# /solid-fix — Corrige les violations SOLID une par une

Lit `tmp/audit_violations.txt`, prend la première violation non corrigée
(status `[ ] à corriger`), la résout, puis met à jour le fichier.

## Ce que tu dois faire

1. Lis `tmp/audit_violations.txt`.

2. Trouve la première ligne `status  : [ ] à corriger`.

3. Identifie le type de violation et applique le fix approprié :

### SINGLETON_OUTSIDE_MAIN
Le fichier importe `paths_helper`, `auth_browser_service` ou tout autre singleton
directement. Fix :
- Ajoute `_State` + `configure()` dans le module cible
- Supprime l'import du singleton
- Remplace les usages par `_State.x`
- Note dans le rapport que `main.py` devra appeler `configure_<module>(...)` avec
  la valeur depuis `AppConfig`

### CONFIGURE_MULTI_IMPORT
Un module `configure()` est importé par plusieurs fichiers. Fix :
- Garde l'import uniquement dans `main.py`
- Pour chaque autre importeur : ajoute `_State` + `configure()` dans ce module,
  supprime l'import direct, et le fait recevoir la valeur via son propre `configure()`

### CROSS_SERVICE_IMPORT
Import Python d'un autre service. Fix :
- Identifie le endpoint HTTP correspondant dans le service cible
- Remplace l'import Python par un appel `httpx.post/get` via le client HTTP existant
- Si le client HTTP n'existe pas, propose de le créer

4. Après chaque fix :
   - Marque la violation comme `[x] corrigé` dans `tmp/audit_violations.txt`
   - Vérifie que le service démarre toujours (`python -c "import <module>"`)
   - Affiche le résumé : `Violation [N] corrigée — X restantes`

5. Propose de relancer `/solid-fix` pour la violation suivante.

## Règle importante

Ne corrige qu'**une seule violation par invocation**.
Après chaque fix, demande confirmation avant de continuer.
