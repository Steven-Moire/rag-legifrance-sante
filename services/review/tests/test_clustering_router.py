import base64
from unittest.mock import MagicMock, patch

import requests


class TestClusteringDataResult:
    def test_requires_login(self, client):
        resp = client.get("/v1/clustering/data/result", follow_redirects=False)
        assert resp.status_code == 303

    def test_proxies_embedding_service_response(self, auth_client):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"available": True, "clusters": []}
        mock_resp.raise_for_status = MagicMock()
        with patch("review_app.api.v1.clustering.router._http.get", return_value=mock_resp):
            resp = auth_client.get("/v1/clustering/data/result")
        assert resp.status_code == 200
        assert resp.json()["available"] is True

    def test_returns_unavailable_when_embedding_service_down(self, auth_client):
        with patch(
            "review_app.api.v1.clustering.router._http.get",
            side_effect=requests.RequestException("refused"),
        ):
            resp = auth_client.get("/v1/clustering/data/result")
        assert resp.status_code == 200
        assert resp.json()["available"] is False


class TestClusteringDataProjection:
    def test_proxies_ml_inference_umap_route(self, auth_client):
        """Contrat avec ml-inference-service : la projection 2D est servie par
        GET /v1/clusters/umap (pas /projection, qui n'existe pas côté fournisseur)."""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"available": True, "points": []}
        mock_resp.raise_for_status = MagicMock()
        with patch("review_app.api.v1.clustering.router._http.get", return_value=mock_resp) as get:
            resp = auth_client.get("/v1/clustering/data/projection")
        assert resp.json() == {"available": True, "points": []}
        assert get.call_args.args[0].endswith("/v1/clusters/umap")


class TestExportClusteringCsv:
    def test_returns_503_when_service_down(self, auth_client):
        with patch(
            "review_app.api.v1.clustering.router._http.get",
            side_effect=requests.RequestException("refused"),
        ):
            resp = auth_client.get("/v1/clustering/export/csv")
        assert resp.status_code == 503

    def test_returns_csv_when_available(self, auth_client):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"available": True, "clusters": [], "noise": []}
        mock_resp.raise_for_status = MagicMock()
        with patch("review_app.api.v1.clustering.router._http.get", return_value=mock_resp):
            resp = auth_client.get("/v1/clustering/export/csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]


class TestExportClusteringImage:
    def test_omitted_field_returns_422(self, auth_client):
        resp = auth_client.post("/v1/clustering/export/image", data={})
        assert resp.status_code == 422

    def test_invalid_base64_value_returns_400(self, auth_client):
        # a present-but-empty form field is dropped entirely by multipart
        # encoding (indistinguishable from omitted -> 422); a present,
        # non-empty, undecodable value is what actually reaches the app's
        # own validation path.
        resp = auth_client.post(
            "/v1/clustering/export/image", data={"image_base64": "not-valid-base64!!!"}
        )
        assert resp.status_code == 400

    def test_valid_image_downloads(self, auth_client):
        raw = base64.b64encode(b"fake-jpeg-bytes").decode()
        resp = auth_client.post("/v1/clustering/export/image", data={"image_base64": raw})
        assert resp.status_code == 200
        assert resp.content == b"fake-jpeg-bytes"


class TestExportClusteringPdf:
    def test_generates_pdf(self, auth_client):
        resp = auth_client.post(
            "/v1/clustering/export/pdf",
            json={"n_clusters": 0, "n_noise": 0, "doc_count": 0, "clusters": [], "noise_docs": []},
        )
        assert resp.status_code == 200
        assert resp.content.startswith(b"%PDF")
