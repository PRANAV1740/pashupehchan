"""Write the API's OpenAPI schema to a file (used by the frontend contract check).

    python scripts/export_openapi.py ../frontend/openapi.json
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

# Importing the app needs a database URL; use a throwaway SQLite file.
os.environ.pop("DATABASE_URL", None)
os.environ.setdefault("PASHU_DATABASE_URL", f"sqlite:///{(Path(tempfile.mkdtemp()) / 'openapi.db').as_posix()}")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
    out.write_text(json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
