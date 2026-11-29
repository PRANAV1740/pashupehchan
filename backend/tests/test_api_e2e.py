"""Full HTTP path the PWA uses (ported from scripts/e2e_http_test.py), now as a
signed-in farmer."""
from __future__ import annotations

from helpers import flat_image, make_nose, seed_household_with_animals


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["embedder"]


def test_enrol_identify_quality_gate_events(farmer):
    ids = seed_household_with_animals(farmer)
    hh = farmer.household_id

    r = farmer.post(f"/households/{hh}/identify", files={"file": ("p.jpg", make_nose(7, 99), "image/jpeg")}).json()
    assert r["decision"] == "match" and r["best"]["name"] == "Radha", r

    rq = farmer.post(f"/households/{hh}/identify", files={"file": ("f.jpg", flat_image(), "image/jpeg")}).json()
    assert rq["decision"] == "low_quality", rq

    farmer.post("/events", json={"animal_id": ids["Shyama"], "type": "note", "note_text": "ok"})
    evs = farmer.get(f"/animals/{ids['Shyama']}/events").json()
    assert [e["type"] for e in evs] == ["note"]
