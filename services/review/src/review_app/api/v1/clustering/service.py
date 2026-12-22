"""Clustering — logique de fetch depuis un embedding-service externe + construction CSV.

Illustre le pattern "plug and play" : review-app ne calcule aucun cluster
lui-même, il consomme le résultat d'un embedding-service générique via HTTP
(EMBEDDING_SERVICE_URL) — n'importe quel service qui répond au même contrat
JSON peut être branché ici sans changer une ligne de review-app.
"""

import base64
import csv
import io

import requests


def decode_base64_image(data: str) -> bytes | None:
    """Décode une image base64 (data URL ou base64 brut) — None si vide/invalide."""
    if not data:
        return None
    raw = data.split(",", 1)[1] if data.startswith("data:") else data
    try:
        return base64.b64decode(raw)
    except (ValueError, TypeError):
        return None


def fetch_cluster_result(http: requests.Session, embedding_service_url: str) -> dict | None:
    """Récupère le dernier résultat de clustering — None si indisponible ou service down."""
    try:
        resp = http.get(f"{embedding_service_url}/v1/clusters/result", timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException:
        return None
    return data if data.get("available") else None


def build_clusters_csv(data: dict) -> str:
    """Construit le CSV (une ligne par cluster + une ligne bruit) — encodé UTF-8 BOM pour Excel."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "label", "doc_count", "coherence_pct", "keywords", "docs"])
    for c in data.get("clusters") or []:
        writer.writerow(
            [
                c.get("id", ""),
                c.get("label", ""),
                c.get("doc_count", 0),
                round((c.get("coherence_score") or 0) * 100),
                "|".join(c.get("keywords") or []),
                "|".join(c.get("docs") or []),
            ]
        )
    noise = data.get("noise") or []
    if noise:
        writer.writerow(["noise", "Bruit", len(noise), "", "", "|".join(noise)])
    return "﻿" + buf.getvalue()
