import json

from review_app.api.v1.recommendations import io_service


def _seed_audit(entries, candidates=None):
    io_service._AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    io_service._AUDIT_PATH.write_text(json.dumps(entries), encoding="utf-8")
    if candidates is not None:
        io_service._CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
        io_service._CANDIDATES_PATH.write_text(json.dumps(candidates), encoding="utf-8")


ENTRY = {
    "item_id": "a1",
    "action": "ACCEPT",
    "validateur": "alice",
    "timestamp": "2026-01-01T10:00:00",
    "commentaire": "ok",
}


class TestListAuditTrail:
    def test_requires_login(self, client):
        resp = client.get("/v1/audit-trail", follow_redirects=False)
        assert resp.status_code == 303

    def test_returns_entries_and_statistics(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert "statistics" in body


class TestAuditStatistics:
    def test_returns_global_stats(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail/statistics")
        assert resp.status_code == 200
        assert resp.json()["total_validations"] == 1


class TestAuditPairHistory:
    def test_unknown_item_returns_404(self, auth_client):
        resp = auth_client.get("/v1/audit-trail/pair/nope")
        assert resp.status_code == 404

    def test_known_item_returns_history(self, auth_client):
        _seed_audit([ENTRY], candidates=[{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.get("/v1/audit-trail/pair/a1")
        assert resp.status_code == 200
        assert resp.json()["item_id"] == "a1"


class TestExports:
    def test_export_csv(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail/export/csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]

    def test_export_pdf(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail/export/pdf")
        assert resp.status_code == 200
        assert resp.content.startswith(b"%PDF")

    def test_export_json(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail/export/json")
        assert resp.status_code == 200
        assert resp.json()["export_metadata"]["total_records"] >= 0

    def test_export_pair_history_json(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.get("/v1/audit-trail/pair/a1/export", params={"fmt": "json"})
        assert resp.status_code == 200

    def test_export_pair_history_unknown_item_404(self, auth_client):
        resp = auth_client.get("/v1/audit-trail/pair/nope/export")
        assert resp.status_code == 404


class TestArchivePair:
    def test_requires_admin_role(self, client, monkeypatch):
        monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "admin-pass-1234")
        monkeypatch.setenv("INITIAL_USER_PASSWORD", "user-pass-1234")
        import re

        form_page = client.get("/login")
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', form_page.text).group(1)
        client.post(
            "/login",
            data={
                "username": "user",
                "password": "user-pass-1234",
                "csrf_token": csrf,
                "next": "",
            },
        )
        form_page2 = client.get("/login")
        csrf2 = re.search(r'name="csrf_token" value="([^"]+)"', form_page2.text).group(1)
        client.post(
            "/login",
            data={
                "username": "user",
                "password": "user-pass-1234",
                "csrf_token": csrf2,
                "next": "",
            },
        )
        resp = client.post("/v1/audit-trail/pair/a1/archive", json={})
        assert resp.status_code == 403

    def test_admin_can_archive(self, auth_client):
        _seed_audit([ENTRY])
        resp = auth_client.post("/v1/audit-trail/pair/a1/archive", json={})
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_ignores_spoofed_archived_by_uses_session_identity(self, auth_client):
        """Regression : body.archived_by était auparavant stocké tel quel — doit
        toujours venir de la session admin authentifiée (même raison que
        _authenticated_validateur() dans recommendations/router.py)."""
        from review_app.api.v1.audit.io import _archived_path, _load_json_list

        _seed_audit([ENTRY])
        resp = auth_client.post(
            "/v1/audit-trail/pair/a1/archive",
            json={"archived_by": "<img src=x onerror=alert(1)>"},
        )
        assert resp.status_code == 200
        archived = _load_json_list(_archived_path(io_service._AUDIT_PATH))
        assert archived[0]["_archived_by"] == "admin"

    def test_archiving_resets_review_state_to_pending(self, auth_client):
        _seed_audit([ENTRY])
        io_service.save_state({"a1": {"statut": "accepted"}})
        auth_client.post("/v1/audit-trail/pair/a1/archive", json={})
        assert io_service.load_state()["a1"]["statut"] == "pending"


class TestArchivedCount:
    def test_returns_count(self, auth_client):
        resp = auth_client.get("/v1/audit-trail/archived/count")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0


class TestStorageMetrics:
    def test_returns_usage_metrics(self, auth_client):
        resp = auth_client.get("/v1/storage")
        assert resp.status_code == 200
        assert "usage_pct" in resp.json()
