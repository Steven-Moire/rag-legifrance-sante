from unittest.mock import MagicMock, patch

import pytest
import requests

_ROUTER = "review_app.api.v1.associated_docs.router"


@pytest.fixture(autouse=True)
def _data_service_configured(monkeypatch):
    """Par défaut la fonction est désactivée (pas de DATA_SERVICE_URL) : on la
    configure ici pour exercer le proxy ; TestDisabledWithoutDataServiceUrl
    repasse à la valeur vide."""
    monkeypatch.setattr(f"{_ROUTER}.DATA_SERVICE_URL", "http://data-service:8001")


class TestDisabledWithoutDataServiceUrl:
    def test_graph_unavailable_without_any_http_call(self, auth_client, monkeypatch):
        monkeypatch.setattr(f"{_ROUTER}.DATA_SERVICE_URL", "")
        with patch(f"{_ROUTER}._http.get") as mock_get:
            resp = auth_client.get("/v1/associated-docs/graph")
        mock_get.assert_not_called()
        assert resp.json() == {
            "available": False,
            "error": "Fonction désactivée : DATA_SERVICE_URL non configuré",
        }

    def test_pdf_export_returns_503_without_any_http_call(self, auth_client, monkeypatch):
        monkeypatch.setattr(f"{_ROUTER}.DATA_SERVICE_URL", "")
        with patch(f"{_ROUTER}._http.get") as mock_get:
            resp = auth_client.get("/v1/associated-docs/export/pdf")
        mock_get.assert_not_called()
        assert resp.status_code == 503


class TestAssociatedDocsGraph:
    def test_requires_login(self, client):
        resp = client.get("/v1/associated-docs/graph", follow_redirects=False)
        assert resp.status_code == 303

    def test_returns_graph_when_available(self, auth_client):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"nodes": [], "stats": {}}
        mock_resp.raise_for_status = MagicMock()
        with patch("review_app.api.v1.associated_docs.router._http.get", return_value=mock_resp):
            resp = auth_client.get("/v1/associated-docs/graph")
        assert resp.status_code == 200
        assert resp.json()["available"] is True

    def test_returns_unavailable_when_not_computed(self, auth_client):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        with patch("review_app.api.v1.associated_docs.router._http.get", return_value=mock_resp):
            resp = auth_client.get("/v1/associated-docs/graph")
        assert resp.status_code == 200
        assert resp.json()["available"] is False

    def test_returns_unavailable_when_service_down(self, auth_client):
        with patch(
            "review_app.api.v1.associated_docs.router._http.get",
            side_effect=requests.RequestException("refused"),
        ):
            resp = auth_client.get("/v1/associated-docs/graph")
        assert resp.status_code == 200
        assert resp.json()["available"] is False


class TestExportAssociatedDocsPdf:
    def test_returns_503_when_graph_unavailable(self, auth_client):
        with patch(
            "review_app.api.v1.associated_docs.router._http.get",
            side_effect=requests.RequestException("refused"),
        ):
            resp = auth_client.get("/v1/associated-docs/export/pdf")
        assert resp.status_code == 503

    def test_generates_pdf_when_available(self, auth_client):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"nodes": [], "stats": {}, "built_at": "2026-01-01"}
        mock_resp.raise_for_status = MagicMock()
        with patch("review_app.api.v1.associated_docs.router._http.get", return_value=mock_resp):
            resp = auth_client.get("/v1/associated-docs/export/pdf")
        assert resp.status_code == 200
        assert resp.content.startswith(b"%PDF")
