"""WS1 acceptance tests: ownership, consent, organisation scoping, demo isolation, audit.

Each test maps to an acceptance criterion in the implementation plan (WS1).
"""
from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models import AuditLog, Household, HouseholdMember
from helpers import authed, make_demo_user, make_nose, seed_household_with_animals, shots


def _first_reminder(actor):
    return actor.get(f"/households/{actor.household_id}/reminders").json()[0]


def _org(admin, name="Shree Dairy Co-op"):
    org = admin.post("/orgs", json={"name": name, "kind": "coop"}).json()
    code = next(o["join_code"] for o in admin.get("/me").json()["orgs"] if o["org_id"] == org["id"])
    return org, code


def _share(owner, code, scopes=("animals", "events", "reminders", "cases")):
    r = owner.post(f"/households/{owner.household_id}/consents", json={"org_code": code, "scopes": list(scopes)})
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- anonymous


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/households"),
        ("get", "/households/x"),
        ("get", "/households/x/animals"),
        ("get", "/households/x/reminders"),
        ("get", "/animals/x"),
        ("get", "/animals/x/events"),
        ("post", "/reminders/x/done"),
        ("get", "/me"),
        ("get", "/orgs/x/summary"),
    ],
)
def test_anonymous_gets_401(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_anonymous_cannot_create_or_upload(client):
    assert client.post("/animals", json={"household_id": "x", "name": "n"}).status_code == 401
    assert client.post("/events", json={"animal_id": "x", "type": "note"}).status_code == 401
    assert client.post("/households/x/identify", files={"file": ("p.jpg", make_nose(1), "image/jpeg")}).status_code == 401
    assert client.post("/animals/x/enrol", files=shots(1, 1)).status_code == 401


def test_public_coop_endpoints_are_gone(client):
    assert client.get("/coop/summary").status_code == 410
    assert client.get("/coop").status_code == 410
    assert client.get("/media/anything.jpg").status_code == 404


# ------------------------------------------------------ household isolation


def test_household_a_cannot_reach_household_b_by_changing_ids(make_farmer):
    a, b = make_farmer("A"), make_farmer("B")
    b_ids = seed_household_with_animals(b)
    b_animal = next(iter(b_ids.values()))
    b_rem = _first_reminder(b)

    assert [h["id"] for h in a.get("/households").json()] == [a.household_id]
    for path in (
        f"/households/{b.household_id}",
        f"/households/{b.household_id}/animals",
        f"/households/{b.household_id}/reminders",
        f"/households/{b.household_id}/consents",
        f"/animals/{b_animal}",
        f"/animals/{b_animal}/events",
    ):
        assert a.get(path).status_code == 403, path
    assert a.post(f"/households/{b.household_id}/identify", files={"file": ("p.jpg", make_nose(7, 9), "image/jpeg")}).status_code == 403
    assert a.post("/animals", json={"household_id": b.household_id, "name": "Intruder"}).status_code == 403
    assert a.post(f"/animals/{b_animal}/enrol", files=shots(5, 1)).status_code == 403
    assert a.post("/events", json={"animal_id": b_animal, "type": "note"}).status_code == 403
    assert a.post(f"/reminders/{b_rem['id']}/done").status_code == 403
    # B still sees everything of its own.
    assert len(b.get(f"/households/{b.household_id}/animals").json()) == 2


def test_legacy_household_without_owner_is_inaccessible(farmer):
    db = SessionLocal()
    try:
        legacy = Household(name="Pre-auth household", village="Old")
        db.add(legacy)
        db.commit()
        legacy_id = legacy.id
    finally:
        db.close()
    assert farmer.get(f"/households/{legacy_id}").status_code == 403
    assert legacy_id not in [h["id"] for h in farmer.get("/households").json()]


# ------------------------------------------------- organisations & consent


def test_coop_sees_nothing_before_consent_and_loses_access_on_revoke(make_farmer):
    owner, admin = make_farmer("Owner"), make_farmer("Coop Admin")
    seed_household_with_animals(owner)
    org, code = _org(admin)

    assert admin.get(f"/households/{owner.household_id}/animals").status_code == 403
    assert admin.get(f"/orgs/{org['id']}/summary").json()["totals"]["households"] == 0

    consent = _share(owner, code)
    assert admin.get(f"/households/{owner.household_id}/animals").status_code == 200
    s = admin.get(f"/orgs/{org['id']}/summary").json()
    assert s["totals"]["households"] == 1 and s["totals"]["animals"] == 2
    assert owner.household_id in [h["id"] for h in admin.get("/households").json()]

    assert owner.post(f"/consents/{consent['id']}/revoke").json()["status"] == "revoked"
    assert admin.get(f"/households/{owner.household_id}/animals").status_code == 403
    assert admin.get(f"/orgs/{org['id']}/summary").json()["totals"]["households"] == 0


def test_consent_scope_is_enforced(make_farmer):
    owner, admin = make_farmer("Owner"), make_farmer("Admin")
    ids = seed_household_with_animals(owner)
    org, code = _org(admin)
    _share(owner, code, scopes=("animals",))
    assert admin.get(f"/households/{owner.household_id}/animals").status_code == 200
    assert admin.get(f"/animals/{next(iter(ids.values()))}/events").json()["detail"] == "scope_not_permitted"
    assert admin.get(f"/households/{owner.household_id}/reminders").status_code == 403


def test_only_owner_manages_consent_and_admin_cannot_self_grant(make_farmer):
    owner, admin = make_farmer("Owner"), make_farmer("Admin")
    org, code = _org(admin)
    # Org admin cannot grant itself access to someone else's household.
    assert admin.post(f"/households/{owner.household_id}/consents", json={"org_code": code, "scopes": ["animals"]}).status_code == 403
    # Unknown scope / unknown org
    assert owner.post(f"/households/{owner.household_id}/consents", json={"org_code": code, "scopes": ["bank"]}).status_code == 422
    assert owner.post(f"/households/{owner.household_id}/consents", json={"org_code": "NOPE1234", "scopes": ["animals"]}).status_code == 404
    c = _share(owner, code)
    assert admin.post(f"/consents/{c['id']}/revoke").status_code == 403


def test_field_worker_sees_only_assigned_households(the_app, make_farmer):
    h1, h2, admin, fw = make_farmer("H1"), make_farmer("H2"), make_farmer("Admin"), make_farmer("Field Worker")
    ids1 = seed_household_with_animals(h1)
    seed_household_with_animals(h2, {"Kali": 31})
    org, code = _org(admin)
    _share(h1, code)
    _share(h2, code)
    assert admin.post(f"/orgs/{org['id']}/members", json={"phone": fw.extra["phone"], "role": "field_worker"}).status_code == 201

    # Consent alone is not enough for staff: they need an assignment.
    assert fw.get(f"/households/{h1.household_id}/animals").status_code == 403
    a = admin.post(f"/orgs/{org['id']}/assignments", json={"household_id": h1.household_id, "user_id": fw.user["id"]})
    assert a.status_code == 201, a.text

    assert fw.get(f"/households/{h1.household_id}/animals").status_code == 200
    assert fw.get(f"/households/{h2.household_id}/animals").status_code == 403
    assert {h["id"] for h in fw.get("/households").json()} == {fw.household_id, h1.household_id}
    assert fw.get(f"/orgs/{org['id']}/summary").json()["totals"]["households"] == 1

    # Field worker may log an event (events scope) but not enrol or create animals.
    animal = next(iter(ids1.values()))
    assert fw.post("/events", json={"animal_id": animal, "type": "note", "note_text": "visit"}).status_code == 200
    assert fw.post(f"/animals/{animal}/enrol", files=shots(3, 1)).status_code == 403
    assert fw.post("/animals", json={"household_id": h1.household_id, "name": "X"}).status_code == 403
    # Field worker cannot assign or list members.
    assert fw.get(f"/orgs/{org['id']}/members").status_code == 403

    # Ending the assignment removes access.
    admin.post(f"/orgs/{org['id']}/assignments/{a.json()['id']}/end")
    assert fw.get(f"/households/{h1.household_id}/animals").status_code == 403


def test_assignment_requires_consent(make_farmer):
    h, admin, vet = make_farmer("H"), make_farmer("Admin"), make_farmer("Vet")
    org, _code = _org(admin)
    admin.post(f"/orgs/{org['id']}/members", json={"phone": vet.extra["phone"], "role": "vet"})
    r = admin.post(f"/orgs/{org['id']}/assignments", json={"household_id": h.household_id, "user_id": vet.user["id"]})
    assert r.status_code == 409 and r.json()["detail"] == "no_active_consent"


def test_one_org_cannot_access_another_orgs_records(make_farmer):
    owner, admin1, admin2 = make_farmer("Owner"), make_farmer("Admin1"), make_farmer("Admin2")
    seed_household_with_animals(owner)
    org1, code1 = _org(admin1, "Co-op One")
    org2, _ = _org(admin2, "Co-op Two")
    _share(owner, code1)
    assert admin2.get(f"/households/{owner.household_id}/animals").status_code == 403
    assert admin2.get(f"/orgs/{org1['id']}/summary").status_code == 403
    assert admin2.get(f"/orgs/{org1['id']}/households").status_code == 403
    assert admin2.get(f"/orgs/{org2['id']}/summary").json()["totals"]["households"] == 0


# ------------------------------------------------------------ demo isolation


def _demo_session(the_app, client, phone="+910000000009"):
    db = SessionLocal()
    try:
        u = make_demo_user(db, "Demo Farmer", phone)
        hh = Household(name="DEMO Ghar", village="Demo Gaon", is_demo=True)
        db.add(hh)
        db.flush()
        db.add(HouseholdMember(household_id=hh.id, user_id=u.id, role="owner"))
        db.commit()
        hh_id = hh.id
    finally:
        db.close()
    otp = client.post("/auth/demo/request-otp", json={"phone": phone}).json()["otp"]
    token = client.post("/auth/demo/verify", json={"phone": phone, "otp": otp}).json()["token"]
    return authed(the_app, token), hh_id


def test_demo_and_real_worlds_are_isolated(the_app, client, make_farmer):
    real = make_farmer("Real Farmer")
    real_ids = seed_household_with_animals(real)
    demo, demo_hh = _demo_session(the_app, client)

    me = demo.get("/me").json()
    assert me["is_demo"] is True and [h["id"] for h in me["households"]] == [demo_hh]
    assert demo.get(f"/households/{real.household_id}/animals").status_code == 403
    assert demo.get(f"/animals/{next(iter(real_ids.values()))}").status_code == 403
    assert real.get(f"/households/{demo_hh}/animals").status_code == 403

    # Anything a demo session creates is demo data.
    new_hh = demo.post("/households", json={"name": "Second demo"}).json()
    assert new_hh["is_demo"] is True
    # A demo user cannot share demo data with a real organisation.
    admin = make_farmer("Real Admin")
    _org_, code = _org(admin)
    r = demo.post(f"/households/{demo_hh}/consents", json={"org_code": code, "scopes": ["animals"]})
    assert r.status_code == 404


# --------------------------------------------------------------------- audit


def test_sensitive_actions_are_audited(make_farmer):
    owner, admin = make_farmer("Owner"), make_farmer("Admin")
    seed_household_with_animals(owner)
    org, code = _org(admin)
    c = _share(owner, code)
    admin.get(f"/households/{owner.household_id}/animals")  # staff read of family data
    owner.post(f"/consents/{c['id']}/revoke")

    db = SessionLocal()
    try:
        actions = {r.action for r in db.query(AuditLog)}
        required = {"auth.register", "animal.create", "animal.enrol", "event.create", "org.create",
                    "consent.grant", "animals.read", "consent.revoke"}
        assert required <= actions, required - actions
        staff_read = db.query(AuditLog).filter(AuditLog.action == "animals.read").one()
        assert staff_read.actor_user_id == admin.user["id"] and staff_read.org_id == org["id"]
        assert staff_read.household_id == owner.household_id
        # No secrets in audit details.
        for row in db.query(AuditLog):
            assert owner.extra["pin"] not in (row.detail_json or "")
    finally:
        db.close()
