# /solid-audit — Audit des violations SOLID

Lance l'audit de tous les microservices pour détecter les violations du principe
"un module partagé = un seul importeur".

## Ce que tu dois faire

1. Exécute le script d'audit :
   ```
   python scripts/audit_solid.py
   ```

2. Lis le rapport généré dans `tmp/audit_violations.txt`.

3. Présente un résumé structuré :
   - Nombre total de violations par type
   - Les 3 violations les plus critiques à corriger en priorité
   - Estimation de l'effort pour chaque type

4. Propose à l'utilisateur de lancer `/solid-fix` pour corriger une par une.

## Types de violations

- **SINGLETON_OUTSIDE_MAIN** : un module avec `configure()` ou `_State` importé
  hors de `main.py`. Chaque chemin direct = couplage fort.
- **CONFIGURE_MULTI_IMPORT** : un module `configure()` importé par plusieurs fichiers.
  Seul `main.py` doit l'importer.
- **CROSS_SERVICE_IMPORT** : import Python d'un autre microservice.
  Tout doit passer par HTTP (httpx).

## Rappel du principe

> Un `.py` partagé n'est importé qu'une fois — dans `main.py`.
> Les couches inférieures reçoivent les valeurs via configure(), jamais par import direct.
