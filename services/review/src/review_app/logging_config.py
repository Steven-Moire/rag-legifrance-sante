"""Logging JSON structuré — une ligne JSON par log, prête pour tout agrégateur
(Loki/ELK/CloudWatch) sans configuration côté infra. Zéro dépendance nouvelle,
`logging` standard + un formatter maison.
"""

from __future__ import annotations

import json
import logging
import os
import sys


class JsonFormatter(logging.Formatter):
    """Sérialise chaque LogRecord en une ligne JSON (timestamp, niveau, logger, message)."""

    def format(self, record: logging.LogRecord) -> str:
        """Retourne le record sous forme de chaîne JSON (une ligne)."""
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(service_name: str) -> None:
    """Configure le logger racine en JSON structuré. Niveau via LOG_LEVEL (défaut INFO)."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    logging.getLogger(service_name).setLevel(root.level)
