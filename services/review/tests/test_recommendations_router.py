import json

from review_app.api.v1.recommendations import io_service


def _seed_candidates(items):
    io_service._CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    io_service._CANDIDATES_PATH.write_text(json.dumps(items), encoding="utf-8")


class TestListRecommendations:
    def test_requires_login(self, client):
        resp = client.get("/v1/recommendations", follow_redirects=False)
        assert resp.status_code == 303

    def test_no_candidates_returns_503(self, auth_client):
        resp = auth_client.get("/v1/recommendations")
        assert resp.status_code == 503

    def test_returns_paginated_items_with_kpis(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.get("/v1/recommendations")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["items"][0]["statut"] == "pending"
        assert "kpis" in body

    def test_filters_by_status(self, auth_client):
        _seed_candidates(
            [
                {"item_id": "a1", "label_a": "x", "label_b": "y"},
                {"item_id": "a2", "label_a": "p", "label_b": "q"},
            ]
        )
        auth_client.post("/v1/recommendations/a1/approve", json={"commentaire": "ok"})
        resp = auth_client.get("/v1/recommendations", params={"statut": "accepted"})
        assert resp.json()["total"] == 1


class TestGetRecommendation:
    def test_unknown_item_returns_404(self, auth_client):
        resp = auth_client.get("/v1/recommendations/nope")
        assert resp.status_code == 404

    def test_returns_merged_item(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.get("/v1/recommendations/a1")
        assert resp.status_code == 200
        assert resp.json()["item_id"] == "a1"


class TestApproveRecommendation:
    def test_unknown_item_returns_404(self, auth_client):
        resp = auth_client.post("/v1/recommendations/nope/approve", json={})
        assert resp.status_code == 404

    def test_approves_and_records_audit_entry(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.post(
            "/v1/recommendations/a1/approve",
            json={"commentaire": "looks fine"},
        )
        assert resp.status_code == 200
        assert resp.json()["statut"] == "accepted"
        audit = io_service.load_audit()
        assert audit[0]["action"] == "ACCEPT"
        assert audit[0]["validateur"] == "admin"

    def test_ignores_spoofed_validateur_uses_session_identity(self, auth_client):
        """Regression : body.validateur était auparavant stocké tel quel (XSS + usurpation
        d'identité dans l'audit trail) — doit toujours venir de la session authentifiée."""
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.post(
            "/v1/recommendations/a1/approve",
            json={"commentaire": "ok", "validateur": "<img src=x onerror=alert(1)>"},
        )
        assert resp.status_code == 200
        audit = io_service.load_audit()
        assert audit[0]["validateur"] == "admin"
        assert "<img" not in audit[0]["validateur"]


class TestRejectRecommendation:
    def test_rejects_short_comment_with_422(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.post("/v1/recommendations/a1/reject", json={"commentaire": "short"})
        assert resp.status_code == 422

    def test_valid_comment_records_rejection(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.post(
            "/v1/recommendations/a1/reject",
            json={"commentaire": "This does not match the required criteria at all really"},
        )
        assert resp.status_code == 200
        assert resp.json()["statut"] == "rejected"

    def test_ignores_spoofed_validateur_uses_session_identity(self, auth_client):
        """Même régression que pour approve — voir TestApproveRecommendation."""
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.post(
            "/v1/recommendations/a1/reject",
            json={
                "commentaire": "This does not match the required criteria at all really",
                "validateur": "someone_else",
            },
        )
        assert resp.status_code == 200
        audit = io_service.load_audit()
        assert audit[0]["validateur"] == "admin"


class TestKpisSummary:
    def test_returns_kpis_without_full_item_list(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.get("/v1/recommendations/kpis/summary")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1


class TestGetDetail:
    def test_unknown_item_returns_404(self, auth_client):
        resp = auth_client.get("/v1/recommendations/nope/detail")
        assert resp.status_code == 404

    def test_known_item_without_detail_file_returns_404(self, auth_client):
        _seed_candidates([{"item_id": "a1", "label_a": "x", "label_b": "y"}])
        resp = auth_client.get("/v1/recommendations/a1/detail")
        assert resp.status_code == 404
