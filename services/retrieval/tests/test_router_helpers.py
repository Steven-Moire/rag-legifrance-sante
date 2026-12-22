"""Tests ml-inference-service — fonctions helper pures : clean_text, label, vectorize, tfidf."""

import json
from unittest.mock import MagicMock, patch

import numpy as np

from src.api.v1.clustering.cluster_keywords_utils import (
    _cluster_tfidf,
    _coherence_score,
    _tokenize,
)
from src.api.v1.router import _clean_text, _label, _save_embeddings, _vectorize_doc

# ── _clean_text ─────────────────────────────────────────────────────────────────


class TestCleanText:
    """Vérifie le comportement du placeholder de nettoyage de texte."""

    def test_texte_vide(self):
        """Texte vide → chaîne vide."""
        assert _clean_text("") == ""

    def test_preserve_contenu(self):
        """Le contenu réel n'est pas altéré."""
        text = "Première phrase.\nDeuxième phrase avec des détails."
        result = _clean_text(text)
        assert "Première phrase" in result
        assert "détails" in result

    def test_triple_newlines_compresses(self):
        """Les séquences de 3+ newlines sont compressées en 2."""
        text = "Ligne 1.\n\n\n\nLigne 2."
        result = _clean_text(text)
        assert "\n\n\n" not in result

    def test_skip_lines_extension_point(self, monkeypatch):
        """Une ligne ajoutée à _SKIP_LINES est retirée du résultat."""
        import src.api.v1.embeddings.text_cleanup_utils as tcu

        monkeypatch.setattr(tcu, "_SKIP_LINES", frozenset({"EN-TETE REPETE"}))
        text = "EN-TETE REPETE\nContenu réel du document."
        result = tcu._clean_text(text)
        assert "EN-TETE REPETE" not in result
        assert "Contenu réel" in result


# ── _label ────────────────────────────────────────────────────────────────────


class TestLabel:
    """Vérifie la classification des scores de similarité."""

    def test_near_duplicate(self):
        """Un score très élevé (0.98) est classé 'near_duplicate'."""
        assert _label(0.98) == "near_duplicate"

    def test_similar(self):
        """Un score de 0.90 est classé 'similar'."""
        assert _label(0.90) == "similar"

    def test_related(self):
        """Un score de 0.75 est classé 'related'."""
        assert _label(0.75) == "related"

    def test_seuil_near_duplicate_exact(self):
        """Le score exactement au seuil near_duplicate (0.97) est classé 'near_duplicate'."""
        assert _label(0.97) == "near_duplicate"

    def test_seuil_similar_exact(self):
        """Le score exactement au seuil similar (0.85) est classé 'similar'."""
        assert _label(0.85) == "similar"


# ── _vectorize_doc ────────────────────────────────────────────────────────────


class TestVectorizeDoc:
    """Tests de la vectorisation d'un document."""

    def test_texte_vide(self):
        """Texte vide → vecteur zéro de la bonne dimension."""
        mock_model = MagicMock()
        mock_model.get_sentence_embedding_dimension.return_value = 4
        result = _vectorize_doc(mock_model, "")
        assert result.shape == (4,)
        assert np.all(result == 0)

    def test_texte_court(self):
        """Texte court → 1 seul chunk encodé."""
        mock_model = MagicMock()
        mock_model.encode.return_value = np.array([[0.1, 0.2, 0.3, 0.4]], dtype=np.float32)
        result = _vectorize_doc(mock_model, "quelques mots de test")
        assert result.shape == (4,)
        mock_model.encode.assert_called_once()

    def test_texte_long_plusieurs_chunks(self):
        """Texte > 200 mots → plusieurs chunks, moyenne retournée."""
        mock_model = MagicMock()
        mock_model.encode.return_value = np.ones((3, 4), dtype=np.float32)
        text = " ".join(["mot"] * 400)
        result = _vectorize_doc(mock_model, text)
        assert result.shape == (4,)
        assert np.allclose(result, 1.0)


# ── _save_embeddings ──────────────────────────────────────────────────────────


class TestSaveEmbeddings:
    """Tests de la sauvegarde des embeddings sur disque."""

    def test_cree_npy_et_mapping(self, tmp_path):
        """Crée embeddings.npy et mapping.json dans le répertoire cible."""
        with patch("src.api.v1.embeddings.build_service._EMBEDDINGS_PATH", tmp_path):
            vecs = [np.zeros(4, dtype=np.float32), np.ones(4, dtype=np.float32)]
            result = _save_embeddings(vecs, ["doc_a", "doc_b"])

        assert (tmp_path / "embeddings.npy").exists()
        assert (tmp_path / "mapping.json").exists()
        assert result["doc_count"] == 2
        assert result["model"] is not None

    def test_mapping_contient_docs(self, tmp_path):
        """Le mapping.json contient la liste des documents."""
        with patch("src.api.v1.embeddings.build_service._EMBEDDINGS_PATH", tmp_path):
            _save_embeddings([np.zeros(4, dtype=np.float32)], ["doc-0001"])

        mapping = json.loads((tmp_path / "mapping.json").read_text())
        assert "doc-0001" in mapping["docs"]


# ── clustering — _tokenize / _cluster_tfidf / _coherence_score ───────────────


class TestTokenize:
    """Vérifie la tokenisation utilisée pour le c-TF-IDF."""

    def test_ignore_mots_courts(self):
        """Les tokens < 3 caractères sont ignorés."""
        assert _tokenize("un ab abc abcd") == ["abc", "abcd"]

    def test_minuscules(self):
        """Les tokens sont mis en minuscules."""
        assert _tokenize("FACTURE Client") == ["facture", "client"]


class TestClusterTfidf:
    """Vérifie l'extraction de mots-clés discriminants c-TF-IDF."""

    def test_cluster_sans_texte(self):
        """Un cluster sans texte retourne une liste vide."""
        assert _cluster_tfidf([""], [[""]]) == []

    def test_mot_discriminant_remonte(self):
        """Un mot présent uniquement dans le cluster cible remonte dans les top mots."""
        cluster_texts = ["facture facture facture client"]
        all_texts = [
            ["facture facture facture client"],
            ["contrat contrat client"],
        ]
        keywords = _cluster_tfidf(cluster_texts, all_texts)
        assert "FACTURE" in keywords


class TestCoherenceScore:
    """Vérifie le score de cohérence basé sur les doc_ids d'un cluster."""

    def test_cluster_vide(self):
        """Un cluster vide retourne un score de 0."""
        assert _coherence_score([]) == 0.0

    def test_mot_partage_detecte(self):
        """Un mot partagé par tous les doc_ids donne un score de 1.0."""
        score = _coherence_score(["invoice-001", "invoice-002", "invoice-003"])
        assert score == 1.0

    def test_aucun_mot_partage(self):
        """Des doc_ids sans mot commun donnent un score bas."""
        score = _coherence_score(["alpha-1", "beta-2", "gamma-3"])
        assert score < 1.0
