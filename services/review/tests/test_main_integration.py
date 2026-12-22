class TestAppBoots:
    def test_health_check_does_not_require_login(self, client):
        resp = client.get("/v1/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

    def test_docs_available(self, client):
        resp = client.get("/docs")
        assert resp.status_code == 200

    def test_all_api_routers_wired_and_protected(self, client):
        protected_paths = [
            "/v1/recommendations",
            "/v1/audit-trail",
            "/v1/clustering/data/result",
            "/v1/associated-docs/graph",
        ]
        for path in protected_paths:
            resp = client.get(path, follow_redirects=False)
            assert resp.status_code == 303, f"{path} should redirect to /login when unauthenticated"
