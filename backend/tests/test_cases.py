"""WS5 acceptance tests: the agentic health-case workflow.

Covers the document's acceptance journey: identify/select -> report -> confirm ->
permitted history -> clarification -> deterministic triage -> approve/decline
sharing -> assign/route (truthful status) -> failure + retry without duplication
-> outcome/follow-up, plus reload/resume, permissions inside tools, invalid
transitions and the frontend/backend triage-rule parity.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import triage
from app.agent.tools import REGISTRY, ToolContext
from app.auth.access import Principal
from app.db import SessionLocal
from app.demo_seed import DEMO_PHONES, reset_demo
from app.models import AuthSession, Case, User
from helpers import authed


def _key() -> str:
    return uuid.uuid4().hex


def _coop(make_farmer, owner, *, scopes=("animals", "events", "reminders", "cases")):
    admin, vet = make_farmer("Coop Admin"), make_farmer("Coop Vet")
    org = admin.post("/orgs", json={"name": "Test Dairy Co-op"}).json()
    code = admin.get("/me").json()["orgs"][0]["join_code"]
    owner.post(f"/households/{owner.household_id}/consents", json={"org_code": code, "scopes": list(scopes)})
    admin.post(f"/orgs/{org['id']}/members", json={"phone": vet.extra["phone"], "role": "vet"})
    if "cases" in scopes:
        a = admin.post(f"/orgs/{org['id']}/assignments", json={"household_id": owner.household_id, "user_id": vet.user["id"]})
        assert a.status_code == 201, a.text
    return org, admin, vet


def _animal(actor, name="Gauri", species="cattle"):
    return actor.post("/animals", json={"household_id": actor.household_id, "name": name, "species": species}).json()["id"]


def _report(actor, animal_id, symptoms=("eatingLess",), **kw):
    body = {"animal_id": animal_id, "idempotency_key": _key(), "identity_method": "manual_select",
            "symptoms": list(symptoms), **kw}
    r = actor.post("/cases", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _tools(case: dict) -> list[str]:
    return [e["tool"] for e in case["timeline"] if e["kind"] == "tool_call"]


def test_full_journey_with_approval_assignment_and_outcome(make_farmer):
    farmer = make_farmer("Farmer")
    org, admin, vet = _coop(make_farmer, farmer)
    cow = _animal(farmer)

    c = _report(farmer, cow, text="she is eating less since 3 days")
    assert c["status"] == "awaiting_confirmation" and c["waiting_for"] == "identity_confirmation"
    assert _tools(c) == ["lookup_animal"]
    assert c["extracted"]["suggested"] == ["eatingLess"]  # suggestion, kept apart from reported facts
    assert c["reported_symptoms"] == ["eatingLess"]

    c = farmer.post(f"/cases/{c['id']}/confirm-identity", json={"confirmed": True, "expected_version": c["version"]}).json()
    assert c["status"] == "awaiting_clarification" and c["waiting_for"] == "clarification"
    assert {q["key"] for q in c["questions"]} == {"since", "drinking"}
    assert _tools(c) == ["lookup_animal", "get_event_history", "get_reminders", "ask_clarification"]

    # Stale writes are refused.
    assert farmer.post(f"/cases/{c['id']}/answers", json={"answers": {"since": "today"}, "expected_version": 1}).status_code == 409
    assert farmer.post(f"/cases/{c['id']}/answers", json={"answers": {"since": "never"}}).status_code == 422

    c = farmer.post(f"/cases/{c['id']}/answers", json={"answers": {"since": "moreThan2", "drinking": "none"}}).json()
    # Deterministic rules: amber symptom + "not drinking" escalation => red.
    assert c["triage_level"] == "red" and c["triage_rule_version"] == "triage-v1" and c["vet_review"] == "pending"
    assert any(r["rule"] == "not_drinking" for r in c["triage_reasons"])
    assert c["status"] == "awaiting_approval" and c["waiting_for"] == "share_approval"
    assert c["share_candidates"] == [{"org_id": org["id"], "name": "Test Dairy Co-op"}]
    assert c["follow_up_due_on"] is not None
    assert "No diagnosis or medicine" in c["summary_text"] and c["summary_sources"]
    # Nothing has been shared yet: the co-op cannot see the case.
    assert admin.get(f"/cases/{c['id']}").status_code == 403
    assert admin.get(f"/orgs/{org['id']}/cases").json() == []

    c = farmer.post(f"/cases/{c['id']}/share", json={"approve": True}).json()
    assert c["status"] == "assigned" and c["delivery_status"] == "delivered"
    assert c["assignee_name"] == "Coop Vet"  # red => the assigned vet is preferred
    assert c["external_notice"] == "simulated"  # no SMS integration: never claimed as sent
    assert "request_assignment" in _tools(c)

    # Reload: the same state comes back.
    again = farmer.get(f"/cases/{c['id']}").json()
    assert again["status"] == "assigned" and again["version"] == c["version"]

    # The vet sees it in the queue and works it; the outcome resolves it.
    assert [x["id"] for x in vet.get(f"/orgs/{org['id']}/cases").json()] == [c["id"]]
    assert vet.post(f"/cases/{c['id']}/status", json={"to": "in_progress"}).json()["status"] == "in_progress"
    done = vet.post(f"/cases/{c['id']}/outcome", json={"outcome": "improved", "note": "eating again"}).json()
    assert done["status"] == "resolved" and done["outcome"] == "improved"
    kinds = [e["kind"] for e in done["timeline"]]
    assert {"state_change", "tool_call", "answer", "approval"} <= set(kinds)


def test_declined_sharing_keeps_case_private(make_farmer):
    farmer = make_farmer("Farmer")
    org, admin, _vet = _coop(make_farmer, farmer)
    c = _report(farmer, _animal(farmer), symptoms=["cantStand"], identity_confirmed=True)
    # Red flag: no questions first, straight to triage and the sharing decision.
    assert c["triage_level"] == "red" and c["status"] == "awaiting_approval"
    assert "ask_clarification" not in _tools(c)
    c = farmer.post(f"/cases/{c['id']}/share", json={"approve": False}).json()
    assert c["status"] == "follow_up_due" and c["share_decision"] == "declined" and c["delivery_status"] == "not_sent"
    assert admin.get(f"/cases/{c['id']}").status_code == 403
    assert admin.get(f"/orgs/{org['id']}/cases").json() == []
    assert admin.get(f"/orgs/{org['id']}/summary").json()["totals"]["open_alerts"] == 0
    resolved = farmer.post(f"/cases/{c['id']}/outcome", json={"outcome": "same"}).json()
    assert resolved["status"] == "resolved"


def test_without_consent_no_approval_is_requested(make_farmer):
    farmer = make_farmer("Farmer")
    c = _report(farmer, _animal(farmer), symptoms=["lame"], identity_confirmed=True)
    c = farmer.post(f"/cases/{c['id']}/answers", json={"answers": {"since": "today", "drinking": "normal"}}).json()
    assert c["triage_level"] == "amber"
    assert c["status"] == "follow_up_due" and c["share_candidates"] == []
    assert farmer.post(f"/cases/{c['id']}/share", json={"approve": True}).status_code == 409


def test_create_is_idempotent(make_farmer):
    farmer = make_farmer("Farmer")
    cow = _animal(farmer)
    body = {"animal_id": cow, "idempotency_key": _key(), "identity_method": "manual_select", "symptoms": ["dull"]}
    a, b = farmer.post("/cases", json=body).json(), farmer.post("/cases", json=body).json()
    assert a["id"] == b["id"]
    db = SessionLocal()
    try:
        assert db.query(Case).filter(Case.animal_id == cow).count() == 1
    finally:
        db.close()


def _demo_farmer(the_app, client):
    db = SessionLocal()
    try:
        reset_demo(db)
    finally:
        db.close()
    phone = DEMO_PHONES["farmer"]
    otp = client.post("/auth/demo/request-otp", json={"phone": phone}).json()["otp"]
    return authed(the_app, client.post("/auth/demo/verify", json={"phone": phone, "otp": otp}).json()["token"])


def test_failed_routing_then_retry_without_duplicates(the_app, client):
    demo = _demo_farmer(the_app, client)
    me = demo.get("/me").json()
    hh = me["households"][0]["id"]
    gauri = next(a for a in demo.get(f"/households/{hh}/animals").json() if a["name"] == "DEMO Gauri")
    c = demo.post("/cases", json={"animal_id": gauri["id"], "idempotency_key": _key(), "identity_method": "manual_select",
                                  "identity_confirmed": True, "symptoms": ["bloat"], "simulate_routing_failure": True}).json()
    c = demo.post(f"/cases/{c['id']}/share", json={"approve": True}).json()
    assert c["status"] == "routing_failed" and c["delivery_status"] == "failed" and c["can_retry"]
    assert c["last_error"] == "simulated_routing_failure" and c["waiting_for"] == "routing_retry"

    r1 = demo.post(f"/cases/{c['id']}/retry-routing").json()
    r2 = demo.post(f"/cases/{c['id']}/retry-routing").json()  # double tap
    assert r1["status"] == r2["status"] == "assigned"
    assert r2["delivery_attempts"] == 2 and r1["id"] == r2["id"]
    db = SessionLocal()
    try:
        assert db.query(Case).filter(Case.animal_id == gauri["id"]).count() == 1
    finally:
        db.close()


def test_failure_drill_is_demo_only(make_farmer):
    farmer = make_farmer("Real")
    _coop(make_farmer, farmer)
    c = _report(farmer, _animal(farmer), symptoms=["bloat"], identity_confirmed=True, simulate_routing_failure=True)
    assert farmer.post(f"/cases/{c['id']}/share", json={"approve": True}).json()["status"] == "assigned"


def test_wrong_animal_cancels_and_invalid_transitions_are_refused(make_farmer):
    farmer = make_farmer("Farmer")
    org, admin, vet = _coop(make_farmer, farmer)
    cow = _animal(farmer)
    c = _report(farmer, cow)
    assert farmer.post(f"/cases/{c['id']}/confirm-identity", json={"confirmed": False}).json()["status"] == "cancelled"

    c = _report(farmer, cow, symptoms=["dull"], identity_confirmed=True)
    assert c["status"] == "awaiting_clarification"
    # A family member cannot jump the state machine; staff cannot touch an unshared case.
    assert farmer.post(f"/cases/{c['id']}/status", json={"to": "in_progress"}).status_code == 409
    assert vet.post(f"/cases/{c['id']}/status", json={"to": "in_progress"}).status_code == 403
    # No API can set a triage level directly.
    assert farmer.post("/cases", json={"animal_id": cow, "idempotency_key": _key(), "identity_method": "manual_select",
                                       "symptoms": ["dull"], "triage_level": "green"}).status_code == 422
    assert farmer.post("/cases", json={"animal_id": cow, "idempotency_key": _key(), "identity_method": "manual_select",
                                       "symptoms": ["unicorn"]}).status_code == 422


def test_other_households_and_orgs_cannot_reach_a_case(make_farmer):
    farmer, stranger = make_farmer("Farmer"), make_farmer("Stranger")
    org, admin, vet = _coop(make_farmer, farmer)
    other_admin = make_farmer("Other Admin")
    other_org = other_admin.post("/orgs", json={"name": "Other Co-op"}).json()
    c = _report(farmer, _animal(farmer), symptoms=["cantStand"], identity_confirmed=True)
    farmer.post(f"/cases/{c['id']}/share", json={"approve": True})
    for actor in (stranger, other_admin):
        assert actor.get(f"/cases/{c['id']}").status_code == 403
        assert actor.post(f"/cases/{c['id']}/outcome", json={"outcome": "improved"}).status_code == 403
    assert other_admin.get(f"/orgs/{other_org['id']}/cases").json() == []
    assert stranger.post("/cases", json={"animal_id": c["animal_id"], "idempotency_key": _key(),
                                         "identity_method": "manual_select", "symptoms": ["dull"]}).status_code == 403


def test_every_tool_checks_permission_itself(make_farmer):
    farmer, stranger = make_farmer("Farmer"), make_farmer("Stranger")
    c = _report(farmer, _animal(farmer), identity_confirmed=True)
    db = SessionLocal()
    try:
        case = db.get(Case, c["id"])
        user = db.get(User, stranger.user["id"])
        session = db.query(AuthSession).filter(AuthSession.user_id == user.id).first()
        ctx = ToolContext(db=db, principal=Principal(user=user, session=session), case=case)
        for name, fn in REGISTRY.items():
            with pytest.raises((HTTPException, PermissionError)):
                fn(ctx)
    finally:
        db.close()


def test_agent_error_is_visible_and_resumable(make_farmer, monkeypatch):
    farmer = make_farmer("Farmer")
    c = _report(farmer, _animal(farmer))
    import app.agent.tools as tools

    real = tools.REGISTRY["get_reminders"]
    monkeypatch.setitem(tools.REGISTRY, "get_reminders", lambda ctx: (_ for _ in ()).throw(ValueError("db hiccup")))
    c = farmer.post(f"/cases/{c['id']}/confirm-identity", json={"confirmed": True}).json()
    assert c["status"] == "awaiting_confirmation"
    assert "get_reminders" in (c["last_error"] or "") and any(e["kind"] == "error" for e in c["timeline"])

    monkeypatch.setitem(tools.REGISTRY, "get_reminders", real)
    c = farmer.post(f"/cases/{c['id']}/resume").json()
    assert c["status"] == "awaiting_clarification" and c["last_error"] is None
    assert _tools(c).count("get_event_history") == 1  # completed steps are not repeated


def test_triage_engine_is_deterministic_and_rule_based():
    assert triage.evaluate([], {}).level == "green"
    assert triage.evaluate(["lame"], {}).level == "amber"
    assert triage.evaluate(["lame", "bleeding"], {}).level == "red"
    assert triage.evaluate(["lame"], {"drinking": "none"}).level == "red"
    with pytest.raises(ValueError):
        triage.evaluate(["made_up"], {})


def test_frontend_and_backend_triage_rules_are_identical():
    root = Path(__file__).resolve().parents[2]
    backend = (root / "backend" / "app" / "triage" / "rules_v1.json").read_bytes()
    frontend = (root / "frontend" / "src" / "triage" / "rules_v1.json").read_bytes()
    assert backend.replace(b"\r\n", b"\n") == frontend.replace(b"\r\n", b"\n")


def test_symptom_suggestions_respect_negation():
    from app.triage.extract import suggest_symptoms

    s = suggest_symptoms("no bleeding, but she is not eating and limping")
    assert "bleeding" in s["negated"] and "bleeding" not in s["suggested"]
    assert {"notEating", "lame"} <= set(s["suggested"])
    h = suggest_symptoms("खून नहीं है, दूध कम दे रही है")
    assert "bleeding" in h["negated"] and "lessMilk" in h["suggested"]
