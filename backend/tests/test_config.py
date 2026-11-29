"""Startup validation of security-sensitive settings."""

import pytest

from app.core.config import DEFAULT_JWT_SECRET, Settings


@pytest.mark.parametrize(
    "secret",
    [DEFAULT_JWT_SECRET, "replace-this-with-a-long-random-secret", "too-short"],
)
def test_production_rejects_placeholder_or_short_secrets(secret: str) -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret=secret).validate_for_runtime()


def test_production_accepts_strong_secret_and_development_allows_default() -> None:
    Settings(app_env="production", jwt_secret="a" * 64).validate_for_runtime()
    Settings(app_env="development", jwt_secret=DEFAULT_JWT_SECRET).validate_for_runtime()
