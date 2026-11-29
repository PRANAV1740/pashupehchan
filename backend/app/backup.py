"""Portable logical backup / restore / verification.

The backup is a JSON document holding every row of every application table, the
schema revision it came from, per-table row counts and a content hash. It works
the same against SQLite (dev) and Postgres (prod), so a production backup can be
restored into a throwaway SQLite file to *prove* it is complete.

A backup contains personal data (farmer names, villages, health records). Keep the
files out of git (see .gitignore) and delete them when no longer needed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import Date, DateTime, Engine, MetaData, Table, create_engine, func, select

from .config import _normalize_db_url

FORMAT = "pashupehchan-backup/1"
SKIP_TABLES = {"alembic_version"}


def engine_for(url: str) -> Engine:
    url = _normalize_db_url(url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


def _reflect(engine: Engine) -> MetaData:
    md = MetaData()
    md.reflect(bind=engine)
    return md


def _app_tables(md: MetaData) -> list[Table]:
    return [t for t in md.sorted_tables if t.name not in SKIP_TABLES]  # parents before children


def _encode(value: Any) -> Any:
    # Canonical form so the same data hashes identically across dialects:
    # Postgres returns tz-aware datetimes, SQLite returns naive ones (stored as UTC).
    if isinstance(value, datetime):
        value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _decode(value: Any, column) -> Any:
    if value is None:
        return None
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value)  # always UTC-aware (see _encode)
    if isinstance(column.type, Date):
        return date.fromisoformat(value)
    return value


def _table_hash(rows: list[list[Any]]) -> str:
    canon = sorted(json.dumps(r, sort_keys=True, default=str) for r in rows)
    return hashlib.sha256("\n".join(canon).encode()).hexdigest()


def export_db(engine: Engine) -> dict:
    from .migrate import current_revision

    md = _reflect(engine)
    tables: dict[str, dict] = {}
    with engine.connect() as conn:
        for t in _app_tables(md):
            cols = [c.name for c in t.columns]
            rows = [[_encode(v) for v in row] for row in conn.execute(select(*t.columns).order_by(*t.primary_key.columns))]
            tables[t.name] = {"columns": cols, "rows": rows, "count": len(rows), "sha256": _table_hash(rows)}
    return {
        "format": FORMAT,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "source_dialect": engine.dialect.name,
        "alembic_revision": current_revision(engine),
        "tables": tables,
    }


def restore_db(engine: Engine, backup: dict) -> dict[str, int]:
    """Restore ``backup`` into an *empty* database. Returns rows inserted per table."""
    from .migrate import migrate

    if backup.get("format") != FORMAT:
        raise ValueError(f"Not a {FORMAT} backup")
    revision = backup.get("alembic_revision") or "head"
    migrate(engine, revision=revision)  # same schema as the source

    md = _reflect(engine)
    by_name = {t.name: t for t in _app_tables(md)}
    with engine.connect() as conn:
        non_empty = [n for n, t in by_name.items() if conn.execute(select(func.count()).select_from(t)).scalar()]
    if non_empty:
        raise RuntimeError(f"Target database is not empty ({', '.join(non_empty)}); refusing to restore over data.")

    inserted: dict[str, int] = {}
    with engine.begin() as conn:
        for t in _app_tables(md):
            data = backup["tables"].get(t.name)
            if not data or not data["rows"]:
                inserted[t.name] = 0
                continue
            cols = data["columns"]
            missing = set(cols) - set(t.columns.keys())
            if missing:
                raise RuntimeError(f"Table {t.name} lacks columns {sorted(missing)} at revision {revision}")
            records = [{c: _decode(v, t.columns[c]) for c, v in zip(cols, row)} for row in data["rows"]]
            conn.execute(t.insert(), records)
            inserted[t.name] = len(records)
    return inserted


def verify_db(engine: Engine, backup: dict | None = None) -> dict:
    """Row counts, foreign-key orphans and (if a backup is given) an exact
    count + content-hash comparison against it."""
    md = _reflect(engine)
    report: dict = {"tables": {}, "orphans": [], "mismatches": [], "ok": True}
    current = export_db(engine)["tables"]
    with engine.connect() as conn:
        for t in _app_tables(md):
            report["tables"][t.name] = current[t.name]["count"]
            for fk in t.foreign_keys:
                parent = fk.column.table
                child_col = fk.parent
                orphan_q = (
                    select(func.count())
                    .select_from(t)
                    .where(child_col.isnot(None))
                    .where(~select(parent.c[fk.column.name]).where(parent.c[fk.column.name] == child_col).exists())
                )
                n = conn.execute(orphan_q).scalar()
                if n:
                    report["orphans"].append({"table": t.name, "column": child_col.name, "rows": n})
    if backup is not None:
        for name, data in backup["tables"].items():
            got = current.get(name)
            if got is None or got["count"] != data["count"] or got["sha256"] != data["sha256"]:
                report["mismatches"].append(
                    {"table": name, "expected": data["count"], "found": got["count"] if got else None}
                )
    report["ok"] = not report["orphans"] and not report["mismatches"]
    return report
