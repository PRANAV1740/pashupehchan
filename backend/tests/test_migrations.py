"""Schema migrations: head matches the ORM models, and legacy create_all
databases are stamped (not re-created) and upgraded without data loss."""
from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text

from app.backup import engine_for
from app.db import Base
from app.migrate import BASELINE_REVISION, current_revision, head_revision, migrate


def test_fresh_database_upgrades_to_head_and_matches_models(tmp_root):
    eng = engine_for(f"sqlite:///{(tmp_root / 'fresh.db').as_posix()}")
    assert migrate(eng) == head_revision()
    with eng.connect() as conn:
        mc = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(mc, Base.metadata)
    assert diff == [], f"models and migrations disagree: {diff}"


def test_legacy_create_all_database_is_stamped_then_upgraded(tmp_root):
    eng = engine_for(f"sqlite:///{(tmp_root / 'legacy.db').as_posix()}")
    # Reproduce a pre-migration production DB: baseline tables, no alembic_version.
    migrate(eng, revision=BASELINE_REVISION)
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
        conn.execute(
            text(
                "INSERT INTO households (id, name, village, share_code, created_at) "
                "VALUES ('h1', 'Legacy Ghar', 'Oldpur', 'ABCD1234', '2026-01-01 00:00:00')"
            )
        )
    assert current_revision(eng) is None

    assert migrate(eng) == head_revision()
    with eng.connect() as conn:
        assert conn.execute(text("SELECT name FROM households WHERE id='h1'")).scalar() == "Legacy Ghar"
    assert "alembic_version" in inspect(eng).get_table_names()


def test_migrate_is_idempotent(tmp_root):
    eng = engine_for(f"sqlite:///{(tmp_root / 'twice.db').as_posix()}")
    migrate(eng)
    assert migrate(eng) == head_revision()
