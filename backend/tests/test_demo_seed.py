"""Demo dataset: everything is labelled demo, reset never touches real data, and
the seeded roles behave as described to judges."""
from __future__ import annotations

from app.db import SessionLocal
from app.demo_seed import DEMO_PHONES, reset_demo
from app.models import Animal, Household, Organisation, User
from helpers import authed, seed_household_with_animals


def _demo_login(the_app, client, key):
    phone = DEMO_PHONES[key]
    otp = client.post("/auth/demo/request-otp", json={"phone": phone}).json()["otp"]
    return authed(the_app, client.post("/auth/demo/verify", json={"phone": phone, "otp": otp}).json()["token"])


def test_reset_only_touches_demo_records(farmer):
    real_ids = seed_household_with_animals(farmer)
    db = SessionLocal()
    try:
        reset_demo(db)
        reset_demo(db)  # idempotent
        assert db.query(User).filter(User.is_demo.is_(True)).count() == len(DEMO_PHONES)
        assert all(h.name.startswith("DEMO") for h in db.query(Household).filter(Household.is_demo.is_(True)))
        assert all(o.name.startswith("DEMO") for o in db.query(Organisation).filter(Organisation.is_demo.is_(True)))
        # Real household and animals are intact.
        assert db.get(Household, farmer.household_id) is not None
        assert db.query(Animal).filter(Animal.id.in_(real_ids.values())).count() == len(real_ids)
    finally:
        db.close()


def test_seeded_roles(the_app, client):
    db = SessionLocal()
    try:
        reset_demo(db)
    finally:
        db.close()
    fw = _demo_login(the_app, client, "field_worker")
    fw_households = fw.get("/me").json()["households"]
    assert [h["name"] for h in fw_households] == ["DEMO Lakshmi's household"]  # assigned + consented only
    assert fw_households[0]["write_scopes"] == ["cases", "events"]

    admin = _demo_login(the_app, client, "admin")
    org_id = admin.get("/me").json()["orgs"][0]["org_id"]
    summary = admin.get(f"/orgs/{org_id}/summary").json()
    assert summary["totals"]["households"] == 1  # Harpal has not shared
    assert summary["totals"]["overdue_vaccinations"] == 1
    # The seeded example case went through the real agent + approval and is in the queue.
    assert summary["totals"]["open_cases"] == 1 and summary["totals"]["open_alerts"] == 1
    queue = admin.get(f"/orgs/{org_id}/cases").json()
    assert queue[0]["status"] == "assigned" and queue[0]["assignee_name"] == "DEMO Veterinarian"

    harpal = _demo_login(the_app, client, "farmer2")
    assert [h["name"] for h in harpal.get("/me").json()["households"]] == ["DEMO Harpal's household"]
