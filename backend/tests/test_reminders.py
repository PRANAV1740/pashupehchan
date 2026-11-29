"""Reminder engine via HTTP (ported from scripts/reminders_test.py)."""
from __future__ import annotations


def _reminders(client, hh_id, animal_id):
    return [r for r in client.get(f"/households/{hh_id}/reminders").json() if r["animal_id"] == animal_id]


def test_schedule_seeding_by_species(client):
    hh = client.post("/households", json={"name": "Rem Ghar"}).json()
    cow = client.post("/animals", json={"household_id": hh["id"], "name": "Ganga", "species": "cattle"}).json()
    buf = client.post("/animals", json={"household_id": hh["id"], "name": "Yamuna", "species": "buffalo"}).json()
    assert sorted(r["type"] for r in _reminders(client, hh["id"], cow["id"])) == ["bq", "deworm", "fmd", "hs"]
    assert sorted(r["type"] for r in _reminders(client, hh["id"], buf["id"])) == ["deworm", "fmd", "hs"]


def test_illness_adds_followup_and_manual_done_reschedules(client):
    hh = client.post("/households", json={"name": "Rem Ghar"}).json()
    cow = client.post("/animals", json={"household_id": hh["id"], "name": "Ganga", "species": "cattle"}).json()

    client.post("/events", json={"animal_id": cow["id"], "type": "illness", "note_text": "fever"})
    assert any(r["type"] == "followup" for r in _reminders(client, hh["id"], cow["id"]))

    deworm = next(r for r in _reminders(client, hh["id"], cow["id"]) if r["type"] == "deworm")
    client.post(f"/reminders/{deworm['id']}/done")
    deworm2 = [r for r in _reminders(client, hh["id"], cow["id"]) if r["type"] == "deworm"]
    assert len(deworm2) == 1 and deworm2[0]["due_on"] > deworm["due_on"]
