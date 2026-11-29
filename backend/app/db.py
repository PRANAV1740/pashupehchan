"""Database engine and session management (SQLAlchemy 2.0)."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from .config import get_settings

settings = get_settings()


def engine_options(url: str, serverless: bool) -> dict[str, Any]:
    """``create_engine`` keyword arguments for this database URL and host type."""
    if url.startswith("sqlite"):
        if serverless:
            raise RuntimeError(
                "Serverless deploys need a real Postgres database: set DATABASE_URL "
                "(the local SQLite file cannot live on a read-only, per-request filesystem)."
            )
        return {"connect_args": {"check_same_thread": False}, "pool_pre_ping": True}
    opts: dict[str, Any] = {"pool_pre_ping": True}
    if serverless:
        # A function instance is short-lived and may be frozen between requests, so it
        # keeps no pool of its own: the provider's pooler (Neon's "-pooler" host /
        # PgBouncer) does the pooling. Transaction-mode poolers don't support
        # server-side prepared statements, so psycopg must not create them.
        opts["poolclass"] = NullPool
        opts["connect_args"] = {"prepare_threshold": None}
    return opts


_db_url = settings.effective_database_url
engine = create_engine(_db_url, future=True, **engine_options(_db_url, settings.serverless))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Bring the schema to the latest migration (never ``create_all``).

    Cheap when nothing is pending (one version query), which matters on serverless
    hosts where this runs on every cold start.
    """
    from .migrate import is_at_head, migrate

    if is_at_head(engine):
        return
    migrate(engine)
