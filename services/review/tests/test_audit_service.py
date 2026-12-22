from review_app.api.v1.audit import service as audit_service

ENTRIES = [
    {
        "item_id": "a1",
        "action": "ACCEPT",
        "timestamp": "2026-01-01T10:00:00",
        "validateur": "alice",
    },
    {
        "item_id": "a1",
        "action": "REJECT",
        "timestamp": "2026-01-02T10:00:00",
        "validateur": "bob",
    },
    {
        "item_id": "a2",
        "action": "ACCEPT",
        "timestamp": "2026-01-01T09:00:00",
        "validateur": "alice",
    },
]
CANDIDATES = [
    {"item_id": "a1", "label_a": "x", "label_b": "y", "score": 0.9},
    {"item_id": "a2", "label_a": "p", "label_b": "q", "score": 0.5},
]


class TestAnnotateStatut:
    def test_marks_latest_entry_active_and_earlier_superseded(self):
        annotated = audit_service._annotate_statut(ENTRIES)
        a1_entries = sorted(
            [e for e in annotated if e["item_id"] == "a1"], key=lambda e: e["ordre_chronologique"]
        )
        assert a1_entries[0]["statut"] == "SUPERSEDED"
        assert a1_entries[1]["statut"] == "ACTIVE"

    def test_single_entry_item_is_active(self):
        annotated = audit_service._annotate_statut(ENTRIES)
        a2 = [e for e in annotated if e["item_id"] == "a2"][0]
        assert a2["statut"] == "ACTIVE"


class TestComputeLastActions:
    def test_returns_only_active_entries_enriched_with_candidate_data(self):
        result = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        ids = {e["item_id"] for e in result}
        assert ids == {"a1", "a2"}
        a1 = next(e for e in result if e["item_id"] == "a1")
        assert a1["action_validateur"] == "REJECT"  # most recent for a1
        assert a1["label_a"] == "x"

    def test_sorted_by_timestamp_descending(self):
        result = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        timestamps = [e["timestamp"] for e in result]
        assert timestamps == sorted(timestamps, reverse=True)


class TestGetPairHistory:
    def test_returns_all_entries_for_item_annotated(self):
        history = audit_service.get_pair_history(ENTRIES, "a1")
        assert len(history) == 2
        assert all(e["item_id"] == "a1" for e in history)

    def test_unknown_item_returns_empty(self):
        assert audit_service.get_pair_history(ENTRIES, "nope") == []


class TestApplyAuditFilters:
    def test_filters_by_validateur(self):
        last = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        result = audit_service.apply_audit_filters(last, validateur="alice")
        assert all(e["validateur"] == "alice" for e in result)

    def test_filters_by_action(self):
        last = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        result = audit_service.apply_audit_filters(last, action="Refusée")
        assert len(result) == 1

    def test_filters_by_search_text(self):
        last = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        result = audit_service.apply_audit_filters(last, search="x")
        assert any(e["label_a"] == "x" for e in result)

    def test_date_range_filters(self):
        last = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        result = audit_service.apply_audit_filters(last, date_from="2026-01-02")
        assert all(e["timestamp"] >= "2026-01-02" for e in result)


class TestExportCsv:
    def test_produces_utf8_bom_csv_bytes(self):
        last = audit_service.compute_last_actions(ENTRIES, CANDIDATES)
        csv_bytes = audit_service.export_csv(last)
        assert csv_bytes.startswith("﻿".encode())
        assert b"item_id" in csv_bytes

    def test_empty_items_still_produces_header(self):
        csv_bytes = audit_service.export_csv([])
        assert b"item_id" in csv_bytes


class TestExportJsonPayload:
    def test_includes_metadata_and_stats(self):
        payload = audit_service.export_json_payload([{"a": 1}], {"total": 1})
        assert payload["export_metadata"]["total_records"] == 1
        assert payload["statistics"] == {"total": 1}
        assert payload["audit_entries"] == [{"a": 1}]


class TestComputeStatistics:
    def test_delegates_to_stats_service_and_returns_kpis(self):
        stats = audit_service.compute_statistics(ENTRIES, CANDIDATES)
        assert stats["total_validations"] == 2
        assert "confiance_chart" in stats
        assert "timeline_chart" in stats
