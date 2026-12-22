from fastapi import FastAPI
from fastapi.testclient import TestClient

from review_app.app_setup import register_cors, register_dark_swagger_docs, register_health


class TestRegisterHealth:
    def test_health_endpoint_returns_ok(self):
        app = FastAPI()
        register_health(app, "my-service")
        client = TestClient(app)
        resp = client.get("/v1/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "healthy", "service": "my-service"}


class TestRegisterCors:
    def test_wildcard_origin_disables_credentials(self, monkeypatch):
        monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
        app = FastAPI()
        register_cors(app)
        cors_middleware = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
        assert cors_middleware.kwargs["allow_credentials"] is False

    def test_explicit_origins_enable_credentials(self, monkeypatch):
        monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
        app = FastAPI()
        register_cors(app)
        cors_middleware = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
        assert cors_middleware.kwargs["allow_credentials"] is True


class TestRegisterDarkSwaggerDocs:
    def test_docs_endpoint_returns_dark_themed_html(self):
        app = FastAPI(docs_url=None)
        register_dark_swagger_docs(app, "")
        client = TestClient(app)
        resp = client.get("/docs")
        assert resp.status_code == 200
        assert "swagger-ui" in resp.text
        assert "invert" in resp.text  # dark theme CSS injected
