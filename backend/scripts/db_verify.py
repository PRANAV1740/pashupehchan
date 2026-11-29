"""Check a database's row counts and foreign-key integrity, optionally against a backup.

    python scripts/db_verify.py --url sqlite:///restore-test.db --backup backups/prod.json

Exit code 0 = no orphaned rows and (if --backup) every table's count and content
hash match the backup.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.backup import engine_for, verify_db  # noqa: E402
from app.config import get_settings  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", help="database URL (defaults to the app's configured database)")
    p.add_argument("--backup", help="backup JSON to compare against")
    a = p.parse_args()

    backup = json.loads(Path(a.backup).read_text(encoding="utf-8")) if a.backup else None
    report = verify_db(engine_for(a.url or get_settings().effective_database_url), backup)
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
