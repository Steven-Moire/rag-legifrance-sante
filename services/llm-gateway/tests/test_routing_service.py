"""Politique de routage — matrice sensibilité × configuration × ZERO_CLOUD."""

import pytest

from src.api.v1.chat.routing_service import RoutingError, RoutingPolicy, choose_provider

BOTH = frozenset({"ollama", "anthropic"})


def _policy(
    configured: frozenset[str] = BOTH,
    allowed: frozenset[str] = BOTH,
    zero_cloud: bool = False,
    public_provider: str = "anthropic",
) -> RoutingPolicy:
    """Politique de test (les deux fournisseurs configurés et autorisés par défaut)."""
    return RoutingPolicy(configured, allowed, zero_cloud, public_provider)


def test_sensitive_by_default_goes_local() -> None:
    """Une requête sensible ne part jamais vers le cloud, même s'il est configuré."""
    assert choose_provider(_policy(), "sensitive", None) == "ollama"


def test_public_prefers_public_provider() -> None:
    """Une requête publique va vers PUBLIC_PROVIDER."""
    assert choose_provider(_policy(), "public", None) == "anthropic"


def test_public_falls_back_to_local_when_cloud_missing() -> None:
    """Sans Claude configuré, une requête publique retombe sur le local."""
    assert choose_provider(_policy(configured=frozenset({"ollama"})), "public", None) == "ollama"


def test_public_falls_back_to_cloud_when_public_provider_unavailable() -> None:
    """PUBLIC_PROVIDER indisponible et pas de local : un cloud candidat est choisi."""
    policy = _policy(configured=frozenset({"anthropic"}), public_provider="ollama")
    assert choose_provider(policy, "public", None) == "anthropic"


def test_zero_cloud_keeps_public_request_local() -> None:
    """ZERO_CLOUD l'emporte sur la sensibilité déclarée."""
    assert choose_provider(_policy(zero_cloud=True), "public", None) == "ollama"


def test_sensitive_without_local_is_503() -> None:
    """Sensible et seulement du cloud configuré : 503, pas de bascule vers le cloud."""
    with pytest.raises(RoutingError) as exc:
        choose_provider(_policy(configured=frozenset({"anthropic"})), "sensitive", None)
    assert exc.value.status_code == 503


def test_nothing_configured_is_503() -> None:
    """Aucun fournisseur configuré : 503 explicite."""
    with pytest.raises(RoutingError) as exc:
        choose_provider(_policy(configured=frozenset()), "public", None)
    assert exc.value.status_code == 503
    assert "aucun" in exc.value.detail


def test_requested_provider_is_honoured() -> None:
    """Un fournisseur demandé et autorisé est utilisé tel quel."""
    assert choose_provider(_policy(), "public", "ollama") == "ollama"


@pytest.mark.parametrize(
    ("policy", "sensitivity", "reason"),
    [
        (_policy(configured=frozenset({"ollama"})), "public", "non configuré"),
        (_policy(allowed=frozenset({"ollama"})), "public", "ALLOWED_PROVIDERS"),
        (_policy(zero_cloud=True), "public", "ZERO_CLOUD"),
        # Cas réel : avec ZERO_CLOUD, router.py n'instancie pas Claude.
        (_policy(configured=frozenset({"ollama"}), zero_cloud=True), "public", "ZERO_CLOUD"),
        (_policy(), "sensitive", "données sensibles"),
    ],
)
def test_requested_cloud_refused_with_reason(
    policy: RoutingPolicy, sensitivity: str, reason: str
) -> None:
    """Un fournisseur demandé hors politique : 403 avec le motif, jamais de substitution."""
    with pytest.raises(RoutingError) as exc:
        choose_provider(policy, sensitivity, "anthropic")
    assert exc.value.status_code == 403
    assert reason in exc.value.detail
