"""WS7 acceptance tests: organisation dashboard, roster, worklist and export."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, timedelta

from app.db import SessionLocal
from app.models import AuditLog, Reminder
from helpers import seed_household_with_animals


def _org(admin, name="Shree Dairy Co-op"):
    org = admin.post("/orgs", json={"name": name}).json()
    code = next(o["join_code"] for o in admin.get("/me").json()["orgs"] if o["org_id"] == org["id"])
    return org, code


def _share(owner, code, scopes=("animals", "events", "reminders", "cases")):
    assert owner.post(f"/households/{owner.household_id}/consents", json={"org_code": code, "scopes": list(scopes)}).status_code == 201


def _make_overdue(animal_id, rtype="fmd", days=10):
    db = SessionLocal()
    try:
        r = db.query(Reminder).filter(Reminder.animal_id == animal_id, Reminder.type == rtype).one()
        r.due_on = date.today() - timedelta(days=days)
        db.commit()
    finally:
        db.close()


def _csv(resp):
    return list(csv.reader(io.StringIO(resp.text)))


def _setup(make_farmer):
    a, b, c = make_farmer("Asha", village="Rampur"), make_farmer("Bhola", village="Sundarpur"), make_farmer("Chaman", village="Rampur")
    admin, fw = make_farmer("Admin"), make_farmer("Field Worker")
    ids_a = seed_household_with_animals(a, {"Gauri": 7, "Kali": 23})
    ids_b = seed_household_with_animals(b, {"Rani": 31})
    seed_household_with_animals(c, {"Moti": 41})  # never shares
    org, code = _org(admin)
    _share(a, code)
    _share(b, code, scopes=("animals",))  # animals only: no reminders/cases
    admin.post(f"/orgs/{org['id']}/members", json={"phone": fw.extra["phone"], "role": "field_worker"})
    admin.post(f"/orgs/{org['id']}/assignments", json={"household_id": a.household_id, "user_id": fw.user["id"]})
    _make_overdue(ids_a["Gauri"])
    _make_overdue(ids_b["Rani"])  # overdue, but B did not share reminders
    return a, b, c, admin, fw, org, ids_a


def test_counts_reconcile_with_permitted_records(make_farmer):
    a, b, c, admin, fw, org, ids_a = _setup(make_farmer)
    s = admin.get(f"/orgs/{org['id']}/summary").json()["totals"]
    assert s["households"] == 2  # A and B; C never consented
    assert s["animals"] == 3     # Gauri, Kali, Rani
    assert s["overdue_vaccinations"] == 1  # only A shared reminders
    roster = admin.get(f"/orgs/{org['id']}/roster").json()
    assert {r["name"] for r in roster} == {"Asha — ghar", "Bhola — ghar"}
    assert sum(r["animals"] for r in roster) == s["animals"]
    worklist = admin.get(f"/orgs/{org['id']}/worklist").json()
    assert len(worklist["overdue_vaccinations"]) == s["overdue_vaccinations"]
    assert worklist["overdue_vaccinations"][0]["animal"] == "Gauri"


def test_field_worker_sees_only_assigned_households(make_farmer):
    a, b, c, admin, fw, org, _ = _setup(make_farmer)
    assert [r["name"] for r in fw.get(f"/orgs/{org['id']}/roster").json()] == ["Asha — ghar"]
    assert fw.get(f"/orgs/{org['id']}/summary").json()["totals"]["households"] == 1


def test_village_filter(make_farmer):
    a, b, c, admin, fw, org, _ = _setup(make_farmer)
    s = admin.get(f"/orgs/{org['id']}/summary", params={"village": "Rampur"}).json()["totals"]
    assert s["households"] == 1 and s["animals"] == 2
    assert [r["village"] for r in admin.get(f"/orgs/{org['id']}/roster", params={"village": "Sundarpur"}).json()] == ["Sundarpur"]


def test_open_cases_and_overdue_followups_in_worklist(make_farmer):
    a, b, c, admin, fw, org, ids_a = _setup(make_farmer)
    case = a.post("/cases", json={"animal_id": ids_a["Kali"], "idempotency_key": uuid.uuid4().hex,
                                  "identity_method": "manual_select", "identity_confirmed": True, "symptoms": ["bloat"]}).json()
    a.post(f"/cases/{case['id']}/share", json={"approve": True})
    db = SessionLocal()
    try:
        from app.models import Case

        row = db.get(Case, case["id"])
        row.follow_up_due_on = date.today() - timedelta(days=1)
        db.commit()
    finally:
        db.close()
    wl = admin.get(f"/orgs/{org['id']}/worklist").json()
    assert [x["case_id"] for x in wl["open_cases"]] == [case["id"]]
    assert [x["case_id"] for x in wl["followups_overdue"]] == [case["id"]]
    totals = admin.get(f"/orgs/{org['id']}/summary").json()["totals"]
    assert totals["open_cases"] == 1 and totals["followups_overdue"] == 1 and totals["open_alerts"] == 1


def test_export_is_admin_only_permitted_fields_and_audited(make_farmer):
    a, b, c, admin, fw, org, _ = _setup(make_farmer)
    assert fw.get(f"/orgs/{org['id']}/export.csv", params={"kind": "animals"}).status_code == 403
    r = admin.get(f"/orgs/{org['id']}/export.csv", params={"kind": "animals"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = _csv(r)
    assert rows[0] == ["household", "village", "animal", "species", "approx_age_months", "nose_photos_enrolled"]
    assert {row[2] for row in rows[1:]} == {"Gauri", "Kali", "Rani"}  # never Moti (no consent)
    flat = r.text
    for secret in (a.extra["phone"], "pin", "+91"):
        assert secret not in flat
    overdue = _csv(admin.get(f"/orgs/{org['id']}/export.csv", params={"kind": "overdue"}))
    assert [row[2] for row in overdue[1:]] == ["Gauri"]  # Rani's reminder not shared
    db = SessionLocal()
    try:
        exports = db.query(AuditLog).filter(AuditLog.action == "org.export").all()
        assert len(exports) == 2 and all(e.actor_user_id == admin.user["id"] for e in exports)
    finally:
        db.close()


def test_other_org_and_unconsented_data_stay_invisible(make_farmer):
    a, b, c, admin, fw, org, _ = _setup(make_farmer)
    other_admin = make_farmer("Other")
    other, _code = _org(other_admin, "Other Co-op")
    for path in ("roster", "worklist", "summary"):
        assert other_admin.get(f"/orgs/{org['id']}/{path}").status_code == 403
    assert other_admin.get(f"/orgs/{other['id']}/roster").json() == []
    assert other_admin.get(f"/orgs/{other['id']}/export.csv", params={"kind": "animals"}).text.count("\n") == 1  # header only
