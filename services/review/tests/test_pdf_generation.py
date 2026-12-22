"""Smoke tests for the 3 PDF exporters — real FPDF rendering, not mocked.

Verifies each produces valid, non-trivial, deterministic-hash-friendly bytes
rather than asserting on exact byte content (PDF binary output is not a
meaningful thing to snapshot-test).
"""

from review_app.api.v1.associated_docs.pdf import build_associated_docs_pdf
from review_app.api.v1.audit.pdf import export_pdf as export_audit_pdf
from review_app.api.v1.clustering.pdf import build_clustering_pdf


class TestAuditPdf:
    def test_produces_valid_pdf_bytes_with_sha256(self):
        items = [
            {
                "item_id": "a1",
                "validateur": "alice",
                "statut_final": "Acceptée",
                "action_llm": "ACCEPT",
                "timestamp": "2026-01-01T10:00:00",
                "commentaire": "looks good",
                "justification_llm": "high confidence",
            }
        ]
        stats = {
            "total_validations": 1,
            "acceptees": 1,
            "refusees": 0,
            "validateurs_count": 1,
            "taux_acceptation": 100.0,
            "taux_changement_avis": 0.0,
            "retention_years": 10,
        }
        pdf_bytes, sha256 = export_audit_pdf(items, stats)
        assert pdf_bytes.startswith(b"%PDF")
        assert len(sha256) == 64

    def test_handles_empty_items_without_raising(self):
        stats = {
            "total_validations": 0,
            "acceptees": 0,
            "refusees": 0,
            "validateurs_count": 0,
            "taux_acceptation": 0.0,
            "taux_changement_avis": 0.0,
            "retention_years": 10,
        }
        pdf_bytes, _ = export_audit_pdf([], stats)
        assert pdf_bytes.startswith(b"%PDF")

    def test_non_latin1_comment_does_not_raise(self):
        items = [
            {
                "item_id": "a1",
                "validateur": "alice",
                "statut_final": "Acceptée",
                "commentaire": "emoji test 🎉 中文",
                "justification_llm": "",
                "timestamp": "2026-01-01T10:00:00",
                "action_llm": "ACCEPT",
            }
        ]
        stats = {
            "total_validations": 1,
            "acceptees": 1,
            "refusees": 0,
            "validateurs_count": 1,
            "taux_acceptation": 100.0,
            "taux_changement_avis": 0.0,
            "retention_years": 10,
        }
        pdf_bytes, _ = export_audit_pdf(items, stats)
        assert pdf_bytes.startswith(b"%PDF")


class TestClusteringPdf:
    def test_produces_valid_pdf_with_clusters(self):
        payload = {
            "n_clusters": 1,
            "n_noise": 0,
            "doc_count": 2,
            "built_at": "2026-01-01",
            "clusters": [
                {
                    "id": 0,
                    "label": "Cluster 0",
                    "doc_count": 2,
                    "coherence_score": 0.8,
                    "keywords": ["a", "b"],
                    "docs": ["doc1", "doc2"],
                }
            ],
            "noise_docs": [],
            "image_base64": "",
        }
        pdf_bytes = build_clustering_pdf(payload)
        assert pdf_bytes.startswith(b"%PDF")

    def test_handles_empty_payload_without_raising(self):
        pdf_bytes = build_clustering_pdf({})
        assert pdf_bytes.startswith(b"%PDF")


class TestAssociatedDocsPdf:
    def test_produces_valid_pdf_with_nodes(self):
        payload = {
            "built_at": "2026-01-01",
            "stats": {"total": 1},
            "nodes": [
                {
                    "id": "d1",
                    "titre": "Doc 1",
                    "status": "linked",
                    "in_docs": [],
                    "out_docs_corpus": [],
                    "out_refs_external": [],
                }
            ],
        }
        pdf_bytes = build_associated_docs_pdf(payload)
        assert pdf_bytes.startswith(b"%PDF")

    def test_handles_empty_payload_without_raising(self):
        pdf_bytes = build_associated_docs_pdf({})
        assert pdf_bytes.startswith(b"%PDF")
