"""Create (or reset) the labelled DEMO dataset used by the judge-demo sign-in.

    python scripts/seed_demo.py --reset

Only demo records (is_demo=True) are deleted and re-created; real data is never
touched. Demo accounts have no PIN: they sign in through the simulated OTP shown
in the app's "Judge demo" tab.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import SessionLocal, init_db  # noqa: E402
from app.demo_seed import reset_demo, seed_demo  # noqa: E402
from app.models import User  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reset", action="store_true", help="delete existing demo records first")
    a = p.parse_args()

    init_db()
    db = SessionLocal()
    try:
        exists = db.query(User).filter(User.is_demo.is_(True)).count() > 0
        if exists and not a.reset:
            print("demo data already present; use --reset to recreate it")
            return 0
        info = reset_demo(db) if a.reset else seed_demo(db)
        print(f"demo data ready. co-op code: {info['org_join_code']}; demo phones: {', '.join(info['phones'].values())}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
