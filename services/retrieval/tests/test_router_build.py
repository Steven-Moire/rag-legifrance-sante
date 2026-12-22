"""Tests ml-inference-service — pipeline build, similarity, clustering, endpoints HTTP."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


# ── _build_embeddings (mocké) ─────────────────────────────────────────────────


class TestBuildEmbeddingsInternal:
    """Tests du pipeline _build_embeddings avec modèle ML mocké."""

    def test_succes_avec_fichiers(self, tmp_path, monkeypatch):
        """Pipeline complet réussi avec 2 fichiers texte."""
        from src.api.v1 import router

        texts_dir = tmp_path / "texts"
        texts_dir.mkdir()
        (texts_dir / "doc-001.txt").write_text(
            "Exemple de contenu source pour le premier document.", encoding="utf-8"
        )
        (texts_dir / "doc-002.txt").write_text(
            "Exemple de contenu source pour le second document.", encoding="utf-8"
        )

        proc_dir = tmp_path / "processed"
        emb_dir = tmp_path / "embeddings"

        monkeypatch.setattr("src.api.v1.embeddings.build_service._DATA_TEXTS_PATH", texts_dir)
        monkeypatch.setattr("src.api.v1.embeddings.build_service._DATA_PROCESSED_PATH", proc_dir)
        monkeypatch.setattr("src.api.v1.embeddings.build_service._EMBEDDINGS_PATH", emb_dir)

        mock_model = MagicMock()
        mock_model.encode.return_value = np.ones((1, 4), dtype=np.float32)
        mock_st = MagicMock()
        mock_st.SentenceTransformer.return_value = mock_model

        with patch.dict(sys.modules, {"sentence_transformers": mock_st}):
            router._build_embeddings()

        assert router._state["status"] == "done"
        assert router._state["doc_count"] == 2
        assert (emb_dir / "embeddings.npy").exists()

    def test_erreur_dossier_inexistant(self, tmp_path, monkeypatch):
        """Erreur si le répertoire textes n'existe pas."""
        from src.api.v1 import router

        fake_dir = tmp_path / "inexistant"
        monkeypatch.setattr("src.api.v1.embeddings.build_service._DATA_TEXTS_PATH", fake_dir)
        monkeypatch.setattr(
            "src.api.v1.embeddings.build_service._EMBEDDINGS_PATH", tmp_path / "emb"
        )

        mock_st = MagicMock()
        mock_st.SentenceTransformer.return_value = MagicMock()

        with patch.dict(sys.modules, {"sentence_transformers": mock_st}):
            router._build_embeddings()

        assert router._state["status"] == "error"
        assert router._state["error"] is not None

    def test_erreur_dossier_vide(self, tmp_path, monkeypatch):
        """Erreur si le répertoire textes est vide."""
        from src.api.v1 import router

        texts_dir = tmp_path / "texts"
        texts_dir.mkdir()

        monkeypatch.setattr("src.api.v1.embeddings.build_service._DATA_TEXTS_PATH", texts_dir)
        monkeypatch.setattr(
            "src.api.v1.embeddings.build_service._EMBEDDINGS_PATH", tmp_path / "emb"
        )

        mock_st = MagicMock()
        mock_st.SentenceTransformer.return_value = MagicMock()

        with patch.dict(sys.modules, {"sentence_transformers": mock_st}):
            router._build_embeddings()

        assert router._state["status"] == "error"


# ── _compute_similarity (réel) ────────────────────────────────────────────────


class TestComputeSimilarityInternal:
    """Tests du pipeline _compute_similarity avec de vrais embeddings numpy."""

    def _make_embeddings(self, tmp_path: Path, n: int = 4) -> None:
        """Crée embeddings.npy + mapping.json factices dans tmp_path."""
        rng = np.random.default_rng(42)
        embeds = rng.random((n, 8)).astype(np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = [f"doc-{i:04d}" for i in range(n)]
        mapping = {"docs": docs, "doc_count": n, "model": "test", "built_at": "2026-01-01"}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping), encoding="utf-8")

    def test_succes_produit_csv_et_json(self, tmp_path, monkeypatch):
        """Calcul complet : produit CSV + summary + similarity_pairs.json."""
        from src.api.v1 import router

        self._make_embeddings(tmp_path, n=5)
        monkeypatch.setattr("src.api.v1.similarity.similarity_service._EMBEDDINGS_PATH", tmp_path)

        router._compute_similarity()

        assert router._sim_state["status"] == "done"
        assert (tmp_path / "similarity_pairs.csv").exists()
        assert (tmp_path / "similarity_summary.json").exists()
        assert (tmp_path / "similarity_pairs.json").exists()

    def test_erreur_sans_embeddings(self, tmp_path, monkeypatch):
        """Erreur si embeddings.npy absent."""
        from src.api.v1 import router

        monkeypatch.setattr("src.api.v1.similarity.similarity_service._EMBEDDINGS_PATH", tmp_path)
        router._compute_similarity()

        assert router._sim_state["status"] == "error"

    def test_summary_contient_categories(self, tmp_path, monkeypatch):
        """Le summary JSON contient les 4 catégories exclusives."""
        from src.api.v1 import router

        self._make_embeddings(tmp_path, n=6)
        monkeypatch.setattr("src.api.v1.similarity.similarity_service._EMBEDDINGS_PATH", tmp_path)

        router._compute_similarity()

        summary = json.loads((tmp_path / "similarity_summary.json").read_text())
        total = (
            summary["cat_near_duplicate"]
            + summary["cat_similar"]
            + summary["cat_related"]
            + summary["cat_independent"]
        )
        assert total == 6


