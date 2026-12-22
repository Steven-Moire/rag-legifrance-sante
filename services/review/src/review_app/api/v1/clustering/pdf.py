"""Clustering PDF — génère le rapport liste clusters + image de projection 2D."""

import base64
import io
import os
from datetime import UTC, datetime

from fpdf import FPDF

from review_app.api.v1.pdf_text_utils import safe_latin1 as _safe_latin1

_APP_TITLE = os.getenv("APP_TITLE", "Review App")


def _decode_base64_image(data: str) -> bytes | None:
    """Décode une image base64 (data URL ou base64 brut) — None si vide/invalide."""
    if not data:
        return None
    raw = data.split(",", 1)[1] if data.startswith("data:") else data
    try:
        return base64.b64decode(raw)
    except (ValueError, TypeError):
        return None


def _pdf_header(pdf: FPDF, now: str) -> None:
    """Écrit l'en-tête du PDF."""
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, f"{_APP_TITLE} - Clustering thematique", ln=True, align="C")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Export : {now}", ln=True, align="C")
    pdf.ln(4)


def _pdf_summary(pdf: FPDF, meta: dict) -> None:
    """Écrit le résumé KPI dans le PDF."""
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Resume", ln=True)
    pdf.set_font("Helvetica", "", 9)
    lines = [
        f"Clusters : {meta.get('n_clusters', 0)}",
        f"Docs bruit : {meta.get('n_noise', 0)}",
        f"Docs classes : {meta.get('doc_count', 0) - meta.get('n_noise', 0)}",
        f"Dernier run : {_safe_latin1(str(meta.get('built_at', '') or '-'))}",
    ]
    for line in lines:
        pdf.cell(0, 6, line, ln=True)
    pdf.ln(3)


def _pdf_cluster_docs(pdf: FPDF, docs: list[str]) -> None:
    """Sous-liste indentée des documents d'un cluster."""
    pdf.set_font("Helvetica", "", 7.5)
    for doc in docs:
        pdf.set_x(pdf.l_margin + 8)
        pdf.multi_cell(0, 4.3, f"- {_safe_latin1(str(doc), 90)}")


def _pdf_cluster_list(pdf: FPDF, clusters: list[dict]) -> None:
    """Liste à puces des clusters — label + docs + cohérence, puis sous-liste des fichiers."""
    for c in sorted(clusters, key=lambda c: c.get("doc_count", 0), reverse=True):
        coh_pct = round((c.get("coherence_score") or 0) * 100)
        label = _safe_latin1(str(c.get("label", "")), 90)
        pdf.set_font("Helvetica", "B", 9)
        pdf.multi_cell(0, 5.5, f"- {label} ({c.get('doc_count', 0)} docs, coherence {coh_pct}%)")
        _pdf_cluster_docs(pdf, c.get("docs") or [])
        pdf.ln(1.5)


def _pdf_noise_section(pdf: FPDF, noise_docs: list[str]) -> None:
    """Section bruit — une ligne par doc, non classé dans un cluster."""
    if not noise_docs:
        return
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 7, f"Bruit - {len(noise_docs)} document(s) non classe(s)", ln=True)
    pdf.set_font("Helvetica", "", 7.5)
    for doc in sorted(noise_docs):
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, 4.3, f"- {_safe_latin1(str(doc), 90)}")
    pdf.ln(3)


def _pdf_projection_image(pdf: FPDF, image_bytes: bytes | None) -> None:
    """Ajoute une page avec l'image de projection 2D — placeholder si absente/illisible."""
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Visualisation 2D", ln=True)
    if not image_bytes:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "Image non disponible.", ln=True)
        return
    try:
        pdf.image(io.BytesIO(image_bytes), x=10, h=170)
    except (RuntimeError, ValueError):
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "Image illisible - export ignore.", ln=True)


def build_clustering_pdf(payload: dict) -> bytes:
    """Construit le PDF combiné (tableau clusters + image de projection) et retourne les bytes."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_margins(10, 10, 10)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    _pdf_header(pdf, now)
    _pdf_summary(pdf, payload)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Groupes thematiques", ln=True)
    _pdf_cluster_list(pdf, payload.get("clusters") or [])
    _pdf_noise_section(pdf, payload.get("noise_docs") or [])

    image_bytes = _decode_base64_image(payload.get("image_base64") or "")
    _pdf_projection_image(pdf, image_bytes)

    return bytes(pdf.output())
