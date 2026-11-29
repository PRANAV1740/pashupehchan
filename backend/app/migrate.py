"""Schema migration entry point.

    python -m app.migrate            # upgrade the configured DB to head
    python -m app.migrate --check    # exit 1 if the DB is not at head (no changes)

Databases created before migrations existed (by ``Base.metadata.create_all``) have
the tables but no ``alembic_version`` row. Those are *stamped* at the baseline
revision first, so the baseline is never re-applied on top of real data.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text

BACKEND_DIR = Path(__file__).resolve().parent.parent
BASELINE_REVISION = "0001_baseline"
MIGRATION_LOCK_KEY = 72742026  # arbitrary, app-specific advisory-lock id


def _config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def head_revision() -> str:
    return ScriptDirectory.from_config(_config()).get_current_head()


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def is_at_head(engine: Engine) -> bool:
    return current_revision(engine) == head_revision()


def migrate(engine: Engine | None = None, revision: str = "head") -> str:
    """Bring ``engine``'s database to ``revision``. Returns the resulting revision."""
    if engine is None:
        from .db import engine as app_engine

        engine = app_engine
    cfg = _config()
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            # Several instances can start at once (serverless cold starts, rolling
            # deploys). A transaction-scoped advisory lock makes them migrate one at a
            # time; the later ones then find nothing to do. Transaction-scoped (not
            # session) so it also works behind a transaction-mode pooler.
            conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK_KEY})
        cfg.attributes["connection"] = conn
        tables = set(inspect(conn).get_table_names())
        if "alembic_version" not in tables and "households" in tables:
            # Legacy create_all database: record that it already has the baseline.
            command.stamp(cfg, BASELINE_REVISION)
        command.upgrade(cfg, revision)
    return current_revision(engine) or ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only report whether the DB is at head")
    args = parser.parse_args(argv)

    from .db import engine

    if args.check:
        cur, head = current_revision(engine), head_revision()
        print(f"current={cur} head={head}")
        return 0 if cur == head else 1
    rev = migrate(engine)
    print(f"database at revision {rev}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
