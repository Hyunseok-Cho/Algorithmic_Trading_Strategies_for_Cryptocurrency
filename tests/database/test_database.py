import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine

from database.connection import DatabaseSettings, build_engine, session_factory

ROOT = Path(__file__).resolve().parents[2]


def test_settings_url_escapes_password_and_engine_is_lazy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASFC_DB_NAME", "asfc_test")
    monkeypatch.setenv("ASFC_DB_USER", "tester")
    monkeypatch.setenv("ASFC_DB_PASSWORD", "a@b/c:%")
    settings = DatabaseSettings()
    assert settings.url.password == "a@b/c:%"
    assert "a@b/c:%" not in repr(settings)
    assert "a@b/c:%" not in str(settings.url)
    engine = build_engine(settings)
    assert engine.dialect.name == "postgresql"
    engine.dispose()


@pytest.mark.parametrize(
    "changes", [{"password": " "}, {"name": " "}, {"port": 0}, {"port": 65536}]
)
def test_invalid_database_settings(changes: dict[str, object]) -> None:
    payload: dict[str, object] = {"name": "test", "user": "test", "password": SecretStr("test")}
    with pytest.raises(ValidationError):
        DatabaseSettings.model_validate(payload | changes)


def test_sqlite_is_not_a_substitute_for_postgres() -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        session_factory(create_engine("sqlite://"))


def test_migration_compiles_offline_without_credentials() -> None:
    output = io.StringIO()
    config = Config(str(ROOT / "alembic.ini"), stdout=output)
    config.output_buffer = output
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE asfc_candles" in sql
    assert "asfc_alembic_version" in sql
    assert "CREATE TABLE candles " not in sql
