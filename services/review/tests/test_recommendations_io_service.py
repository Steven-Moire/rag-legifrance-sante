import json
import threading

from review_app.api.v1.recommendations import io_service


class TestLoadCandidates:
    def test_missing_file_returns_empty_list(self):
        assert io_service.load_candidates() == []

    def test_loads_real_candidates(self):
        io_service._CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
        io_service._CANDIDATES_PATH.write_text(json.dumps([{"item_id": "a1"}]), encoding="utf-8")
        assert io_service.load_candidates() == [{"item_id": "a1"}]


class TestLoadState:
    def test_missing_file_returns_empty_dict(self):
        assert io_service.load_state() == {}

    def test_corrupted_file_returns_empty_dict(self):
        io_service._STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        io_service._STATE_PATH.write_text("{not json", encoding="utf-8")
        assert io_service.load_state() == {}


class TestSaveState:
    def test_persists_and_creates_parent_dirs(self):
        io_service.save_state({"a1": {"statut": "accepted"}})
        assert io_service.load_state() == {"a1": {"statut": "accepted"}}


class TestAuditTrail:
    def test_load_audit_missing_file_returns_empty_list(self):
        assert io_service.load_audit() == []

    def test_append_audit_grows_the_list(self):
        io_service.append_audit({"audit_id": "1"})
        io_service.append_audit({"audit_id": "2"})
        trail = io_service.load_audit()
        assert len(trail) == 2
        assert trail[0]["audit_id"] == "1"

    def test_append_audit_survives_corrupted_existing_file(self):
        io_service._AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        io_service._AUDIT_PATH.write_text("not json", encoding="utf-8")
        io_service.append_audit({"audit_id": "1"})
        assert io_service.load_audit() == [{"audit_id": "1"}]

    def test_append_audit_concurrent_writes_lose_no_entry(self):
        """Regression : sans verrou, des append_audit() concurrents s'écrasaient."""
        n = 20
        threads = [
            threading.Thread(target=io_service.append_audit, args=({"audit_id": str(i)},))
            for i in range(n)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        trail = io_service.load_audit()
        assert len(trail) == n
        assert {e["audit_id"] for e in trail} == {str(i) for i in range(n)}


class TestUpdateState:
    def test_mutator_applied_and_persisted(self):
        result = io_service.update_state(lambda s: s.__setitem__("a1", {"statut": "accepted"}))
        assert result == {"a1": {"statut": "accepted"}}
        assert io_service.load_state() == {"a1": {"statut": "accepted"}}

    def test_sees_prior_state(self):
        io_service.update_state(lambda s: s.__setitem__("a1", {"statut": "pending"}))
        io_service.update_state(lambda s: s.update(a2={"statut": "rejected"}))
        assert io_service.load_state() == {
            "a1": {"statut": "pending"},
            "a2": {"statut": "rejected"},
        }

    def test_concurrent_updates_on_different_keys_lose_no_write(self):
        """Regression : sans verrou, load_state()+save_state() séparés perdaient des décisions
        quand deux requêtes concurrentes mutaient des item_id différents."""
        n = 20

        def _worker(i: int) -> None:
            io_service.update_state(lambda s, i=i: s.__setitem__(f"item-{i}", {"n": i}))

        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        final = io_service.load_state()
        assert len(final) == n
        for i in range(n):
            assert final[f"item-{i}"] == {"n": i}
