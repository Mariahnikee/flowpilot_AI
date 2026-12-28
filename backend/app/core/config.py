from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class AiProvider(StrEnum):
    GEMINI = "gemini"
    OPENAI = "openai"


@dataclass(frozen=True)
class AiConnection:
    provider: AiProvider
    key: SecretStr
    model: str


class Settings(BaseSettings):
    """Runtime configuration. Environment variables take precedence over .env."""

    # An empty value counts as unset, so Docker Compose can pass optional settings through
    # as "${NAME:-}" and the defaults below still apply.
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", extra="ignore", env_ignore_empty=True
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # SecretStr keeps the password out of logs and tracebacks.
    database_url: SecretStr
    # Only the worker needs the key. The API runs without it and never returns it.
    ai_provider: AiProvider = AiProvider.GEMINI
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-5.6-luna"
    # Caps AI spending if an account is misused: workflow runs per workspace in 24 hours.
    workflow_daily_limit: int = 200
    # "file" saves approved emails to a folder and sends nothing. "smtp" really sends them.
    email_backend: Literal["file", "smtp"] = "file"
    email_folder: Path = REPO_ROOT / "backend" / "var" / "mail"
    email_from: str = "flowpilot@localhost.example"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    # Only used by app.db.seed, which refuses to run in production.
    seed_user_password: SecretStr | None = None

    @property
    def ai(self) -> AiConnection | None:
        """The chosen AI service, or None when its key is missing and the agents are off."""
        key, model = {
            AiProvider.GEMINI: (self.gemini_api_key, self.gemini_model),
            AiProvider.OPENAI: (self.openai_api_key, self.openai_model),
        }[self.ai_provider]
        return AiConnection(self.ai_provider, key, model) if key.get_secret_value() else None

    @field_validator("gemini_api_key", "openai_api_key")
    @classmethod
    def trim_key(cls, value: SecretStr) -> SecretStr:
        return SecretStr(value.get_secret_value().strip())

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must start with postgresql+psycopg://")
        return value

    @model_validator(mode="after")
    def check_email(self) -> Self:
        if self.app_env == "production" and "email_backend" not in self.model_fields_set:
            raise ValueError("Set EMAIL_BACKEND: otherwise approved emails would not be sent")
        if self.email_backend == "smtp":
            if not self.smtp_host or "email_from" not in self.model_fields_set:
                raise ValueError("EMAIL_BACKEND=smtp needs SMTP_HOST and EMAIL_FROM")
            if self.smtp_security == "none" and self.smtp_username:
                raise ValueError("SMTP_SECURITY=none would send the password unencrypted")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
