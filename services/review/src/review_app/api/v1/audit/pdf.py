"""Audit PDF — génération des exports PDF de l'audit trail."""

import hashlib
import os
from datetime import UTC, datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from review_app.api.v1.pdf_text_utils import safe_latin1 as _safe_latin1

_APP_TITLE = os.getenv("APP_TITLE", "Review App")


def _pdf_header(pdf: FPDF, title: str, period: str) -> None:
    """Écrit l'en-tête du PDF."""
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, f"{_APP_TITLE} - Audit Trail", ln=True, align="C")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, title, ln=True, align="C")
    pdf.cell(0, 6, period, ln=True, align="C")
    pdf.ln(4)


def _pdf_summary(pdf: FPDF, stats: dict) -> None:
    """Écrit le résumé exécutif dans le PDF."""
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Resume executif", ln=True)
    pdf.set_font("Helvetica", "", 9)
    lines = [
        f"Total validations : {stats.get('total_validations', 0)}",
        f"Acceptees : {stats.get('acceptees', 0)} ({stats.get('taux_acceptation', 0):.1f}%)",
        f"Refusees : {stats.get('refusees', 0)}",
        f"Validateurs : {stats.get('validateurs_count', 0)}",
        f"Taux changement d'avis : {stats.get('taux_changement_avis', 0) * 100:.1f}%",
        f"Retention : {stats.get('retention_years', 10)} ans",
    ]
    for line in lines:
        pdf.cell(0, 6, line, ln=True)
    pdf.ln(3)


def _pdf_table(pdf: FPDF, items: list[dict]) -> None:
    """Tableau compact — colonnes variables mesurées avec split_only=True.

    Layout A4 paysage, 277mm utiles (297 - 2x10mm) :
    25+28+18+22+34 = 127mm fixe + 60mm comm humain + 90mm comm IA = 277mm
    """
    line_h = 4.5
    w_comm = 60
    w_just = 90
    padding = 1.0

    pdf.set_font("Helvetica", "B", 7)
    for label, w in [
        ("Item ID", 25),
        ("Validateur", 28),
        ("Action", 18),
        ("Reco modele", 22),
        ("Timestamp", 34),
        ("Commentaire humain", w_comm),
        ("Commentaire IA", w_just),
    ]:
        pdf.cell(w, 6, label, border=1)
    pdf.ln()

    pdf.set_font("Helvetica", "", 6)
    for item in items:
        ts = item.get("timestamp", "")[:16]
        reco = _safe_latin1(str(item.get("action_llm", "") or ""), 12)
        comment = _safe_latin1(str(item.get("commentaire", "") or ""), 500)
        justif = str(item.get("justification_llm", "") or "")
        comm_ia = _safe_latin1(justif, 500)

        iw_comm = w_comm - padding
        iw_just = w_just - padding
        n_comm = len(pdf.multi_cell(iw_comm, line_h, comment, border=0, split_only=True) or [""])
        n_just = len(pdf.multi_cell(iw_just, line_h, comm_ia, border=0, split_only=True) or [""])
        row_h = max(5.0, max(n_comm, n_just) * line_h + 1.0)

        x0, y0 = pdf.get_x(), pdf.get_y()

        pdf.cell(25, row_h, _safe_latin1(str(item.get("item_id", ""))[:16]), border=1)
        pdf.cell(28, row_h, _safe_latin1(str(item.get("validateur", ""))[:22]), border=1)
        pdf.cell(18, row_h, _safe_latin1(str(item.get("statut_final", ""))), border=1)
        pdf.cell(22, row_h, reco, border=1)
        pdf.cell(34, row_h, ts, border=1)

        x_comm = pdf.get_x()
        pdf.rect(x_comm, y0, w_comm, row_h)
        pdf.set_xy(x_comm + 0.5, y0 + 0.5)
        pdf.multi_cell(iw_comm, line_h, comment, border=0, new_x=XPos.LEFT, new_y=YPos.NEXT)

        x_just = x_comm + w_comm
        pdf.rect(x_just, y0, w_just, row_h)
        pdf.set_xy(x_just + 0.5, y0 + 0.5)
        pdf.multi_cell(iw_just, line_h, comm_ia, border=0, new_x=XPos.LEFT, new_y=YPos.NEXT)

        pdf.set_xy(x0, y0 + row_h)


def _pdf_comment_item(pdf: FPDF, item: dict) -> None:
    """Rend les commentaires d'un item dans l'annexe PDF."""
    comment = str(item.get("commentaire", "") or "").strip()
    justif = str(item.get("justification_llm", "") or "").strip()
    if not comment and not justif:
        return
    pdf.set_font("Helvetica", "B", 9)
    item_label = _safe_latin1(
        f"Item {item.get('item_id', '')} - {item.get('statut_final', '')} "
        f"par {item.get('validateur', '')} le {item.get('timestamp', '')[:16]}"
    )
    pdf.cell(0, 6, item_label, ln=True)
    if comment:
        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(0, 4, "Commentaire humain :", ln=True)
        pdf.set_font("Helvetica", "", 7)
        pdf.multi_cell(
            0, 4.5, _safe_latin1(comment, 2000), border=0, new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )
    if justif:
        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(0, 4, "Commentaire IA :", ln=True)
        pdf.set_font("Helvetica", "", 7)
        pdf.multi_cell(
            0, 4.5, _safe_latin1(justif, 2000), border=0, new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )
    pdf.ln(3)
    pdf.set_draw_color(60, 60, 60)
    pdf.line(pdf.get_x(), pdf.get_y(), pdf.get_x() + 277, pdf.get_y())
    pdf.ln(3)


def _pdf_comments_annexe(pdf: FPDF, items: list[dict]) -> None:
    """Annexe sur nouvelle page — commentaires complets par item."""
    has_comments = any(item.get("commentaire") or item.get("justification_llm") for item in items)
    if not has_comments:
        return
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Annexe - Commentaires et recommandations complets", ln=True)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(0, 5, "Texte integral non tronque (retour a la ligne automatique).", ln=True)
    pdf.ln(3)
    for item in items:
        _pdf_comment_item(pdf, item)


def _build_pdf(now: str, items: list[dict], stats: dict) -> FPDF:
    """Construit un objet FPDF complet (tableau + annexe)."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_margins(10, 10, 10)
    pdf.set_auto_page_break(auto=True, margin=15)
    _pdf_header(pdf, "Dernieres decisions par item", f"Export : {now}")
    _pdf_summary(pdf, stats)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Tableau des validations", ln=True)
    _pdf_table(pdf, items)
    _pdf_comments_annexe(pdf, items)
    return pdf


def export_pdf(items: list[dict], stats: dict) -> tuple[bytes, str]:
    """Génère un PDF signé SHA-256 et retourne (pdf_bytes, sha256_hex)."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    pdf = _build_pdf(now, items, stats)
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 7)
    pdf.cell(0, 5, f"Document genere le {now}", ln=True)
    sha256 = hashlib.sha256(bytes(pdf.output())).hexdigest()

    pdf2 = _build_pdf(now, items, stats)
    pdf2.ln(6)
    pdf2.set_font("Helvetica", "I", 7)
    pdf2.cell(0, 5, f"Document genere le {now} - SHA-256 : {sha256}", ln=True)
    return bytes(pdf2.output()), sha256
