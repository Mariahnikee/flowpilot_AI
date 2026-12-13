from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration. Environment variables take precedence over .env."""

    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # SecretStr keeps the password out of logs and tracebacks.
    database_url: SecretStr
    # Only the worker needs the key. The API runs without it and never returns it.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-5.6-luna"
    # Caps AI spending if an account is misused: workflow runs per workspace in 24 hours.
    workflow_daily_limit: int = 200
    # Only used by app.db.seed, which refuses to run in production.
    seed_user_password: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must start with postgresql+psycopg://")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
