"""Verrou de fichier inter-processus pour les cycles read-modify-write JSON.

Fonction pure et sans état — importée directement par
recommendations/io_service.py et audit/io.py (edge=2), même exception à R12
que pdf_text_utils.py (voir sa docstring) : couche foundationnelle au sens de
R4, pas une primitive à injecter via DI depuis un composer.

Pourquoi un verrou fichier et pas seulement un threading.Lock : un Lock en
mémoire ne protège que les requêtes concurrentes dans le même process Python
— si uvicorn tourne avec plusieurs workers (processus séparés), un Lock
in-process ne voit rien. Un verrou au niveau OS sur un fichier `<path>.lock`
dédié protège contre toute écriture concurrente tant que les fichiers JSON
partagent le même filesystem (vrai en single-replica, seul cas couvert
aujourd'hui — plusieurs pods partageant un volume nécessiteraient une vraie
base de données, cf. décision "Persistance review-app" du CLAUDE.md racine).

Pourquoi le verrou OS seul ne suffit pas sur Windows : les handlers FastAPI
synchrones (`def ...` sans `async`) tournent dans le threadpool de Starlette
— la vraie contention se produit donc entre threads du même process, pas
seulement entre processus. `msvcrt.locking()` détecte ce cas et lève
`OSError: Resource deadlock avoided` au lieu de bloquer (constaté en test :
20 threads concurrents sur le même fichier plantent immédiatement sans le
threading.Lock ci-dessous). `fcntl.flock` sur Unix n'a pas ce problème (verrou
par descripteur de fichier ouvert, bloque correctement même intra-process),
mais le threading.Lock reste inoffensif à ajouter des deux côtés — sérialise
ce qui doit l'être de toute façon.
"""

import contextlib
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import IO

# sys.platform (pas os.name) : mypy élague la branche de l'autre plateforme,
# donc pas de faux positifs sur les stubs msvcrt/fcntl, sans type: ignore.
if sys.platform == "win32":
    import msvcrt

    def _lock(fh: IO[str]) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)

    def _unlock(fh: IO[str]) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(fh: IO[str]) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)

    def _unlock(fh: IO[str]) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


_thread_locks_guard = threading.Lock()
_thread_locks: dict[str, threading.Lock] = {}


def _get_thread_lock(key: str) -> threading.Lock:
    """Retourne le threading.Lock associé à `key`, le crée si absent."""
    with _thread_locks_guard:
        if key not in _thread_locks:
            _thread_locks[key] = threading.Lock()
        return _thread_locks[key]


@contextlib.contextmanager
def json_file_lock(path: Path) -> Iterator[None]:
    """Verrou exclusif pour un cycle read-modify-write sur `path` — intra- et inter-processus.

    Porte sur un fichier `<path>.lock` dédié — jamais sur `path` lui-même,
    pour ne pas interférer avec sa lecture/écriture normale. Bloquant : un
    appelant concurrent attend la libération plutôt que d'échouer.
    """
    lock_path = path.parent / (path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _get_thread_lock(str(lock_path))
    with thread_lock, open(lock_path, "a+", encoding="utf-8") as fh:
        _lock(fh)
        try:
            yield
        finally:
            _unlock(fh)
