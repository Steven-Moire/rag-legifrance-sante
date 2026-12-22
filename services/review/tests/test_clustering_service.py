from unittest.mock import MagicMock

import requests

from review_app.api.v1.clustering import service as clustering_service


class TestDecodeBase64Image:
    def test_empty_input_returns_none(self):
        assert clustering_service.decode_base64_image("") is None

    def test_decodes_raw_base64(self):
        import base64

        raw = base64.b64encode(b"hello").decode()
        assert clustering_service.decode_base64_image(raw) == b"hello"

    def test_decodes_data_url_prefix(self):
        import base64

        raw = base64.b64encode(b"hello").decode()
        assert clustering_service.decode_base64_image(f"data:image/png;base64,{raw}") == b"hello"

    def test_invalid_base64_returns_none(self):
        assert clustering_service.decode_base64_image("not-valid-base64!!!") is None


class TestFetchClusterResult:
    def test_returns_none_when_service_unreachable(self):
        http = MagicMock(spec=requests.Session)
        http.get.side_effect = requests.RequestException("connection refused")
        assert clustering_service.fetch_cluster_result(http, "http://x") is None

    def test_returns_none_when_not_available(self):
        http = MagicMock(spec=requests.Session)
        resp = MagicMock()
        resp.json.return_value = {"available": False}
        http.get.return_value = resp
        assert clustering_service.fetch_cluster_result(http, "http://x") is None

    def test_returns_data_when_available(self):
        http = MagicMock(spec=requests.Session)
        resp = MagicMock()
        resp.json.return_value = {"available": True, "clusters": []}
        http.get.return_value = resp
        result = clustering_service.fetch_cluster_result(http, "http://x")
        assert result["available"] is True


class TestBuildClustersCsv:
    def test_produces_bom_prefixed_csv_with_header(self):
        data = {"clusters": [], "noise": []}
        csv_text = clustering_service.build_clusters_csv(data)
        assert csv_text.startswith("﻿id,label")

    def test_includes_cluster_rows(self):
        data = {
            "clusters": [
                {
                    "id": 0,
                    "label": "C0",
                    "doc_count": 2,
                    "coherence_score": 0.75,
                    "keywords": ["a", "b"],
                    "docs": ["d1", "d2"],
                }
            ],
            "noise": [],
        }
        csv_text = clustering_service.build_clusters_csv(data)
        assert "C0" in csv_text
        assert "75" in csv_text  # coherence_pct rounded

    def test_includes_noise_row_when_present(self):
        data = {"clusters": [], "noise": ["orphan1", "orphan2"]}
        csv_text = clustering_service.build_clusters_csv(data)
        assert "noise" in csv_text
        assert "orphan1|orphan2" in csv_text
