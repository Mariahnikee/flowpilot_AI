import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_rejects_a_database_other_than_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///local.db")
    with pytest.raises(ValidationError, match="must start with postgresql"):
        Settings(_env_file=None)


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_database_password_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:hunter2@localhost/db")
    assert "hunter2" not in repr(Settings(_env_file=None))


def test_empty_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Docker Compose passes optional settings as empty strings."""
    for name in ("GEMINI_MODEL", "WORKFLOW_DAILY_LIMIT", "EMAIL_FROM", "SMTP_PORT"):
        monkeypatch.setenv(name, "")
    settings = Settings(_env_file=None)
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.workflow_daily_limit == 200
    assert settings.smtp_port == 587


def test_smtp_still_needs_a_sender_when_it_is_passed_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("EMAIL_FROM", "")
    with pytest.raises(ValidationError, match="EMAIL_FROM"):
        Settings(_env_file=None)


def test_production_needs_an_email_backend_even_if_passed_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("EMAIL_BACKEND", "")
    with pytest.raises(ValidationError, match="Set EMAIL_BACKEND"):
        Settings(_env_file=None)
