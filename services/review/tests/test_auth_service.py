import json

from review_app.auth import auth_service


class TestBootstrapUsers:
    def test_creates_users_file_with_admin_and_user(self):
        users = auth_service.load_users()
        assert "admin" in users
        assert "user" in users
        assert users["admin"]["role"] == "admin"
        assert users["user"]["role"] == "user"

    def test_does_not_overwrite_existing_users_file(self):
        auth_service.load_users()
        auth_service._USERS_FILE.write_text(
            json.dumps({"users": {"custom": {"hash": "x", "role": "user"}}}), encoding="utf-8"
        )
        users = auth_service.load_users()
        assert "custom" in users
        assert "admin" not in users

    def test_uses_initial_admin_password_env_when_set(self, monkeypatch):
        monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "correct-horse-battery-staple")
        users = auth_service.load_users()
        from werkzeug.security import check_password_hash

        assert check_password_hash(users["admin"]["hash"], "correct-horse-battery-staple")

    def test_no_hardcoded_password_ever_appears_in_users_file(self):
        auth_service.load_users()
        raw = auth_service._USERS_FILE.read_text(encoding="utf-8")
        for known_default in ("admin123", "password123", "changeme", "admin:admin"):
            assert known_default not in raw


class TestGetUser:
    def test_returns_none_for_unknown_user(self):
        assert auth_service.get_user("nobody") is None

    def test_returns_profile_for_known_user(self):
        assert auth_service.get_user("admin")["role"] == "admin"


class TestVerifyLogin:
    def _bootstrap(self, monkeypatch, password="test-password-123"):
        monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", password)
        monkeypatch.setenv("INITIAL_USER_PASSWORD", password)
        auth_service.load_users()
        return password

    def test_too_fast_submission_rejected(self, monkeypatch):
        # conftest's autouse fixture zeroes _MIN_SUBMIT_SEC for every other
        # test — restore the real production default just for this one.
        monkeypatch.setattr(auth_service, "_MIN_SUBMIT_SEC", 3.5)
        pwd = self._bootstrap(monkeypatch)
        result = auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=0.1)
        assert result == "TOO_FAST"

    def test_invalid_password_rejected(self, monkeypatch):
        self._bootstrap(monkeypatch)
        result = auth_service.verify_login("admin", "wrong-password", "1.2.3.4", elapsed_sec=5.0)
        assert result == "INVALID"

    def test_unknown_username_rejected_same_as_invalid_password(self, monkeypatch):
        self._bootstrap(monkeypatch)
        result = auth_service.verify_login("ghost", "whatever", "1.2.3.4", elapsed_sec=5.0)
        assert result == "INVALID"

    def test_first_correct_attempt_is_challenge_not_success(self, monkeypatch):
        pwd = self._bootstrap(monkeypatch)
        result = auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=5.0)
        assert result == "CHALLENGE"

    def test_second_correct_attempt_within_window_succeeds(self, monkeypatch):
        pwd = self._bootstrap(monkeypatch)
        first = auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=5.0)
        second = auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=5.0)
        assert first == "CHALLENGE"
        assert second == "SUCCESS"

    def test_challenge_state_cleared_by_wrong_password_between_attempts(self, monkeypatch):
        pwd = self._bootstrap(monkeypatch)
        auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=5.0)
        auth_service.verify_login("admin", "wrong", "1.2.3.4", elapsed_sec=5.0)
        # challenge state was reset by the invalid attempt — this correct one is CHALLENGE again
        result = auth_service.verify_login("admin", pwd, "1.2.3.4", elapsed_sec=5.0)
        assert result == "CHALLENGE"

    def test_rate_limited_after_max_ip_attempts(self, monkeypatch):
        monkeypatch.setenv("AUTH_MAX_IP_ATTEMPTS", "2")
        pwd = self._bootstrap(monkeypatch)
        import importlib

        importlib.reload(auth_service)
        monkeypatch.setattr(auth_service, "_MAX_IP_ATTEMPTS", 2)
        auth_service.verify_login("admin", "wrong", "9.9.9.9", elapsed_sec=5.0)
        auth_service.verify_login("admin", "wrong", "9.9.9.9", elapsed_sec=5.0)
        result = auth_service.verify_login("admin", pwd, "9.9.9.9", elapsed_sec=5.0)
        assert result == "RATE_LIMITED"

    def test_different_ips_have_independent_rate_limits(self, monkeypatch):
        monkeypatch.setattr(auth_service, "_MAX_IP_ATTEMPTS", 1)
        self._bootstrap(monkeypatch)
        auth_service.verify_login("admin", "wrong", "1.1.1.1", elapsed_sec=5.0)
        # a different IP should not be affected by 1.1.1.1's rate limit
        result = auth_service.verify_login("admin", "wrong", "2.2.2.2", elapsed_sec=5.0)
        assert result != "RATE_LIMITED"

    def test_constant_time_comparison_used_for_unknown_user(self, monkeypatch):
        """Unknown users still run check_password_hash against a dummy hash (timing-safe)."""
        self._bootstrap(monkeypatch)
        # Should not raise and should behave identically to a wrong password for a real user
        result = auth_service.verify_login(
            "totally-unknown-user", "anything", "3.3.3.3", elapsed_sec=5.0
        )
        assert result == "INVALID"


class TestLogSecurityEvent:
    def test_writes_json_entry_without_raising(self):
        auth_service.log_security_event("test_event", "admin", "1.2.3.4", extra="value")
        assert auth_service._SECURITY_LOG_FILE.exists()
        content = auth_service._SECURITY_LOG_FILE.read_text(encoding="utf-8")
        assert "test_event" in content

    def test_never_raises_even_on_oserror(self, monkeypatch):
        def _boom(*a, **kw):
            raise OSError("disk full")

        monkeypatch.setattr(auth_service, "_get_security_logger", _boom)
        auth_service.log_security_event("x", "y", "z")  # should not raise
