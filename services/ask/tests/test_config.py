from src.core.config import Settings


def test_cors_credentials_disabled_with_wildcard_origin():
    """'*' + credentials est interdit (web:S5122) : Starlette renverrait l'origin de la requête."""
    assert Settings(cors_origins="*").cors_allow_credentials is False


def test_cors_credentials_disabled_when_wildcard_mixed_with_explicit_origins():
    assert Settings(cors_origins="http://localhost:3000, *").cors_allow_credentials is False


def test_cors_credentials_enabled_with_explicit_origins():
    settings = Settings(cors_origins="http://localhost:3000,https://app.example.com")
    assert settings.cors_allow_credentials is True
