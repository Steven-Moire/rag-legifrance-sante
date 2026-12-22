"""Audit IO — primitives de persistance et métriques de stockage.

Le détail du stockage par répertoire se configure via STORAGE_BREAKDOWN_DIRS
("label1:/chemin1,label2:/chemin2") — aucun chemin en dur.
"""

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from review_app.api.v1.json_lock_utils import json_file_lock

_STORAGE_ROOT = Path(os.getenv("STORAGE_ROOT", "."))


def _parse_breakdown_dirs(raw: str) -> dict[str, Path]:
    """Parse STORAGE_BREAKDOWN_DIRS="label1:/path1,label2:/path2" en dict label->Path."""
    result: dict[str, Path] = {}
    for part in raw.split(","):
        if ":" not in part:
            continue
        label, _, path = part.partition(":")
        label, path = label.strip(), path.strip()
        if label and path:
            result[label] = Path(path)
    return result


_BREAKDOWN_DIRS = _parse_breakdown_dirs(os.getenv("STORAGE_BREAKDOWN_DIRS", ""))


def _folder_size_mb(path: Path) -> float:
    """Retourne la taille d'un dossier en MB, 0 si absent."""
    if not path.exists():
        return 0.0
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return round(total / (1024 * 1024), 1)


def _archived_path(audit_path: Path) -> Path:
    """Déduit le chemin du fichier d'archive depuis le chemin d'audit actif."""
    return audit_path.parent / "audit_trail_archived.json"


def _load_json_list(path: Path) -> list[dict]:
    """Charge une liste JSON depuis un fichier — retourne [] si absent ou invalide."""
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _save_json_list(path: Path, data: list[dict]) -> None:
    """Sauvegarde une liste JSON en UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def archive_pair(item_id: str, audit_path: Path, archived_by: str = "admin") -> dict:
    """Déplace toutes les entrées d'un item vers audit_trail_archived.json.

    Les entrées ne sont jamais supprimées — toujours récupérables (soft-delete).
    Verrouillé sur audit_path (même verrou que append_audit dans
    recommendations/io_service.py, dérivé du chemin du fichier — les deux
    modules se sérialisent correctement entre eux même s'ils importent
    json_file_lock indépendamment) : sans ça, deux archivages concurrents (ou
    un archivage concurrent d'une décision) peuvent s'écraser silencieusement.
    """
    archived_p = _archived_path(audit_path)
    now = datetime.now(UTC).isoformat()

    with json_file_lock(audit_path):
        all_entries = _load_json_list(audit_path)
        item_entries = [e for e in all_entries if e.get("item_id") == item_id]
        remaining = [e for e in all_entries if e.get("item_id") != item_id]

        if not item_entries:
            return {"success": False, "error": f"Item {item_id} introuvable dans l'audit actif"}

        archived = _load_json_list(archived_p)
        for entry in item_entries:
            e2 = dict(entry)
            e2["_archived_at"] = now
            e2["_archived_by"] = archived_by
            archived.append(e2)

        _save_json_list(audit_path, remaining)
        _save_json_list(archived_p, archived)
    return {"success": True, "item_id": item_id, "archived_count": len(item_entries)}


def get_archived_count(audit_path: Path) -> int:
    """Retourne le nombre d'items uniques archivés."""
    entries = _load_json_list(_archived_path(audit_path))
    return len({e.get("item_id") for e in entries if e.get("item_id")})


def get_storage_metrics(audit_path: Path | None = None) -> dict:
    """Retourne les métriques de stockage de STORAGE_ROOT + breakdown configurable."""
    try:
        total, used, _ = shutil.disk_usage(str(_STORAGE_ROOT))
    except OSError:
        total, used = 1, 0

    total_gb = round(total / (1024**3), 1)
    used_gb = round(used / (1024**3), 1)
    usage_pct = round(used / total * 100, 1) if total else 0.0

    if usage_pct < 60:
        color = "green"
    elif usage_pct < 80:
        color = "orange"
    else:
        color = "red"

    detail = {label: _folder_size_mb(path) for label, path in _BREAKDOWN_DIRS.items()}
    if audit_path:
        detail["audit_mb"] = _folder_size_mb(audit_path)

    return {
        "total_gb": total_gb,
        "used_gb": used_gb,
        "free_gb": round((total - used) / (1024**3), 1),
        "usage_pct": usage_pct,
        "color": color,
        "detail": detail,
    }