# ── get_viz — PCA 2D/3D ───────────────────────────────────────────────────────


class TestGetViz:
    """Tests de l'endpoint /embeddings/viz."""

    def test_viz_avec_embeddings_2d(self, tmp_path, monkeypatch):
        """Retourne la projection PCA 2D (défaut) pour N documents."""
        rng = np.random.default_rng(0)
        embeds = rng.random((5, 8)).astype(np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = [f"doc-{i:04d}" for i in range(5)]
        mapping = {"model": "m", "built_at": "x", "doc_count": 5, "docs": docs}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping))

        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)

        r = client.get("/v1/embeddings/viz")
        assert r.status_code == 200
        data = r.json()
        assert data["dims"] == 2
        assert len(data["points"][0]["coords"]) == 2
        assert data["doc_count"] == 5

    def test_viz_3d(self, tmp_path, monkeypatch):
        """dims=3 retourne des coordonnées à 3 composantes."""
        rng = np.random.default_rng(0)
        embeds = rng.random((5, 8)).astype(np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = [f"doc-{i:04d}" for i in range(5)]
        mapping = {"model": "m", "built_at": "x", "doc_count": 5, "docs": docs}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping))

        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)

        r = client.get("/v1/embeddings/viz?dims=3")
        assert r.status_code == 200
        assert len(r.json()["points"][0]["coords"]) == 3

    def test_viz_dims_invalide(self, tmp_path, monkeypatch):
        """dims hors {2,3} retourne 400."""
        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)
        r = client.get("/v1/embeddings/viz?dims=4")
        assert r.status_code == 400

    def test_viz_sans_embeddings(self, tmp_path, monkeypatch):
        """404 si embeddings non disponibles."""
        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)
        r = client.get("/v1/embeddings/viz")
        assert r.status_code == 404


# ── delete_embedding_docs — suppression effective ─────────────────────────────


class TestDeleteDocsEffective:
    """Tests de suppression effective de documents des embeddings."""

    def test_supprime_un_doc(self, tmp_path, monkeypatch):
        """Supprime correctement un document du jeu d'embeddings."""
        embeds = np.ones((3, 4), dtype=np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = ["doc_a", "doc_b", "doc_c"]
        mapping = {"docs": docs, "doc_count": 3, "model": "m", "built_at": "x"}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping))

        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)

        r = client.request("DELETE", "/v1/embeddings/docs", json={"names": ["doc_b"]})
        assert r.status_code == 200
        data = r.json()
        assert data["deleted"] == 1
        assert data["remaining"] == 2

    def test_supprime_doc_inexistant(self, tmp_path, monkeypatch):
        """Retourne deleted=0 si le doc n'existe pas dans les embeddings."""
        embeds = np.ones((2, 4), dtype=np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = ["doc_a", "doc_b"]
        mapping = {"docs": docs, "doc_count": 2, "model": "m", "built_at": "x"}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping))

        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)

        r = client.request("DELETE", "/v1/embeddings/docs", json={"names": ["doc_inexistant"]})
        assert r.status_code == 200
        assert r.json()["deleted"] == 0


# ── similarity/heatmap — avec embeddings ─────────────────────────────────────


class TestSimilarityHeatmap:
    """Tests du heatmap avec des embeddings réels."""

    def test_heatmap_avec_embeddings(self, tmp_path, monkeypatch):
        """Retourne la matrice cosine + labels pour N docs."""
        rng = np.random.default_rng(7)
        embeds = rng.random((6, 8)).astype(np.float32)
        np.save(tmp_path / "embeddings.npy", embeds)
        docs = [f"doc-{i:04d}" for i in range(6)]
        mapping = {"docs": docs, "doc_count": 6, "model": "m", "built_at": "x"}
        (tmp_path / "mapping.json").write_text(json.dumps(mapping))

        monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)

        r = client.get("/v1/similarity/heatmap?max_docs=4")
        assert r.status_code == 200
        data = r.json()
        assert "z" in data
        assert "labels" in data
        assert data["n"] <= 4


