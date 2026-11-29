"""Environment-backed application settings."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

DEFAULT_JWT_SECRET = "local-development-secret-change-me"
MIN_PRODUCTION_SECRET_BYTES = 32


@dataclass(frozen=True)
class Settings:
    """Settings shared by the API, database, and authentication layer."""

    app_env: str = os.getenv("APP_ENV", "development").strip().casefold()
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./c9_draft_scout.db")
    jwt_secret: str = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    )
    jwt_algorithm: str = "HS256"

    def validate_for_runtime(self) -> None:
        """Refuse to serve production traffic with a placeholder or short JWT secret."""
        if self.app_env != "production":
            return
        secret = self.jwt_secret
        if secret in {DEFAULT_JWT_SECRET, "replace-this-with-a-long-random-secret"} or (
            len(secret.encode("utf-8")) < MIN_PRODUCTION_SECRET_BYTES
        ):
            raise RuntimeError(
                "APP_ENV=production requires JWT_SECRET to be a random value of at least "
                f"{MIN_PRODUCTION_SECRET_BYTES} bytes (e.g. `openssl rand -hex 32`)."
            )


settings = Settings()