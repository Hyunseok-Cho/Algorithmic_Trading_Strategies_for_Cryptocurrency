"""Explicit PostgreSQL configuration and transaction lifecycle; no import-time connections."""

from collections.abc import Iterator
from contextlib import contextmanager

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ASFC_DB_", extra="forbid", frozen=True, hide_input_in_errors=True
    )
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=5432, ge=1, le=65535)
    name: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: SecretStr

    @field_validator("host", "name", "user")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("Database fields must be nonblank without outer whitespace")
        return value

    @field_validator("password")
    @classmethod
    def nonempty_password(cls, value: SecretStr) -> SecretStr:
        if (
            not value.get_secret_value().strip()
            or value.get_secret_value() == "replace_with_a_local_password"
        ):
            raise ValueError("A database password is required")
        return value

    @property
    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.name,
        )


def build_engine(settings: DatabaseSettings) -> Engine:
    return create_engine(
        settings.url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 10},
    )


def session_factory(engine: Engine) -> sessionmaker[Session]:
    if engine.dialect.name != "postgresql":
        raise ValueError("ASFC requires PostgreSQL")
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory.begin() as session:
        yield session