# ── similarity/csv — téléchargement ──────────────────────────────────────────


class TestSimilarityCsvDownload:
    """Tests du téléchargement CSV."""

    def test_csv_disponible(self, tmp_path, monkeypatch):
        """200 + content-type CSV si le fichier existe."""
        csv_content = "score,label,doc_a,doc_b\n0.98,near_duplicate,A,B\n"
        (tmp_path / "similarity_pairs.csv").write_text(csv_content, encoding="utf-8")
        monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)

        r = client.get("/v1/similarity/csv")
        assert r.status_code == 200
        assert "csv" in r.headers.get("content-type", "").lower()


# ── build/compute/cluster — conflit 409 ───────────────────────────────────────


class TestConflict409:
    """Tests des cas de conflit quand un build/calcul est déjà en cours."""

    def test_build_409_si_running(self):
        """409 si un build est déjà en cours."""
        import src.api.v1.router as router_mod

        original = dict(router_mod._state)
        router_mod._state["status"] = "running"
        try:
            r = client.post("/v1/embeddings/build")
            assert r.status_code == 409
        finally:
            router_mod._state.update(original)

    def test_compute_409_si_running(self):
        """409 si un calcul de similarité est déjà en cours."""
        import src.api.v1.router as router_mod

        original = dict(router_mod._sim_state)
        router_mod._sim_state["status"] = "running"
        try:
            r = client.post("/v1/similarity/compute")
            assert r.status_code == 409
        finally:
            router_mod._sim_state.update(original)

    def test_cluster_build_409_si_running(self):
        """409 si un clustering est déjà en cours."""
        import src.api.v1.router as router_mod

        original = dict(router_mod._clust_state)
        router_mod._clust_state["status"] = "running"
        try:
            r = client.post("/v1/clusters/build")
            assert r.status_code == 409
        finally:
            router_mod._clust_state.update(original)


# ── get_processed_text — path traversal ──────────────────────────────────────


class TestProcessedTextSecurity:
    """Tests de la sécurité de l'endpoint processed/{filename}."""

    def test_path_traversal_rejete(self, tmp_path, monkeypatch):
        """400 si le nom de fichier tente un path traversal."""
        monkeypatch.setattr("src.api.v1.router._EMBED_CFG.data_processed_path", tmp_path)
        r = client.get("/v1/embeddings/processed/../secret.txt")
        assert r.status_code in (400, 404)


# ── clusters/* — endpoints sans résultat existant ─────────────────────────────


class TestClustersEndpoints:
    """Tests des endpoints /clusters/* sans résultat de clustering existant."""

    def test_clusters_status_idle(self):
        """GET /v1/clusters/status retourne un statut valide."""
        r = client.get("/v1/clusters/status")
        assert r.status_code == 200
        assert r.json()["status"] in ("idle", "done", "running", "error")

    def test_clusters_result_unavailable(self, tmp_path, monkeypatch):
        """GET /v1/clusters/result retourne available=False si aucun résultat n'existe."""
        monkeypatch.setattr("src.api.v1.router._CLUST_CFG.embeddings_path", tmp_path)
        r = client.get("/v1/clusters/result")
        assert r.status_code == 200
        assert r.json()["available"] is False

    def test_clusters_result_available(self, tmp_path, monkeypatch):
        """GET /v1/clusters/result retourne available=True avec le contenu si le fichier existe."""
        data = {
            "built_at": "x",
            "doc_count": 3,
            "n_clusters": 1,
            "n_noise": 0,
            "clusters": [],
            "noise": [],
        }
        (tmp_path / "clusters.json").write_text(json.dumps(data))
        monkeypatch.setattr("src.api.v1.router._CLUST_CFG.embeddings_path", tmp_path)
        r = client.get("/v1/clusters/result")
        assert r.status_code == 200
        assert r.json()["available"] is True

    def test_clusters_umap_unavailable(self, tmp_path, monkeypatch):
        """GET /v1/clusters/umap retourne available=False si aucun fichier n'existe."""
        monkeypatch.setattr("src.api.v1.router._CLUST_CFG.embeddings_path", tmp_path)
        r = client.get("/v1/clusters/umap")
        assert r.status_code == 200
        assert r.json()["available"] is False

    def test_clusters_build_lance_la_tache(self):
        """POST /v1/clusters/build lance la tâche en fond et répond immédiatement."""
        with patch("src.api.v1.router._CLUST_CFG.build_clusters_fn", return_value=None):
            r = client.post("/v1/clusters/build")
        assert r.status_code in (200, 409)
