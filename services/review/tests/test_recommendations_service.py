from review_app.api.v1.recommendations import service


class TestValidateRejectComment:
    def test_rejects_too_short(self):
        ok, msg = service.validate_reject_comment("short")
        assert not ok

    def test_rejects_repeated_char_spam(self):
        ok, msg = service.validate_reject_comment("a" * 25)
        assert not ok
        assert "répétitions" in msg

    def test_rejects_too_few_distinct_words(self):
        ok, msg = service.validate_reject_comment("same same same same same same")
        assert not ok

    def test_accepts_real_comment(self):
        ok, msg = service.validate_reject_comment(
            "This item does not match the expected criteria at all"
        )
        assert ok
        assert msg == "OK"


class TestBuildAuditEntry:
    def test_includes_all_traceability_fields(self):
        entry = service.build_audit_entry(
            "item1", "ACCEPT", "accepted", "ok", "alice", "1.2.3.4", "sess1"
        )
        assert entry["item_id"] == "item1"
        assert entry["validateur"] == "alice"
        assert entry["session_id"] == "sess1"
        assert "audit_id" in entry
        assert "timestamp" in entry

    def test_generates_session_id_when_missing(self):
        entry = service.build_audit_entry("i", "ACCEPT", "accepted", "", "bob", "1.1.1.1", "")
        assert entry["session_id"]


class TestMergeItem:
    def test_no_state_defaults_to_pending(self):
        merged = service.merge_item({"item_id": "a1", "label_a": "x"}, {})
        assert merged["statut"] == "pending"

    def test_state_overrides_candidate_fields(self):
        candidate = {"item_id": "a1", "label_a": "x"}
        state = {"a1": {"statut": "accepted", "validateur": "alice"}}
        merged = service.merge_item(candidate, state)
        assert merged["statut"] == "accepted"
        assert merged["validateur"] == "alice"
        assert merged["label_a"] == "x"


class TestSyncOrphanedState:
    def test_no_audit_entries_leaves_state_unchanged(self):
        state = {"a1": {"statut": "accepted"}}
        result, changed = service.sync_orphaned_state(state, [])
        assert not changed
        assert result == state

    def test_resets_status_when_all_audit_entries_archived(self):
        state = {"a1": {"statut": "accepted"}}
        result, changed = service.sync_orphaned_state(state, [{"item_id": "a2"}])
        assert changed
        assert result["a1"]["statut"] == "pending"

    def test_leaves_status_when_audit_entry_still_present(self):
        state = {"a1": {"statut": "accepted"}}
        result, changed = service.sync_orphaned_state(state, [{"item_id": "a1"}])
        assert not changed
        assert result["a1"]["statut"] == "accepted"


class TestMatchesSearch:
    def test_matches_label_a_case_insensitive(self):
        assert service.matches_search({"label_a": "Hello World"}, "hello")

    def test_no_match_returns_false(self):
        assert not service.matches_search({"label_a": "Hello"}, "goodbye")


class TestApplyFilters:
    ITEMS = [
        {"item_id": "1", "statut": "pending", "label_a": "apple"},
        {"item_id": "2", "statut": "accepted", "label_a": "banana"},
        {"item_id": "3", "statut": "rejected", "label_a": "cherry"},
    ]

    def test_filters_by_status(self):
        result = service.apply_filters(self.ITEMS, "accepted", None)
        assert [i["item_id"] for i in result] == ["2"]

    def test_status_all_returns_everything(self):
        result = service.apply_filters(self.ITEMS, "all", None)
        assert len(result) == 3

    def test_filters_by_search(self):
        result = service.apply_filters(self.ITEMS, None, "banana")
        assert [i["item_id"] for i in result] == ["2"]

    def test_combined_status_and_search(self):
        result = service.apply_filters(self.ITEMS, "pending", "apple")
        assert [i["item_id"] for i in result] == ["1"]


class TestComputeKpis:
    def test_empty_list_has_zero_progression(self):
        kpis = service.compute_kpis([])
        assert kpis["total"] == 0
        assert kpis["progression"] == 0.0

    def test_computes_correct_counts_and_progression(self):
        items = [
            {"statut": "pending"},
            {"statut": "accepted"},
            {"statut": "accepted"},
            {"statut": "rejected"},
        ]
        kpis = service.compute_kpis(items)
        assert kpis["total"] == 4
        assert kpis["en_attente"] == 1
        assert kpis["acceptees"] == 2
        assert kpis["refusees"] == 1
        assert kpis["progression"] == 75.0


class TestRecordDecision:
    def test_persists_state_and_appends_audit(self):
        ts = service.record_decision(
            item_id="a1",
            statut="accepted",
            commentaire="ok",
            validateur="alice",
            ip_address="1.2.3.4",
            session_id="s1",
            action="ACCEPT",
        )
        from review_app.api.v1.recommendations.io_service import load_audit, load_state

        state = load_state()
        assert state["a1"]["statut"] == "accepted"
        audit = load_audit()
        assert len(audit) == 1
        assert audit[0]["action"] == "ACCEPT"
        assert ts


class TestLoadDetailPayload:
    def test_missing_detail_returns_none(self):
        assert service.load_detail_payload("nope") is None
