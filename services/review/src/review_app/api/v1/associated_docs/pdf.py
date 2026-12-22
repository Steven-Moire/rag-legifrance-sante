"""Documents associés PDF — rapport entrants/sortants par document."""

import os
from datetime import UTC, datetime

from fpdf import FPDF

from review_app.api.v1.pdf_text_utils import safe_latin1 as _safe_latin1

_APP_TITLE = os.getenv("APP_TITLE", "Review App")

_STATUS_TITLES = {
    "linked": "Documents lies au corpus",
    "external_only": "Documents stand-alone (references hors corpus)",
}


def _pdf_header(pdf: FPDF, now: str) -> None:
    """Écrit l'en-tête du PDF."""
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, f"{_APP_TITLE} - Documents associes", ln=True, align="C")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Export : {now}", ln=True, align="C")
    pdf.ln(4)


def _pdf_summary(pdf: FPDF, meta: dict) -> None:
    """Écrit le résumé KPI dans le PDF."""
    stats = meta.get("stats") or {}
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Resume", ln=True)
    pdf.set_font("Helvetica", "", 9)
    lines = [
        f"Documents : {stats.get('total', 0)}",
        f"Lies au corpus : {stats.get('n_linked', 0)}",
        f"Stand-alone (hors corpus) : {stats.get('n_external_only', 0)}",
        f"Isoles : {stats.get('n_isolated', 0)}",
        f"Dernier run : {_safe_latin1(str(meta.get('built_at', '') or '-'))}",
    ]
    for line in lines:
        pdf.cell(0, 6, line, ln=True)
    pdf.ln(3)


def _doc_label(node: dict) -> str:
    """Libellé d'un document : id + titre, tronqué pour tenir sur une ligne."""
    return _safe_latin1(f"{node.get('id', '')} - {node.get('titre', '')}", 95)


def _refs_line(prefix: str, items: list[dict]) -> str:
    """Construit une ligne 'Prefixe (n): a; b; c' à partir d'une liste de refs {id, titre}."""
    if not items:
        return f"{prefix} (0) : -"
    labels = [
        f"{item['id']} - {item['titre']}" if item.get("titre") else item["id"] for item in items
    ]
    return f"{prefix} ({len(items)}) : " + "; ".join(_safe_latin1(lbl, 170) for lbl in labels)


def _pdf_doc_entry(pdf: FPDF, node: dict) -> None:
    """Bloc détaillé pour un document : titre, entrants, sortants (corpus + externes)."""
    pdf.set_font("Helvetica", "B", 9)
    pdf.multi_cell(0, 5.5, f"- {_doc_label(node)}")
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_x(pdf.l_margin + 8)
    pdf.multi_cell(0, 4.3, _refs_line("Entrants", node.get("in_docs") or []))
    pdf.set_x(pdf.l_margin + 8)
    pdf.multi_cell(0, 4.3, _refs_line("Sortants (corpus)", node.get("out_docs_corpus") or []))
    pdf.set_x(pdf.l_margin + 8)
    pdf.multi_cell(
        0, 4.3, _refs_line("Sortants (hors corpus)", node.get("out_refs_external") or [])
    )
    pdf.ln(1.5)


def _pdf_status_section(pdf: FPDF, title: str, nodes: list[dict]) -> None:
    """Section détaillée (entrants/sortants) pour un statut donné — vide si aucun doc."""
    if not nodes:
        return
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, f"{title} ({len(nodes)})", ln=True)
    for node in sorted(nodes, key=lambda n: n.get("titre", "")):
        _pdf_doc_entry(pdf, node)


def _pdf_isolated_section(pdf: FPDF, nodes: list[dict]) -> None:
    """Section compacte pour les documents isolés — une ligne par doc, sans détail."""
    if not nodes:
        return
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 7, f"Isoles - {len(nodes)} document(s) sans aucune association", ln=True)
    pdf.set_font("Helvetica", "", 7.5)
    for node in sorted(nodes, key=lambda n: n.get("titre", "")):
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, 4.3, f"- {_doc_label(node)}")
    pdf.ln(3)


def build_associated_docs_pdf(payload: dict) -> bytes:
    """Construit le PDF (entrants/sortants par document) et retourne les bytes."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    nodes = payload.get("nodes") or []
    by_status: dict[str, list[dict]] = {"linked": [], "external_only": [], "isolated": []}
    for node in nodes:
        by_status.setdefault(node.get("status", "isolated"), []).append(node)

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(12, 12, 12)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    _pdf_header(pdf, now)
    _pdf_summary(pdf, payload)
    for status, title in _STATUS_TITLES.items():
        _pdf_status_section(pdf, title, by_status.get(status) or [])
    _pdf_isolated_section(pdf, by_status.get("isolated") or [])

    return bytes(pdf.output())
