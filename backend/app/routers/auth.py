"""Sign-in endpoints.

Two separate paths:

* **Real** – phone + PIN (``/auth/register``, ``/auth/login``).
* **Judge demo (simulated)** – ``/auth/demo/*``: pick a seeded demo account, the
  server returns a one-time code *in the response* (no SMS exists), and the
  resulting session can only reach demo data. Clearly labelled ``simulated``.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import Principal, accessible_households
from ..auth.deps import current_principal, unauthorized
from ..auth.pins import PinPolicyError, check_pin_policy, hash_pin, normalise_phone, verify_pin
from ..auth.sessions import _aware, create_session, revoke
from ..config import get_settings
from ..db import get_db
from ..models import DemoOtp, Household, HouseholdMember, OrgMember, User
from ..schemas import (
    DemoAccountOut,
    DemoOtpOut,
    DemoOtpRequestIn,
    DemoOtpVerifyIn,
    LoginIn,
    MeOut,
    OrgRoleOut,
    RegisterIn,
    SessionOut,
    UserOut,
)
from .households import access_to_out

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(tags=["auth"])

OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _session_out(token: str, row, user: User) -> SessionOut:
    return SessionOut(token=token, expires_at=row.expires_at, method=row.method, is_demo=row.is_demo, user=UserOut.model_validate(user))


@router.post("/register", response_model=SessionOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)) -> SessionOut:
    phone = normalise_phone(body.phone)
    if phone is None:
        raise HTTPException(422, "invalid_phone")
    try:
        check_pin_policy(body.pin)
    except PinPolicyError as e:
        raise HTTPException(422, str(e)) from e
    if db.query(User).filter(User.phone == phone).first():
        raise HTTPException(409, "phone_taken")

    user = User(phone=phone, name=body.name.strip(), pin_hash=hash_pin(body.pin), is_demo=False)
    hh = Household(name=(body.household_name or f"{body.name.strip()} — ghar").strip(), village=body.village, is_demo=False)
    db.add_all([user, hh])
    db.flush()
    db.add(HouseholdMember(household_id=hh.id, user_id=user.id, role="owner"))
    token, row = create_session(db, user, method="pin")
    db.flush()
    audit(db, "auth.register", principal=Principal(user, row), resource_type="user", resource_id=user.id, household_id=hh.id)
    db.commit()
    return _session_out(token, row, user)


@router.post("/login", response_model=SessionOut)
def login(body: LoginIn, db: Session = Depends(get_db)) -> SessionOut:
    s = get_settings()
    phone = normalise_phone(body.phone)
    user = db.query(User).filter(User.phone == phone).one_or_none() if phone else None
    if user is None or user.is_demo:
        verify_pin(body.pin, None)  # equalise timing; demo accounts never use PINs
        raise unauthorized("invalid_credentials")

    locked_until = _aware(user.locked_until)
    if locked_until and locked_until > _now():
        raise HTTPException(429, detail="locked", headers={"Retry-After": str(int((locked_until - _now()).total_seconds()))})

    if not verify_pin(body.pin, user.pin_hash):
        user.failed_attempts = (user.failed_attempts or 0) + 1
        locked = user.failed_attempts >= s.pin_max_attempts
        if locked:
            user.locked_until = _now() + timedelta(minutes=s.pin_lockout_minutes)
            user.failed_attempts = 0
        audit(db, "auth.login_failed", actor_kind="system", resource_type="user", resource_id=user.id, locked=locked)
        db.commit()
        raise unauthorized("invalid_credentials")

    user.failed_attempts = 0
    user.locked_until = None
    token, row = create_session(db, user, method="pin")
    db.flush()
    audit(db, "auth.login", principal=Principal(user, row), resource_type="user", resource_id=user.id)
    db.commit()
    return _session_out(token, row, user)


@router.post("/logout", status_code=204, response_class=Response)
def logout(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> Response:
    revoke(db, principal.session)
    audit(db, "auth.logout", principal=principal, resource_type="user", resource_id=principal.user.id)
    db.commit()
    return Response(status_code=204)


# ----------------------------------------------------------- judge demo (simulated)


def _require_demo_enabled() -> None:
    if not get_settings().demo_login_enabled:
        raise HTTPException(404, "demo_login_disabled")


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _describe_demo_user(db: Session, user: User) -> str:
    parts = []
    for m in db.query(HouseholdMember).filter_by(user_id=user.id):
        parts.append(f"{m.role} of {m.household.name}")
    for om in db.query(OrgMember).filter_by(user_id=user.id):
        parts.append(f"{om.role.replace('_', ' ')} at {om.org.name}")
    return "; ".join(parts) or "demo account"


@router.get("/demo/accounts", response_model=list[DemoAccountOut])
def demo_accounts(db: Session = Depends(get_db)) -> list[DemoAccountOut]:
    _require_demo_enabled()
    users = db.query(User).filter(User.is_demo.is_(True)).order_by(User.created_at).all()
    return [DemoAccountOut(phone=u.phone, name=u.name, description=_describe_demo_user(db, u)) for u in users]


@router.post("/demo/request-otp", response_model=DemoOtpOut)
def demo_request_otp(body: DemoOtpRequestIn, db: Session = Depends(get_db)) -> DemoOtpOut:
    _require_demo_enabled()
    user = db.query(User).filter(User.phone == body.phone.strip(), User.is_demo.is_(True)).one_or_none()
    if user is None:
        raise HTTPException(404, "not_a_demo_account")
    # Invalidate earlier codes for this account.
    for old in db.query(DemoOtp).filter(DemoOtp.user_id == user.id, DemoOtp.used_at.is_(None)):
        old.used_at = _now()
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(DemoOtp(user_id=user.id, code_hash=_hash_code(code), expires_at=_now() + timedelta(seconds=OTP_TTL_SECONDS)))
    audit(db, "auth.demo_otp_issued", actor_kind="system", resource_type="user", resource_id=user.id, is_demo=True)
    db.commit()
    return DemoOtpOut(
        otp=code,
        expires_in_seconds=OTP_TTL_SECONDS,
        notice="SIMULATED: no SMS is sent. The code is shown here for the demo and only opens demo data.",
    )


@router.post("/demo/verify", response_model=SessionOut)
def demo_verify(body: DemoOtpVerifyIn, db: Session = Depends(get_db)) -> SessionOut:
    _require_demo_enabled()
    user = db.query(User).filter(User.phone == body.phone.strip(), User.is_demo.is_(True)).one_or_none()
    if user is None:
        raise unauthorized("invalid_code")
    otp = (
        db.query(DemoOtp)
        .filter(DemoOtp.user_id == user.id, DemoOtp.used_at.is_(None))
        .order_by(DemoOtp.created_at.desc())
        .first()
    )
    if otp is None or _aware(otp.expires_at) <= _now() or otp.attempts >= OTP_MAX_ATTEMPTS:
        raise unauthorized("invalid_code")
    if not hmac.compare_digest(otp.code_hash, _hash_code(body.otp.strip())):
        otp.attempts += 1
        db.commit()
        raise unauthorized("invalid_code")
    otp.used_at = _now()
    token, row = create_session(db, user, method="demo_otp")
    db.flush()
    audit(db, "auth.demo_login", principal=Principal(user, row), resource_type="user", resource_id=user.id)
    db.commit()
    return _session_out(token, row, user)


# ----------------------------------------------------------------------- me


@me_router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> MeOut:
    orgs = []
    for om in db.query(OrgMember).filter(OrgMember.user_id == principal.user.id).all():
        if bool(om.org.is_demo) != principal.is_demo:
            continue
        orgs.append(
            OrgRoleOut(
                org_id=om.org_id,
                org_name=om.org.name,
                kind=om.org.kind,
                role=om.role,
                join_code=om.org.join_code if om.role == "admin" else None,
            )
        )
    return MeOut(
        user=UserOut.model_validate(principal.user),
        session_method=principal.session.method,
        session_expires_at=principal.session.expires_at,
        is_demo=principal.is_demo,
        households=[access_to_out(db, a) for a in accessible_households(db, principal)],
        orgs=orgs,
    )
