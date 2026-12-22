"""Tests ml-inference-service — health, endpoints sans fichiers, fonctions pures.

Les tâches asynchrones lourdes (_build_embeddings, _compute_similarity) sont
mockées pour éviter de charger le modèle ML pendant les tests.
"""

import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.v1.router import _clean_text
from src.main import app

client = TestClient(app)


# ── Health ─────────────────────────────────────────────────────────────────────


def test_health():
    """GET /v1/health retourne 200 avec le statut healthy et le nom du service."""
    r = client.get("/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"
    assert r.json()["service"] == "ml-inference-service"


# ── Embeddings — état (pas de fichiers nécessaires) ───────────────────────────


def test_embeddings_status_idle():
    """GET /v1/embeddings/status retourne 200 avec un statut valide et une progression."""
    r = client.get("/v1/embeddings/status")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("idle", "done", "running", "error")
    assert "progress" in data


def test_embeddings_info_unavailable(tmp_path, monkeypatch):
    """GET /v1/embeddings/info retourne available=False si aucun embedding n'existe."""
    monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/embeddings/info")
    assert r.status_code == 200
    assert r.json()["available"] is False


def test_embeddings_info_available(tmp_path, monkeypatch):
    """GET /v1/embeddings/info retourne available=True avec les métadonnées si le jeu existe."""
    import numpy as np

    npy = tmp_path / "embeddings.npy"
    np.save(str(npy), np.zeros((3, 4), dtype=np.float32))
    mapping = {
        "model": "test-model",
        "built_at": "2026-01-01T00:00:00",
        "doc_count": 3,
        "docs": ["doc-a", "doc-b", "doc-c"],
    }
    (tmp_path / "mapping.json").write_text(json.dumps(mapping))
    monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/embeddings/info")
    assert r.status_code == 200
    data = r.json()
    assert data["available"] is True
    assert data["doc_count"] == 3


def test_embeddings_build_returns_immediately():
    """POST /v1/embeddings/build lance la tâche en fond et répond immédiatement."""
    with patch("src.api.v1.router._EMBED_CFG.build_embeddings_fn", return_value=None):
        r = client.post("/v1/embeddings/build")
    assert r.status_code in (200, 409)


def test_embeddings_processed_not_found(tmp_path, monkeypatch):
    """GET du texte processed d'un fichier inexistant retourne 404."""
    monkeypatch.setattr("src.api.v1.embeddings.build_service._DATA_PROCESSED_PATH", tmp_path)
    monkeypatch.setattr("src.api.v1.router._EMBED_CFG.data_processed_path", tmp_path)
    r = client.get("/v1/embeddings/processed/fichier_inexistant.txt")
    assert r.status_code == 404


def test_embeddings_processed_available(tmp_path, monkeypatch):
    """GET du texte processed d'un fichier existant retourne 200 avec le word_count."""
    (tmp_path / "test_doc.txt").write_text("Exemple de contenu nettoyé.", encoding="utf-8")
    monkeypatch.setattr("src.api.v1.router._EMBED_CFG.data_processed_path", tmp_path)
    r = client.get("/v1/embeddings/processed/test_doc.txt")
    assert r.status_code == 200
    assert "word_count" in r.json()


def test_delete_docs_empty_list():
    """DELETE /v1/embeddings/docs avec une liste de noms vide retourne 400."""
    r = client.request("DELETE", "/v1/embeddings/docs", json={"names": []})
    assert r.status_code == 400


def test_delete_docs_not_available(tmp_path, monkeypatch):
    """DELETE /v1/embeddings/docs retourne 404 si aucun jeu d'embeddings n'existe."""
    monkeypatch.setattr("src.api.v1.router._EMBED_CFG.embeddings_path", tmp_path)
    r = client.request("DELETE", "/v1/embeddings/docs", json={"names": ["test.txt"]})
    assert r.status_code == 404


# ── Similarity ─────────────────────────────────────────────────────────────────


def test_similarity_status_idle():
    """GET /v1/similarity/status retourne 200 avec un statut valide."""
    r = client.get("/v1/similarity/status")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("idle", "done", "running", "error")


def test_similarity_compute_returns_immediately():
    """POST /v1/similarity/compute lance le calcul en fond et répond immédiatement."""
    with patch("src.api.v1.router._SIM_CFG.compute_similarity_fn", return_value=None):
        r = client.post("/v1/similarity/compute")
    assert r.status_code in (200, 409)


def test_similarity_pairs_no_file(tmp_path, monkeypatch):
    """GET /v1/similarity/pairs retourne available=False si aucun fichier de paires n'existe."""
    monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/similarity/pairs")
    assert r.status_code == 200
    assert r.json()["available"] is False


def test_similarity_pairs_with_file(tmp_path, monkeypatch):
    """GET /v1/similarity/pairs retourne les paires quand le fichier existe."""
    pairs = [{"doc_a": "doc-a", "doc_b": "doc-b", "score": 0.98, "label": "near_duplicate"}]
    (tmp_path / "similarity_pairs.json").write_text(json.dumps(pairs))
    (tmp_path / "similarity_summary.json").write_text(json.dumps({"pair_count": 1}))
    monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/similarity/pairs")
    assert r.status_code == 200
    data = r.json()
    assert data["available"] is True
    assert len(data["pairs"]) == 1


def test_similarity_pairs_filter_label(tmp_path, monkeypatch):
    """Le filtre label ne retourne que les paires du label demandé."""
    pairs = [
        {"doc_a": "doc-a", "doc_b": "doc-b", "score": 0.98, "label": "near_duplicate"},
        {"doc_a": "doc-c", "doc_b": "doc-d", "score": 0.90, "label": "similar"},
    ]
    (tmp_path / "similarity_pairs.json").write_text(json.dumps(pairs))
    (tmp_path / "similarity_summary.json").write_text(json.dumps({}))
    monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/similarity/pairs?label=near_duplicate")
    assert r.status_code == 200
    assert all(p["label"] == "near_duplicate" for p in r.json()["pairs"])


def test_similarity_heatmap_not_available(tmp_path, monkeypatch):
    """GET /v1/similarity/heatmap retourne 404 si aucun embedding n'existe."""
    monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/similarity/heatmap")
    assert r.status_code == 404


def test_similarity_csv_not_available(tmp_path, monkeypatch):
    """GET /v1/similarity/csv retourne 404 si le CSV n'a pas encore été généré."""
    monkeypatch.setattr("src.api.v1.router._SIM_CFG.embeddings_path", tmp_path)
    r = client.get("/v1/similarity/csv")
    assert r.status_code == 404


# ── _clean_text — fonction pure ────────────────────────────────────────────────


def test_clean_text_empty():
    """Un texte vide retourne une chaîne vide."""
    assert _clean_text("") == ""


def test_clean_text_normalizes_content():
    """Le contenu réel est préservé après nettoyage."""
    text = "Première ligne.\nDeuxième ligne : détail."
    result = _clean_text(text)
    assert "Première" in result
    assert "détail" in result


def test_clean_text_compresses_triple_newlines():
    """Les séquences de 3+ newlines sont compressées en 2."""
    text = "Ligne 1.\n\n\n\nLigne 2."
    result = _clean_text(text)
    assert "\n\n\n" not in result


# ── Encode endpoint ───────────────────────────────────────────────────────────


def test_encode_liste_vide():
    """POST /encode avec liste vide → 200 et vecteurs vides."""
    from src.api.v1.embeddings import encode_service

    with patch.object(encode_service, "_get_encode_model") as mock_model:
        mock_model.return_value.encode.return_value = __import__("numpy").array([])
        r = client.post("/v1/embeddings/encode", json={"texts": []})
    assert r.status_code == 200
    assert r.json()["vectors"] == []
    assert r.json()["count"] == 0


def test_encode_textes_ok():
    """POST /encode avec 2 textes → 2 vecteurs retournés."""
    from unittest.mock import MagicMock

    import numpy as np

    from src.api.v1.embeddings import encode_service

    fake_vecs = np.array([[0.1] * 4, [0.2] * 4], dtype="float32")
    mock_model = MagicMock()
    mock_model.encode.return_value = fake_vecs

    with patch.object(encode_service, "_get_encode_model", return_value=mock_model):
        r = client.post(
            "/v1/embeddings/encode",
            json={"texts": ["objectif", "nettoyage"], "prefix": "query"},
        )
    assert r.status_code == 200
    d = r.json()
    assert d["count"] == 2
    assert len(d["vectors"]) == 2
    assert len(d["vectors"][0]) == 4


def test_encode_trop_de_textes():
    """POST /encode avec > 500 textes → 400."""
    from src.api.v1.embeddings import encode_service

    textes = [f"section {i}" for i in range(501)]
    with patch.object(encode_service, "_get_encode_model"):
        r = client.post("/v1/embeddings/encode", json={"texts": textes})
    assert r.status_code == 400
