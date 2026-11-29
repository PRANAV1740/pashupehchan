"""Alembic environment.

Uses the application's own engine (app.db.engine) unless a connection is passed
in via ``config.attributes["connection"]`` (as app.migrate and the backup/restore
scripts do when targeting a different database).
"""
from __future__ import annotations

from alembic import context

from app import models  # noqa: F401  (registers every table on Base.metadata)
from app.db import Base, engine

config = context.config
target_metadata = Base.metadata


def _configure_and_run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=connection.dialect.name == "sqlite",  # SQLite needs batch ALTERs
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure_and_run(connection)
        return
    with engine.connect() as conn:
        _configure_and_run(conn)


if context.is_offline_mode():  # pragma: no cover - we never generate offline SQL
    raise RuntimeError("Offline SQL generation is not supported; run against a database.")
run_migrations_online()
