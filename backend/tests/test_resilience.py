"""WS8 regression: log hygiene, restart mid-case, health without auth."""
from __future__ import annotations

import logging
import uuid

from fastapi.testclient import TestClient

from app.db import engine
from app.main import app
from helpers import authed, make_demo_user


def test_logs_never_contain_pins_tokens_or_otps(client, caplog, the_app):
    caplog.set_level(logging.DEBUG)
    phone, pin = "9812345670", "5824"
    reg = client.post("/auth/register", json={"name": "Log Test", "phone": phone, "pin": pin}).json()
    client.post("/auth/login", json={"phone": phone, "pin": "0000"})  # a failed attempt too
    login = client.post("/auth/login", json={"phone": phone, "pin": pin}).json()
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        make_demo_user(db, "Demo", "+910000000777")
    finally:
        db.close()
    otp = client.post("/auth/demo/request-otp", json={"phone": "+910000000777"}).json()["otp"]
    client.post("/auth/demo/verify", json={"phone": "+910000000777", "otp": otp})
    authed(the_app, login["token"]).get("/me")

    text = caplog.text
    for secret in (pin, reg["token"], login["token"], otp):
        assert secret not in text, "a secret reached the logs"


def test_case_survives_a_server_restart(make_farmer):
    farmer = make_farmer("Farmer")
    cow = farmer.post("/animals", json={"household_id": farmer.household_id, "name": "Gauri"}).json()["id"]
    c = farmer.post("/cases", json={"animal_id": cow, "idempotency_key": uuid.uuid4().hex, "identity_method": "manual_select",
                                    "identity_confirmed": True, "symptoms": ["dull"]}).json()
    assert c["status"] == "awaiting_clarification"

    # "Restart": drop every pooled connection and start a fresh app lifespan.
    engine.dispose()
    with TestClient(app, headers={"Authorization": f"Bearer {farmer.token}"}) as fresh:
        again = fresh.get(f"/cases/{c['id']}").json()
        assert again["status"] == "awaiting_clarification" and again["version"] == c["version"]
        done = fresh.post(f"/cases/{c['id']}/answers", json={"answers": {"since": "today", "drinking": "normal"}}).json()
        assert done["triage_level"] == "amber"


def test_health_is_public_and_reveals_nothing_sensitive(client):
    body = client.get("/health").json()
    assert set(body) == {"status", "embedder"}
