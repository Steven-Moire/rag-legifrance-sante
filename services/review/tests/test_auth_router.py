import re

from fastapi.testclient import TestClient


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "csrf_token field not found in login form"
    return m.group(1)


def _login(client: TestClient, username: str, password: str, extra_form: dict | None = None):
    form_page = client.get("/login")
    csrf = _extract_csrf(form_page.text)
    payload = {"username": username, "password": password, "csrf_token": csrf, "next": ""}
    payload.update(extra_form or {})
    return client.post("/login", data=payload, follow_redirects=False)


class TestLoginForm:
    def test_login_form_renders(self, client):
        resp = client.get("/login")
        assert resp.status_code == 200
        assert "csrf_token" in resp.text

    def test_already_authenticated_redirects_away_from_login(self, auth_client):
        resp = auth_client.get("/login", follow_redirects=False)
        assert resp.status_code == 303


class TestLoginSubmit:
    def test_rejects_missing_csrf_token(self, client):
        resp = client.post(
            "/login",
            data={"username": "admin", "password": "x", "csrf_token": "bogus"},
        )
        assert resp.status_code == 403

    def test_first_attempt_shows_challenge_message(self, client):
        resp = _login(client, "admin", "admin-pass-1234")
        assert resp.status_code == 200
        assert "Première tentative" in resp.text or "patientez" in resp.text

    def test_second_attempt_succeeds_and_redirects(self, client):
        _login(client, "admin", "admin-pass-1234")
        resp = _login(client, "admin", "admin-pass-1234")
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"

    def test_invalid_password_shows_generic_error(self, client):
        resp = _login(client, "admin", "totally-wrong")
        assert resp.status_code == 200
        assert "incorrect" in resp.text.lower()

    def test_open_redirect_via_next_param_is_blocked(self, client):
        _login(client, "admin", "admin-pass-1234")
        resp = _login(
            client, "admin", "admin-pass-1234", extra_form={"next": "https://evil.example.com"}
        )
        # unsafe absolute-scheme next must never be honored — falls back to "/"
        assert resp.headers["location"] == "/"

    def test_safe_relative_next_param_is_honored(self, client):
        _login(client, "admin", "admin-pass-1234")
        resp = _login(client, "admin", "admin-pass-1234", extra_form={"next": "audit-trail"})
        assert resp.headers["location"] == "/audit-trail"


class TestProtectedRoutesRequireLogin:
    def test_root_redirects_to_login_when_unauthenticated(self, client):
        resp = client.get("/", follow_redirects=False)
        assert resp.status_code == 303
        assert "/login" in resp.headers["location"]

    def test_root_accessible_after_login(self, auth_client):
        resp = auth_client.get("/")
        assert resp.status_code == 200


class TestLogout:
    def test_logout_clears_session(self, auth_client):
        auth_client.get("/logout")
        resp = auth_client.get("/", follow_redirects=False)
        assert resp.status_code == 303


class TestHeartbeat:
    def test_heartbeat_without_session_returns_401(self, client):
        resp = client.post("/heartbeat")
        assert resp.status_code == 401

    def test_heartbeat_with_session_returns_ok(self, auth_client):
        resp = auth_client.post("/heartbeat")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_force_logout_clears_session(self, auth_client):
        # event/reason are plain query params on this endpoint (no Form()/Body()
        # annotation), not form-encoded body fields.
        resp = auth_client.post(
            "/heartbeat", params={"event": "force_logout", "reason": "inactivity"}
        )
        assert resp.json()["status"] == "logged_out"
        resp2 = auth_client.get("/", follow_redirects=False)
        assert resp2.status_code == 303
