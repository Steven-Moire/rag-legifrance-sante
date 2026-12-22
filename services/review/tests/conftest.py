import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_auth_state(tmp_path, monkeypatch):
    """Every test gets its own AUTH_STATE_DIR — never touch a real users.json/log."""
    monkeypatch.setenv("AUTH_STATE_DIR", str(tmp_path / "auth"))
    from review_app.auth import auth_service

    # logging.getLogger() is a process-global registry keyed by name — once
    # _get_security_logger() attaches a RotatingFileHandler pointing at a
    # previous test's tmp_path, `if not log.handlers` short-circuits forever
    # and every later test silently writes to a directory that no longer
    # exists. Strip handlers so each test gets a fresh one bound to its own
    # monkeypatched _SECURITY_LOG_FILE below.
    import logging

    logging.getLogger("review_app.security").handlers.clear()

    monkeypatch.setattr(auth_service, "_AUTH_DIR", tmp_path / "auth")
    monkeypatch.setattr(auth_service, "_USERS_FILE", tmp_path / "auth" / "users.json")
    monkeypatch.setattr(auth_service, "_SECURITY_LOG_FILE", tmp_path / "auth" / "security.log")
    # The anti-bot double-submit delay (default 3.5s) is real production behavior
    # we don't want to slow every test down for — tests exercise the CHALLENGE/
    # SUCCESS state machine directly instead, TOO_FAST is covered separately
    # with an explicit elapsed_sec in test_auth_service.py.
    monkeypatch.setattr(auth_service, "_MIN_SUBMIT_SEC", 0.0)
    auth_service.reset_state_for_testing()
    yield
    auth_service.reset_state_for_testing()


@pytest.fixture(autouse=True)
def _isolated_data_paths(tmp_path, monkeypatch):
    """Every test gets its own candidates/state/audit JSON files — never touch real data/."""
    from review_app.api.v1.recommendations import io_service, service

    audit_path = tmp_path / "data" / "audit_trail.json"
    monkeypatch.setattr(io_service, "_CANDIDATES_PATH", tmp_path / "data" / "candidates.json")
    monkeypatch.setattr(io_service, "_STATE_PATH", tmp_path / "data" / "review_state.json")
    monkeypatch.setattr(io_service, "_AUDIT_PATH", audit_path)
    monkeypatch.setattr(io_service, "AUDIT_PATH", audit_path)
    # service.py did `from io_service import AUDIT_PATH` — a value snapshot
    # taken once at first import, not a live reference. audit_router.py reads
    # it via rec.AUDIT_PATH (rec = app.state.rec = this service module), so
    # patching io_service alone leaves that call site pointed at whatever
    # tmp_path was current the first time any test imported this module.
    monkeypatch.setattr(service, "AUDIT_PATH", audit_path)


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "csrf_token field not found in login form"
    return m.group(1)


@pytest.fixture
def client(monkeypatch):
    """Unauthenticated TestClient wired to the full app."""
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "admin-pass-1234")
    monkeypatch.setenv("INITIAL_USER_PASSWORD", "user-pass-1234")
    from review_app.main import app

    return TestClient(app)


@pytest.fixture
def auth_client(client):
    """TestClient with an authenticated admin session (double-attempt login)."""

    def _login():
        form_page = client.get("/login")
        csrf = _extract_csrf(form_page.text)
        client.post(
            "/login",
            data={
                "username": "admin",
                "password": "admin-pass-1234",
                "csrf_token": csrf,
                "next": "",
            },
            follow_redirects=False,
        )

    _login()
    _login()
    return client
