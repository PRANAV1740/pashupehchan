"""Export the database to a portable JSON backup.

    python scripts/db_backup.py --out backups/pashu-2026-11-29.json
    python scripts/db_backup.py --url "$PROD_DATABASE_URL" --out backups/prod.json

Without --url it backs up the app's configured DB (DATABASE_URL / PASHU_DATABASE_URL).
The file contains personal data: keep it out of git and delete it when done.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.backup import engine_for, export_db  # noqa: E402
from app.config import get_settings  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", help="database URL (defaults to the app's configured database)")
    p.add_argument("--out", required=True, help="output JSON file")
    a = p.parse_args()

    engine = engine_for(a.url or get_settings().effective_database_url)
    backup = export_db(engine)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(backup, indent=1), encoding="utf-8")
    counts = {n: t["count"] for n, t in backup["tables"].items()}
    print(f"revision={backup['alembic_revision']} dialect={backup['source_dialect']} rows={counts}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
