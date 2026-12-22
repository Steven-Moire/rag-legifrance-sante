import json
import threading

from review_app.api.v1.audit import io as audit_io


class TestParseBreakdownDirs:
    def test_empty_string_returns_empty_dict(self):
        assert audit_io._parse_breakdown_dirs("") == {}

    def test_parses_single_entry(self):
        result = audit_io._parse_breakdown_dirs("logs:/var/logs")
        assert result == {"logs": audit_io.Path("/var/logs")}

    def test_parses_multiple_entries(self):
        result = audit_io._parse_breakdown_dirs("logs:/var/logs,cache:/var/cache")
        assert set(result.keys()) == {"logs", "cache"}

    def test_ignores_malformed_entries_without_colon(self):
        result = audit_io._parse_breakdown_dirs("no-colon-here")
        assert result == {}


class TestArchivePair:
    def test_moves_entries_to_archived_file(self, tmp_path):
        audit_path = tmp_path / "audit_trail.json"
        audit_path.write_text(
            json.dumps([{"item_id": "a1", "action": "ACCEPT"}, {"item_id": "a2"}]),
            encoding="utf-8",
        )
        result = audit_io.archive_pair("a1", audit_path)
        assert result["success"] is True
        assert result["archived_count"] == 1

        remaining = json.loads(audit_path.read_text(encoding="utf-8"))
        assert len(remaining) == 1
        assert remaining[0]["item_id"] == "a2"

        archived_path = tmp_path / "audit_trail_archived.json"
        archived = json.loads(archived_path.read_text(encoding="utf-8"))
        assert archived[0]["item_id"] == "a1"
        assert archived[0]["_archived_by"] == "admin"

    def test_unknown_item_returns_failure(self, tmp_path):
        audit_path = tmp_path / "audit_trail.json"
        audit_path.write_text(json.dumps([{"item_id": "a1"}]), encoding="utf-8")
        result = audit_io.archive_pair("nonexistent", audit_path)
        assert result["success"] is False

    def test_entries_are_never_deleted_only_moved(self, tmp_path):
        audit_path = tmp_path / "audit_trail.json"
        audit_path.write_text(json.dumps([{"item_id": "a1"}, {"item_id": "a1"}]), encoding="utf-8")
        audit_io.archive_pair("a1", audit_path)
        archived = json.loads((tmp_path / "audit_trail_archived.json").read_text(encoding="utf-8"))
        assert len(archived) == 2  # both entries preserved, not deduplicated or dropped

    def test_concurrent_archives_of_different_items_lose_no_entry(self, tmp_path):
        """Regression : sans verrou, deux archive_pair() concurrents pouvaient
        s'écraser l'un l'autre (dernier _save_json_list() gagne)."""
        n = 15
        audit_path = tmp_path / "audit_trail.json"
        audit_path.write_text(
            json.dumps([{"item_id": f"item-{i}"} for i in range(n)]), encoding="utf-8"
        )
        threads = [
            threading.Thread(target=audit_io.archive_pair, args=(f"item-{i}", audit_path))
            for i in range(n)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert json.loads(audit_path.read_text(encoding="utf-8")) == []
        archived = json.loads((tmp_path / "audit_trail_archived.json").read_text(encoding="utf-8"))
        assert len(archived) == n
        assert {e["item_id"] for e in archived} == {f"item-{i}" for i in range(n)}


class TestGetArchivedCount:
    def test_zero_when_no_archive_file(self, tmp_path):
        assert audit_io.get_archived_count(tmp_path / "audit_trail.json") == 0

    def test_counts_unique_items(self, tmp_path):
        archived_path = tmp_path / "audit_trail_archived.json"
        archived_path.write_text(
            json.dumps([{"item_id": "a1"}, {"item_id": "a1"}, {"item_id": "a2"}]),
            encoding="utf-8",
        )
        assert audit_io.get_archived_count(tmp_path / "audit_trail.json") == 2


class TestGetStorageMetrics:
    def test_returns_usage_percentage_and_color(self):
        metrics = audit_io.get_storage_metrics()
        assert "usage_pct" in metrics
        assert metrics["color"] in ("green", "orange", "red")

    def test_includes_audit_mb_when_path_provided(self, tmp_path):
        (tmp_path / "f.txt").write_text("x" * 1024, encoding="utf-8")
        metrics = audit_io.get_storage_metrics(audit_path=tmp_path)
        assert "audit_mb" in metrics["detail"]
