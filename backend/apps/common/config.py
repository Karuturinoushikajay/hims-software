"""Environment helpers that must stay importable while Django settings load."""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

DEV_SECRET_KEY = "insecure-dev-key"


def resolve_secret_key(*, debug: bool, env_value: str | None) -> str:
    """Require SECRET_KEY when DEBUG is off. Dev may use a local fallback."""
    secret = (env_value or "").strip()
    if not debug and not secret:
        raise ImproperlyConfigured(
            "SECRET_KEY environment variable is required when DEBUG is off."
        )
    return secret or DEV_SECRET_KEY
