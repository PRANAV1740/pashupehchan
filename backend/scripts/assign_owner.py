"""Admin: attach an owner to a household that has none (e.g. created before WS1).

Households that existed before authentication have no members, so nobody can open
them. They are never auto-claimed. An operator who has verified the family runs:

    python scripts/assign_owner.py --household-id <id> --phone 98XXXXXXXX

The user must already have registered in the app. The action is audited.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.audit import audit  # noqa: E402
from app.auth.pins import normalise_phone  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Household, HouseholdMember, User  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--household-id", required=True)
    p.add_argument("--phone", required=True)
    p.add_argument("--operator", required=True, help="who verified the family (recorded in the audit log)")
    a = p.parse_args()

    init_db()
    db = SessionLocal()
    try:
        hh = db.get(Household, a.household_id)
        phone = normalise_phone(a.phone)
        user = db.query(User).filter(User.phone == phone).one_or_none() if phone else None
        if hh is None or user is None:
            print("household or user not found", file=sys.stderr)
            return 1
        if hh.is_demo != user.is_demo:
            print("refusing to mix demo and real records", file=sys.stderr)
            return 1
        if db.query(HouseholdMember).filter_by(household_id=hh.id).count():
            print("household already has members; use the app to manage them", file=sys.stderr)
            return 1
        db.add(HouseholdMember(household_id=hh.id, user_id=user.id, role="owner"))
        audit(db, "admin.assign_owner", actor_kind="system", resource_type="household", resource_id=hh.id,
              household_id=hh.id, owner_user_id=user.id, operator=a.operator, is_demo=hh.is_demo)
        db.commit()
        print(f"{user.name} is now owner of {hh.name}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
