"""ASFC-only migration environment. Credentials come from ASFC_DB_* variables."""

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.schema import SchemaItem

from database.connection import DatabaseSettings, build_engine
from database.models import Base

config = context.config


def include_object(
    obj: SchemaItem,
    name: str | None,
    kind: str,
    reflected: bool,
    compare_to: SchemaItem | None,
) -> bool:
    # Autogeneration must never propose deleting tables outside this project.
    return kind != "table" or (name is not None and name.startswith("asfc_"))


def configure(connection: Connection | None = None) -> None:
    if connection is None:
        context.configure(
            dialect_name="postgresql",
            literal_binds=True,
            target_metadata=Base.metadata,
            version_table="asfc_alembic_version",
            compare_type=True,
            include_object=include_object,
        )
    else:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            version_table="asfc_alembic_version",
            compare_type=True,
            include_object=include_object,
        )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    configure()
else:
    supplied = config.attributes.get("connection")
    if supplied is not None:
        configure(supplied)
    else:
        engine = build_engine(DatabaseSettings())
        try:
            with engine.connect() as connection:
                configure(connection)
        finally:
            engine.dispose()
