"""WS2 acceptance tests: vaccine-specific reminders, strict event schema,
idempotency, transactional integrity, traceability."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from app.db import SessionLocal
from app.models import AuditLog, Event, Reminder
from app.reminders.engine import add_months


def _animal(actor, species="cattle", name="Ganga"):
    r = actor.post("/animals", json={"household_id": actor.household_id, "name": name, "species": species})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _pending(actor, animal_id) -> dict[str, dict]:
    rows = actor.get(f"/households/{actor.household_id}/reminders").json()
    return {r["type"]: r for r in rows if r["animal_id"] == animal_id}


def _event(actor, animal_id, **kw):
    body = {"animal_id": animal_id, "type": "vaccination", **kw}
    return actor.post("/events", json=body)


def test_generic_vaccination_changes_no_reminder(farmer):
    cow = _animal(farmer)
    before = _pending(farmer, cow)
    r = _event(farmer, cow, note_text="teeka laga")  # no vaccine named
    assert r.status_code == 200, r.text
    assert r.json()["vaccine"] is None and r.json()["reminder_changes"] == []
    assert _pending(farmer, cow) == before  # FMD / HS / BQ / deworm untouched


@pytest.mark.parametrize("vaccine", ["fmd", "hs", "bq"])
def test_named_vaccine_updates_only_its_reminder(farmer, vaccine):
    cow = _animal(farmer)
    before = _pending(farmer, cow)
    given = date.today() - timedelta(days=10)
    r = _event(farmer, cow, vaccine=vaccine, occurred_on=str(given))
    assert r.status_code == 200, r.text
    ev = r.json()
    after = _pending(farmer, cow)

    assert after[vaccine]["id"] != before[vaccine]["id"]
    interval = {"fmd": 6, "hs": 12, "bq": 12}[vaccine]
    assert after[vaccine]["due_on"] == str(add_months(given, interval))  # from the EVENT date, not today
    assert after[vaccine]["source_event_id"] == ev["id"]
    for other in set(before) - {vaccine}:
        assert after[other] == before[other], other

    # Traceability: the event says which reminder it completed and created …
    actions = {(c["type"], c["action"]) for c in ev["reminder_changes"]}
    assert actions == {(vaccine, "completed"), (vaccine, "created")}
    # … and the completed reminder points back at the event.
    done = [x for x in farmer.get(f"/households/{farmer.household_id}/reminders?include_done=true").json()
            if x["id"] == before[vaccine]["id"]][0]
    assert done["status"] == "done" and done["completed_by_event_id"] == ev["id"]
    assert done["completion_source"] == "event" and done["completed_on"] == str(given)


def test_deworming_event_updates_deworm_only(farmer):
    cow = _animal(farmer)
    before = _pending(farmer, cow)
    r = farmer.post("/events", json={"animal_id": cow, "type": "deworming"})
    assert r.status_code == 200
    after = _pending(farmer, cow)
    assert after["deworm"]["id"] != before["deworm"]["id"]
    assert {k: v for k, v in after.items() if k != "deworm"} == {k: v for k, v in before.items() if k != "deworm"}


def test_inapplicable_and_unknown_vaccines_are_rejected(farmer):
    buffalo = _animal(farmer, "buffalo", "Yamuna")
    r = _event(farmer, buffalo, vaccine="bq")
    assert r.status_code == 422 and r.json()["detail"] == "vaccine_not_applicable"
    assert _event(farmer, buffalo, vaccine="xyz").status_code == 422
    # The old ambiguous forms are no longer accepted.
    assert farmer.post("/events", json={"animal_id": buffalo, "type": "fmd"}).status_code == 422
    assert farmer.post("/events", json={"animal_id": buffalo, "type": "vaccination", "payload": {"vaccine": "fmd"}}).status_code == 422
    assert farmer.post("/events", json={"animal_id": buffalo, "type": "illness", "vaccine": "fmd"}).status_code == 422
    db = SessionLocal()
    try:
        assert db.query(Event).filter(Event.animal_id == buffalo).count() == 0
    finally:
        db.close()


def test_future_and_ancient_dates_rejected(farmer):
    cow = _animal(farmer)
    assert _event(farmer, cow, vaccine="fmd", occurred_on=str(date.today() + timedelta(days=1))).status_code == 422
    assert _event(farmer, cow, vaccine="fmd", occurred_on=str(date.today() - timedelta(days=5000))).status_code == 422


def test_duplicate_submission_is_idempotent(farmer):
    cow = _animal(farmer)
    cid = uuid.uuid4().hex
    first = _event(farmer, cow, vaccine="fmd", client_id=cid)
    second = _event(farmer, cow, vaccine="fmd", client_id=cid)
    assert first.status_code == second.status_code == 200
    assert second.headers.get("Idempotent-Replay") == "true"
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["reminder_changes"] == first.json()["reminder_changes"]
    db = SessionLocal()
    try:
        assert db.query(Event).filter(Event.animal_id == cow).count() == 1
        assert db.query(Reminder).filter(Reminder.animal_id == cow, Reminder.type == "fmd").count() == 2  # done + next
        assert db.query(Reminder).filter(Reminder.animal_id == cow, Reminder.type == "fmd", Reminder.status == "pending").count() == 1
    finally:
        db.close()
    # Reusing a client_id for a different event is refused.
    assert farmer.post("/events", json={"animal_id": cow, "type": "note", "client_id": cid}).status_code == 409


def test_failed_transaction_leaves_no_partial_state(farmer, monkeypatch):
    cow = _animal(farmer)
    before = _pending(farmer, cow)
    import app.routers.events as events_router

    real = events_router.apply_event

    def exploding(db, animal, ev, **kw):
        real(db, animal, ev, **kw)  # reminders change inside the transaction …
        raise RuntimeError("simulated crash after reminder update")  # … then it fails

    monkeypatch.setattr(events_router, "apply_event", exploding)
    with pytest.raises(RuntimeError):
        _event(farmer, cow, vaccine="fmd", client_id=uuid.uuid4().hex)
    monkeypatch.setattr(events_router, "apply_event", real)

    assert _pending(farmer, cow) == before
    db = SessionLocal()
    try:
        assert db.query(Event).filter(Event.animal_id == cow).count() == 0
        assert db.query(AuditLog).filter(AuditLog.action == "event.create").count() == 0
    finally:
        db.close()


def test_manual_completion_is_audited_dated_and_retry_safe(farmer):
    cow = _animal(farmer)
    hs = _pending(farmer, cow)["hs"]
    done_on = date.today() - timedelta(days=3)
    r1 = farmer.post(f"/reminders/{hs['id']}/done", json={"done_on": str(done_on)})
    r2 = farmer.post(f"/reminders/{hs['id']}/done", json={"done_on": str(done_on)})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["completion_source"] == "manual" and r1.json()["completed_on"] == str(done_on)
    assert _pending(farmer, cow)["hs"]["due_on"] == str(add_months(done_on, 12))
    db = SessionLocal()
    try:
        assert db.query(Reminder).filter(Reminder.animal_id == cow, Reminder.type == "hs").count() == 2
        assert db.query(AuditLog).filter(AuditLog.action == "reminder.complete_manual").count() == 1
    finally:
        db.close()
    assert farmer.post(f"/reminders/{hs['id']}/done", json={"done_on": str(date.today() + timedelta(days=2))}).status_code == 422


def test_reminder_rules_report_review_status(client):
    rules = client.get("/reminder-rules").json()
    assert rules["vet_review_status"] == "pending"
    bq = next(i for i in rules["items"] if i["key"] == "bq")
    assert bq["species"] == ["cattle"]


def test_reads_do_not_write(farmer):
    """Listing reminders no longer seeds/commits anything (GET is a pure read)."""
    _animal(farmer)
    db = SessionLocal()
    try:
        n = db.query(Reminder).count()
    finally:
        db.close()
    farmer.get(f"/households/{farmer.household_id}/reminders")
    db = SessionLocal()
    try:
        assert db.query(Reminder).count() == n
    finally:
        db.close()
