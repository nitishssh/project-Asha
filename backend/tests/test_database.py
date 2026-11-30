from backend.database import DatabaseSettings
from backend.models import Base


def test_database_settings_default_to_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = DatabaseSettings.from_environment()
    assert settings.url == "sqlite:///./asha-demo.sqlite3"
    assert settings.is_postgres is False


def test_database_settings_detect_postgres(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://asha:test@localhost/asha")
    assert DatabaseSettings.from_environment().is_postgres is True


def test_pilot_metadata_contains_existing_supervisor_tables():
    assert {"visit", "observation", "follow_up_task", "referral", "sync_job", "audit_event"} <= set(Base.metadata.tables)
