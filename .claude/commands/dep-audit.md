# /dep-audit — Audit des dépendances inter-modules

Détecte les violations d'architecture qui créent des risques de cascade :
modules importés plusieurs fois, code mort, et cycles d'import.

## Ce que tu dois faire

1. Exécute le script d'audit :
   ```
   python scripts/audit_deps.py
   ```
   Pour un seul service : `python scripts/audit_deps.py --service orchestrator`

2. Lis le rapport généré dans `tmp/audit_deps.txt`.

3. Présente un résumé structuré par service :
   - **CASCADE RISK** : liste des modules importés 2+ fois avec le nombre d'importeurs
   - **CODE MORT** : fichiers jamais importés (potentiellement supprimables)
   - **CYCLES** : cycles d'import détectés (critique — peut crasher au démarrage)

4. Pour chaque CASCADE RISK, indique :
   - Quels fichiers importent ce module
   - Quel est le fix recommandé (centraliser dans main.py + configure())
   - Si c'est un module pur (constantes/dataclass → 🟡 moins urgent) ou avec état (→ 🔴 prioritaire)

5. Propose les actions prioritaires dans cet ordre :
   - D'abord les **cycles** (bloquants)
   - Ensuite les **cascade avec état** (risque fort)
   - Enfin le **code mort** (dette technique)

## Types de violations

- **CASCADE_RISK** : un module importé par N≥2 fichiers autres que main.py.
  Si ce module change, tous ses importeurs peuvent casser.
  Fix : centraliser l'import dans main.py et injecter la valeur via `configure()`.

- **DEAD_CODE** : un fichier `.py` qui n'est importé par aucun autre module.
  Soit c'est du code supprimable, soit il manque un import quelque part.

- **CIRCULAR** : A importe B qui importe A.
  Python peut gérer certains cycles mais ils sont fragiles et masquent des problèmes de design.
  Fix : extraire l'interface commune dans un module sans dépendance.

## Rappel du principe CLAUDE.md §3.1

> Un `.py` partagé n'est importé qu'une fois — depuis `main.py`.
> Les couches inférieures reçoivent les valeurs via `configure()`, jamais par import direct.
