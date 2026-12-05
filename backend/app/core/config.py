from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Application configuration validated via Pydantic Settings."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SupplyMesh AI"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Neon PostgreSQL connections
    database_url: str = Field(
        default="postgresql+psycopg://supplymesh:supplymesh_dev_password@localhost:5432/supplymesh_dev"
    )
    direct_database_url: str | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # First-party JWT configuration
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-min-32-bytes",
        min_length=32,
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "supplymesh-ai"
    jwt_audience: str = "supplymesh-api"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Security & runtime limits
    cors_origins: str = "http://localhost:5173"
    max_request_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    model_artifact_dir: str = "app/ml/artifacts"
    redis_url: str = ""

    # Free Public & AI Copilot Integrations (all optional; graceful fallbacks when empty)
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    tavily_api_key: str = ""
    ors_api_key: str = ""
    reliefweb_appname: str = ""
    external_api_timeout_seconds: float = 6.0

    @field_validator("cors_origins")
    @classmethod
    def normalize_cors_origins(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
