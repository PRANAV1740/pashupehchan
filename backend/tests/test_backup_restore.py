"""Backup -> restore into a separate database -> verify records and relationships."""
from __future__ import annotations

import json

import pytest

from app.backup import engine_for, export_db, restore_db, verify_db
from app.db import engine
from helpers import seed_household_with_animals


def _populate(client) -> None:
    seed_household_with_animals(client)


def test_backup_restore_roundtrip(client, tmp_root):
    _populate(client)
    backup = export_db(engine)
    assert backup["tables"]["households"]["count"] >= 1
    assert backup["tables"]["noseprints"]["count"] >= 5

    # The backup survives a trip through a JSON file.
    path = tmp_root / "roundtrip.json"
    path.write_text(json.dumps(backup), encoding="utf-8")
    backup = json.loads(path.read_text(encoding="utf-8"))

    target = engine_for(f"sqlite:///{(tmp_root / 'restored.db').as_posix()}")
    inserted = restore_db(target, backup)
    assert inserted == {name: t["count"] for name, t in backup["tables"].items()}

    report = verify_db(target, backup)
    assert report["ok"], report
    assert report["orphans"] == [] and report["mismatches"] == []


def test_restore_refuses_non_empty_target(client, tmp_root):
    _populate(client)
    backup = export_db(engine)
    target = engine_for(f"sqlite:///{(tmp_root / 'nonempty.db').as_posix()}")
    restore_db(target, backup)
    with pytest.raises(RuntimeError, match="not empty"):
        restore_db(target, backup)


def test_verify_detects_tampering(client, tmp_root):
    _populate(client)
    backup = export_db(engine)
    target = engine_for(f"sqlite:///{(tmp_root / 'tamper.db').as_posix()}")
    restore_db(target, backup)
    from sqlalchemy import text

    with target.begin() as conn:
        conn.execute(text("DELETE FROM reminders WHERE id IN (SELECT id FROM reminders LIMIT 1)"))
    report = verify_db(target, backup)
    assert not report["ok"]
    assert any(m["table"] == "reminders" for m in report["mismatches"])
