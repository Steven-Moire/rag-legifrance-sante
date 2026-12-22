---
name: web-rules
description: Charge les règles frontend/web archivées (coding style, design quality, hooks, patterns, performance, security, testing) depuis docs/rules-ref/web/. À invoquer uniquement lors de travaux frontend dans ce projet.
origin: project
---

# /web-rules — Règles frontend à la demande

Les règles web ont été archivées hors du contexte automatique le 2026-09-15 :
atlas est un template Python backend, ces règles étaient chargées à chaque
session sans jamais servir. Ce skill les charge ponctuellement quand un
travail frontend/web est réellement en cours (ex. `templates/dashboard` a une
UI, ou un projet instancié depuis atlas ajoute un frontend).

## Quand invoquer

- Création ou modification de HTML/CSS/JS servi par un des templates (ex.
  `templates/dashboard/`, `ecc-browser/`)
- Travail sur une UI/UX, animation, design system web
- Revue de code frontend

## Règles chargées

Lire et appliquer le contenu des fichiers suivants :

```bash
cat docs/rules-ref/web/coding-style.md
cat docs/rules-ref/web/design-quality.md
cat docs/rules-ref/web/hooks.md
cat docs/rules-ref/web/patterns.md
cat docs/rules-ref/web/performance.md
cat docs/rules-ref/web/security.md
cat docs/rules-ref/web/testing.md
```

## Résumé des points clés

Une fois les fichiers lus, extraire et présenter :
1. Les conventions de style et d'organisation de fichiers frontend
2. Les exigences de design (anti-template, hiérarchie, palette, typographie)
3. Les hooks recommandés (format/lint/type-check post-édition)
4. Les règles de sécurité web (CSP, XSS, headers)
5. Les priorités de test (régression visuelle, accessibilité, perf, cross-browser)

Confirmer à l'utilisateur que les règles sont chargées avant de commencer le travail frontend.
