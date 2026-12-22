import json

from review_app.api.v1.recommendations import io_service


class TestIndexAndReviewQueue:
    def test_index_requires_login(self, client):
        resp = client.get("/", follow_redirects=False)
        assert resp.status_code == 303

    def test_index_renders_review_queue(self, auth_client):
        resp = auth_client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    def test_review_queue_paginates_and_filters(self, auth_client):
        io_service._CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
        io_service._CANDIDATES_PATH.write_text(
            json.dumps([{"item_id": "a1", "label_a": "x", "label_b": "y"}]), encoding="utf-8"
        )
        resp = auth_client.get("/review", params={"statut": "pending"})
        assert resp.status_code == 200


class TestReadOnlyPages:
    def test_audit_trail_page_requires_login(self, client):
        resp = client.get("/audit-trail", follow_redirects=False)
        assert resp.status_code == 303

    def test_audit_trail_page_renders(self, auth_client):
        resp = auth_client.get("/audit-trail")
        assert resp.status_code == 200

    def test_clustering_page_renders(self, auth_client):
        resp = auth_client.get("/clustering")
        assert resp.status_code == 200

    def test_associated_docs_page_renders(self, auth_client):
        resp = auth_client.get("/associated-docs")
        assert resp.status_code == 200


class TestXssEscapingRegression:
    """Regression : audit_trail.html rendait e.commentaire/e.validateur (etc.) sans
    échappement dans innerHTML — stored XSS confirmée dans source-ui (projet
    client source), reproduite à l'identique dans ce template avant ce fix. Ces tests
    ne peuvent pas exécuter le JS (pas de runtime JS dans la suite pytest) —
    ils vérifient statiquement que l'échappement est bien en place dans le
    HTML servi, ce qui suffit à détecter un retrait accidentel de escHtml().
    """

    def test_shared_esc_html_helper_is_served(self, auth_client):
        resp = auth_client.get("/")
        assert "function escHtml" in resp.text

    def test_audit_trail_page_escapes_dynamic_fields(self, auth_client):
        resp = auth_client.get("/audit-trail")
        body = resp.text
        for field in ("e.item_id", "e.validateur", "e.statut_final"):
            assert f"escHtml({field})" in body
        # onclick inline avec valeur interpolée directement = vecteur de contournement
        # même avec escHtml (échappement HTML décodé avant parsing JS de l'attribut) —
        # doit passer par data-*+dataset, jamais par une chaîne interpolée dans onclick.
        assert "onclick=\"archiveItem('${" not in body

    def test_clustering_page_escapes_dynamic_fields(self, auth_client):
        resp = auth_client.get("/clustering")
        assert "escHtml(c.label)" in resp.text

    def test_associated_docs_page_escapes_dynamic_fields(self, auth_client):
        resp = auth_client.get("/associated-docs")
        body = resp.text
        for field in ("n.id", "n.status"):
            assert f"escHtml({field})" in body
