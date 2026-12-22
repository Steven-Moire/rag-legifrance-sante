"""Choix du fournisseur pour une requête — fonction pure, sans appel réseau.

Règles, dans l'ordre (la première qui s'applique gagne) :
1. Candidats = fournisseurs configurés ∩ liste blanche ALLOWED_PROVIDERS.
2. ZERO_CLOUD : retire tout fournisseur cloud.
3. sensitivity="sensitive" (défaut) : retire tout fournisseur cloud.
4. Fournisseur explicitement demandé : accepté s'il est candidat, sinon 403
   (jamais remplacé en silence par un autre).
5. Sinon : "public" -> PUBLIC_PROVIDER s'il est candidat, puis un local,
   puis un cloud ; "sensitive" -> un local. Aucun candidat -> 503.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.api.v1.chat.chat_model import CLOUD_PROVIDERS, LOCAL_PROVIDERS


class RoutingError(Exception):
    """Aucun fournisseur autorisé pour cette requête."""

    def __init__(self, status_code: int, detail: str) -> None:
        """status_code : 403 (refus de politique) ou 503 (rien de configuré)."""
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class RoutingPolicy:
    """Configuration de routage (issue de chat_config, injectée par router.py)."""

    configured: frozenset[str]
    allowed: frozenset[str]
    zero_cloud: bool
    public_provider: str


def choose_provider(policy: RoutingPolicy, sensitivity: str, requested: str | None) -> str:
    """Retourne le nom du fournisseur à utiliser, ou lève RoutingError."""
    candidates = set(policy.configured & policy.allowed)
    if policy.zero_cloud:
        candidates -= CLOUD_PROVIDERS
    if sensitivity == "sensitive":
        candidates -= CLOUD_PROVIDERS

    if requested is not None:
        if requested in candidates:
            return requested
        reason = _refusal_reason(policy, sensitivity, requested)
        raise RoutingError(403, f"Fournisseur '{requested}' refusé : {reason}.")

    ordered = sorted(LOCAL_PROVIDERS & candidates) + sorted(CLOUD_PROVIDERS & candidates)
    if sensitivity == "public" and policy.public_provider in candidates:
        return policy.public_provider
    if ordered:
        return ordered[0]
    raise RoutingError(
        503,
        "Aucun fournisseur disponible pour cette requête "
        f"(sensibilité '{sensitivity}', configurés : {sorted(policy.configured) or 'aucun'}).",
    )


def _refusal_reason(policy: RoutingPolicy, sensitivity: str, requested: str) -> str:
    """Explique pourquoi un fournisseur demandé est refusé (premier motif applicable)."""
    # ZERO_CLOUD d'abord : interdiction absolue, et router.py n'instancie alors
    # même pas le fournisseur cloud (il serait sinon signalé « non configuré »).
    if requested in CLOUD_PROVIDERS and policy.zero_cloud:
        return "ZERO_CLOUD actif"
    if requested not in policy.configured:
        return "non configuré"
    if requested not in policy.allowed:
        return "absent de ALLOWED_PROVIDERS"
    return "données sensibles : fournisseur cloud interdit"
