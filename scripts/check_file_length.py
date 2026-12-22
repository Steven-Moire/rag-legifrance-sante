#!/usr/bin/env python3
"""Garde-fou CI pour les limites de lignes par type de fichier Python.

Fait respecter mécaniquement les limites définies dans
`.claude/rules/common/coding-style.md` § "Python — limites par type de
fichier" (`*_router.py` ≤300, `*_service.py` ≤200, `*_utils.py`/`*_helpers.py`
≤200, `test_*.py` ≤500, `main.py` ≤50 — `*_constants.py`/`*_config.py` sans
limite). Ajouté suite à l'audit du 2026-09-15 (item 2.6) après plusieurs
dépassements de `main.py` corrigés à la main dans `templates/*` — sans ce
script, une régression repasserait inaperçue.

La marge de 10% documentée dans coding-style.md ("un fichier jusqu'à 10%
au-dessus de sa limite ne force pas un split en soi, si justifié") n'est pas
automatisable (elle dépend de la cohérence du fichier, pas juste du nombre de
lignes) — ce script la traduit en distinction WARN/FAIL : un dépassement dans
la marge est un WARN (n'échoue pas le job), un dépassement au-delà est un FAIL.

Usage :
    python scripts/check_file_length.py
    python scripts/check_file_length.py templates/microservice
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Limite en lignes par suffixe/nom ; la marge 10 % (WARN) est calculée à part.
# Les fichiers sans limite (*_config.py, *_constants.py) n'apparaissent pas ici.
_LIMITS: dict[str, int] = {
    "_router.py": 300,
    "_service.py": 200,
    "_utils.py": 200,
    "_helpers.py": 200,
    "test_*.py": 500,  # préfixe, traité à part
    "main.py": 50,  # nom exact, traité à part
}

_EXCLUDED_DIR_PARTS = {".venv", "__pycache__", "venv", "node_modules"}


def _margin(limit: int) -> int:
    """Marge de 10% documentée dans coding-style.md, arrondie à l'entier inférieur."""
    return int(limit * 1.10)


def _limit_for(filename: str) -> int | None:
    """Retourne la limite applicable à ce nom de fichier, ou None si aucune règle."""
    if filename == "main.py":
        return _LIMITS["main.py"]
    if filename.startswith("test_"):
        return _LIMITS["test_*.py"]
    for suffix in ("_router.py", "_service.py", "_utils.py", "_helpers.py"):
        if filename.endswith(suffix):
            return _LIMITS[suffix]
    return None


def _count_lines(path: Path) -> int:
    """Compte les lignes d'un fichier texte, tolérant à l'encodage."""
    return len(path.read_text(encoding="utf-8", errors="ignore").splitlines())


def _iter_python_files(root: Path) -> list[Path]:
    """Liste les .py sous root, hors environnements virtuels et caches."""
    return [
        p
        for p in root.rglob("*.py")
        if not _EXCLUDED_DIR_PARTS.intersection(p.parts)
    ]


def check_file_lengths(root: Path) -> tuple[list[dict], list[dict]]:
    """Retourne (warnings, failures) pour tous les .py sous root."""
    warnings: list[dict] = []
    failures: list[dict] = []

    for path in _iter_python_files(root):
        limit = _limit_for(path.name)
        if limit is None:
            continue

        count = _count_lines(path)
        if count <= limit:
            continue

        entry = {"path": path, "count": count, "limit": limit}
        if count <= _margin(limit):
            warnings.append(entry)
        else:
            failures.append(entry)

    return warnings, failures


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _render(warnings: list[dict], failures: list[dict]) -> str:
    lines = [
        "═" * 72,
        "LIMITES DE LIGNES PAR TYPE DE FICHIER (coding-style.md)",
        "═" * 72,
        "",
    ]

    if not warnings and not failures:
        lines.append("✅ Aucun dépassement détecté.")
        return "\n".join(lines)

    if failures:
        lines.append("🔴 FAIL — dépassement au-delà de la marge de 10% :")
        for f in sorted(failures, key=lambda e: _rel(e["path"])):
            lines.append(f"  {_rel(f['path'])} — {f['count']}L (limite {f['limit']}L)")
        lines.append("")

    if warnings:
        lines.append("🟡 WARN — dans la marge de 10%, split à juger au cas par cas :")
        for w in sorted(warnings, key=lambda e: _rel(e["path"])):
            lines.append(f"  {_rel(w['path'])} — {w['count']}L (limite {w['limit']}L)")
        lines.append("")

    lines.append("═" * 72)
    return "\n".join(lines)


def _make_stdout_emoji_safe() -> None:
    """Force l'UTF-8 sur stdout/stderr — une console Windows en cp1252 (défaut hors
    UTF-8) ne sait pas encoder les emoji du rapport.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    """Point d'entrée CLI."""
    _make_stdout_emoji_safe()
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "templates"

    warnings, failures = check_file_lengths(target)
    print(_render(warnings, failures))

    sys.exit(0 if not failures else 1)


if __name__ == "__main__":
    main()
