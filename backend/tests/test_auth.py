"""Sign-in: real phone + PIN, simulated judge-demo OTP, sessions, lockout."""
from __future__ import annotations

from app.db import SessionLocal
from app.models import AuditLog, AuthSession, User
from helpers import authed, make_demo_user, new_phone, register


def test_register_creates_user_household_and_session(the_app, client):
    a = register(the_app, client, name="Sita")
    me = a.get("/me").json()
    assert me["user"]["name"] == "Sita" and me["is_demo"] is False
    assert [h["role"] for h in me["households"]] == ["owner"]
    assert me["session_method"] == "pin"
    # Only the token hash is stored.
    db = SessionLocal()
    try:
        row = db.query(AuthSession).one()
        assert row.token_hash != a.token and len(row.token_hash) == 64
        assert "4826" not in (db.query(User).one().pin_hash or "")
    finally:
        db.close()


def test_register_validation(client):
    assert client.post("/auth/register", json={"name": "X", "phone": "1234567890", "pin": "4826"}).json()["detail"] == "invalid_phone"
    assert client.post("/auth/register", json={"name": "X", "phone": new_phone(), "pin": "1234"}).json()["detail"] == "pin_too_weak"
    assert client.post("/auth/register", json={"name": "X", "phone": new_phone(), "pin": "12a4"}).json()["detail"] == "pin_format"
    phone = new_phone()
    assert client.post("/auth/register", json={"name": "X", "phone": phone, "pin": "4826"}).status_code == 201
    assert client.post("/auth/register", json={"name": "Y", "phone": "+91" + phone, "pin": "4826"}).status_code == 409


def test_login_logout_and_session_revocation(the_app, client):
    a = register(the_app, client, name="Gita", pin="7391")
    r = client.post("/auth/login", json={"phone": a.extra["phone"], "pin": "7391"})
    assert r.status_code == 200
    second = authed(the_app, r.json()["token"])
    assert second.get("/me").status_code == 200
    assert second.post("/auth/logout").status_code == 204
    assert second.get("/me").json()["detail"] == "session_expired"
    assert a.get("/me").status_code == 200  # other sessions unaffected


def test_wrong_pin_lockout(the_app, client):
    a = register(the_app, client, name="Lock", pin="5937")
    for _ in range(5):
        assert client.post("/auth/login", json={"phone": a.extra["phone"], "pin": "0001"}).status_code == 401
    r = client.post("/auth/login", json={"phone": a.extra["phone"], "pin": "5937"})
    assert r.status_code == 429 and r.json()["detail"] == "locked"
    db = SessionLocal()
    try:
        assert db.query(AuditLog).filter(AuditLog.action == "auth.login_failed").count() == 5
    finally:
        db.close()


def test_unknown_phone_and_bad_token(client):
    assert client.post("/auth/login", json={"phone": new_phone(), "pin": "4826"}).json()["detail"] == "invalid_credentials"
    assert client.get("/me").json()["detail"] == "not_authenticated"
    assert client.get("/me", headers={"Authorization": "Bearer nope"}).json()["detail"] == "session_expired"


def test_demo_otp_flow_is_simulated_and_demo_only(the_app, client):
    db = SessionLocal()
    try:
        make_demo_user(db, "Demo Farmer", "+910000000001")
    finally:
        db.close()

    accounts = client.get("/auth/demo/accounts").json()
    assert [x["phone"] for x in accounts] == ["+910000000001"]

    otp = client.post("/auth/demo/request-otp", json={"phone": "+910000000001"}).json()
    assert otp["simulated"] is True and len(otp["otp"]) == 6 and "SIMULATED" in otp["notice"]

    assert client.post("/auth/demo/verify", json={"phone": "+910000000001", "otp": "000000" if otp["otp"] != "000000" else "111111"}).status_code == 401
    r = client.post("/auth/demo/verify", json={"phone": "+910000000001", "otp": otp["otp"]})
    assert r.status_code == 200 and r.json()["is_demo"] is True and r.json()["method"] == "demo_otp"
    # A code works once.
    assert client.post("/auth/demo/verify", json={"phone": "+910000000001", "otp": otp["otp"]}).status_code == 401

    # Real accounts cannot use the demo path, and demo accounts cannot use PIN login.
    real = register(the_app, client, name="Real")
    assert client.post("/auth/demo/request-otp", json={"phone": "+91" + real.extra["phone"]}).status_code == 404
    assert client.post("/auth/login", json={"phone": "+910000000001", "pin": "4826"}).status_code == 401


def test_demo_login_can_be_disabled(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_login_enabled", False)
    assert client.get("/auth/demo/accounts").status_code == 404
