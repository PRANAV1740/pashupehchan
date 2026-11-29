"""Restore a JSON backup into an EMPTY database, then verify it.

    python scripts/db_restore.py --in backups/prod.json --url sqlite:///restore-test.db

The target is first migrated to the backup's schema revision. The script refuses to
write into a database that already holds rows.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.backup import engine_for, restore_db, verify_db  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--in", dest="src", required=True, help="backup JSON file")
    p.add_argument("--url", required=True, help="target database URL (must be empty)")
    a = p.parse_args()

    backup = json.loads(Path(a.src).read_text(encoding="utf-8"))
    engine = engine_for(a.url)
    inserted = restore_db(engine, backup)
    print(f"restored rows: {inserted}")
    report = verify_db(engine, backup)
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
