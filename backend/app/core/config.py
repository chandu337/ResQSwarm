"""Application configuration loaded safely from environment variables."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_REPO_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Structured runtime configuration for ResQSwarm API."""

    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_title: str = "ResQSwarm API"
    app_version: str = "0.1.0"
    app_mode: Literal["demonstration", "production"] = Field(
        default="demonstration",
        validation_alias="APP_MODE",
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"],
        validation_alias="CORS_ORIGINS",
    )

    # Demonstration & safety controls
    allow_demo_reset: bool = Field(
        default=False,
        validation_alias="ALLOW_DEMO_RESET",
    )
    firebase_check_revoked: bool = Field(
        default=True,
        validation_alias="FIREBASE_CHECK_REVOKED",
    )

    # Process-local rate limiting controls
    rate_limit_enabled: bool = Field(
        default=True,
        validation_alias="RATE_LIMIT_ENABLED",
    )
    rate_limit_mutations_per_minute: int = Field(
        default=30,
        ge=1,
        le=1000,
        validation_alias="RATE_LIMIT_MUTATIONS_PER_MINUTE",
    )
    rate_limit_window_seconds: int = Field(
        default=60,
        ge=1,
        le=3600,
        validation_alias="RATE_LIMIT_WINDOW_SECONDS",
    )

    # Optional static SPA serving (e.g., single-container deployment)
    serve_static_frontend: bool = Field(
        default=True,
        validation_alias="SERVE_STATIC_FRONTEND",
    )
    static_frontend_dir: str = Field(
        default=str(Path(__file__).resolve().parents[3] / "frontend" / "dist"),
        validation_alias="STATIC_FRONTEND_DIR",
    )

    # Persistence backend selection ("memory" for demo/tests, "firestore" for production)
    persistence_backend: Literal["memory", "firestore"] = Field(
        default="memory",
        validation_alias="PERSISTENCE_BACKEND",
    )
    firestore_database: str = Field(
        default="(default)",
        validation_alias="FIRESTORE_DATABASE",
    )

    # Optional Gemini API runtime advisory controls (never required for core logic)
    gemini_enabled: bool = Field(
        default=False,
        validation_alias="GEMINI_ENABLED",
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias="GEMINI_MODEL",
    )
    gemini_timeout_seconds: float = Field(
        default=5.0,
        gt=0.5,
        le=30.0,
        validation_alias="GEMINI_TIMEOUT_SECONDS",
    )

    # Secrets are stored as SecretStr so they are never serialized or logged accidentally.
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    firebase_project_id: str | None = Field(default=None, validation_alias="FIREBASE_PROJECT_ID")
    firebase_service_account_json: SecretStr | None = Field(
        default=None,
        validation_alias="FIREBASE_SERVICE_ACCOUNT_JSON",
    )
    admin_api_key: SecretStr | None = Field(default=None, validation_alias="ADMIN_API_KEY")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Support JSON array, list, or comma-separated string of CORS origins."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip().rstrip("/") for item in value if str(item).strip()]
        raise ValueError("CORS_ORIGINS must be a list or comma-separated string.")

    @model_validator(mode="after")
    def validate_security_invariants(self) -> "Settings":
        """Enforce strict CORS and safety invariants."""
        if "*" in self.cors_origins:
            raise ValueError(
                "Wildcard '*' is forbidden in CORS_ORIGINS; specify explicit allowed origins."
            )
        if self.app_mode == "production" and self.allow_demo_reset:
            raise ValueError("ALLOW_DEMO_RESET cannot be enabled when APP_MODE=production.")
        if self.app_mode == "production" and not self.firebase_check_revoked:
            raise ValueError(
                "FIREBASE_CHECK_REVOKED must remain enabled when APP_MODE=production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
