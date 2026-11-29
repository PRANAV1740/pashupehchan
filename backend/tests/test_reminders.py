"""Reminder engine via HTTP (ported from scripts/reminders_test.py)."""
from __future__ import annotations


def _reminders(actor, animal_id):
    return [r for r in actor.get(f"/households/{actor.household_id}/reminders").json() if r["animal_id"] == animal_id]


def _animal(actor, name, species):
    return actor.post("/animals", json={"household_id": actor.household_id, "name": name, "species": species}).json()


def test_schedule_seeding_by_species(farmer):
    cow = _animal(farmer, "Ganga", "cattle")
    buf = _animal(farmer, "Yamuna", "buffalo")
    assert sorted(r["type"] for r in _reminders(farmer, cow["id"])) == ["bq", "deworm", "fmd", "hs"]
    assert sorted(r["type"] for r in _reminders(farmer, buf["id"])) == ["deworm", "fmd", "hs"]


def test_illness_adds_followup_and_manual_done_reschedules(farmer):
    cow = _animal(farmer, "Ganga", "cattle")
    farmer.post("/events", json={"animal_id": cow["id"], "type": "illness", "note_text": "fever"})
    assert any(r["type"] == "followup" for r in _reminders(farmer, cow["id"]))

    deworm = next(r for r in _reminders(farmer, cow["id"]) if r["type"] == "deworm")
    farmer.post(f"/reminders/{deworm['id']}/done")
    deworm2 = [r for r in _reminders(farmer, cow["id"]) if r["type"] == "deworm"]
    assert len(deworm2) == 1 and deworm2[0]["due_on"] > deworm["due_on"]
