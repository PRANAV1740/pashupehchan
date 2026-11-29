"""Household → organisation consent: grant, list, revoke.

Only household members manage consent; only the owner may grant or revoke it.
Every change is audited. Revoking ends that organisation's staff assignments for
the household, and access stops immediately (access checks read live consent).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import SCOPES, HouseholdAccess, Principal, active_consent, same_world
from ..auth.deps import authorize_household, current_principal, forbidden, household_access
from ..auth.sessions import _aware
from ..db import get_db
from ..models import Assignment, Consent, Organisation
from ..schemas import ConsentIn, ConsentOut, OrgPublicOut

router = APIRouter(tags=["consent"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _status(c: Consent) -> str:
    if c.revoked_at is not None:
        return "revoked"
    exp = _aware(c.expires_at)
    if exp is not None and exp <= _now():
        return "expired"
    return "active"


def consent_out(c: Consent) -> ConsentOut:
    return ConsentOut(
        id=c.id,
        household_id=c.household_id,
        org_id=c.org_id,
        org_name=c.org.name,
        scopes=c.scopes,
        granted_by_user_id=c.granted_by_user_id,
        granted_at=c.granted_at,
        expires_at=c.expires_at,
        revoked_at=c.revoked_at,
        status=_status(c),
    )


def _org_by_code(db: Session, principal: Principal, code: str) -> Organisation:
    org = db.query(Organisation).filter(Organisation.join_code == code.strip().upper()).one_or_none()
    if org is None or not same_world(principal, org):
        raise HTTPException(404, "org_not_found")
    return org


@router.get("/orgs/lookup", response_model=OrgPublicOut)
def lookup_org(
    code: str = Query(min_length=4, max_length=12),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> OrgPublicOut:
    """Let a family see WHO a code belongs to before sharing anything."""
    org = _org_by_code(db, principal, code)
    return OrgPublicOut(id=org.id, name=org.name, kind=org.kind)


@router.get("/households/{household_id}/consents", response_model=list[ConsentOut])
def list_consents(
    acc: HouseholdAccess = Depends(household_access("animals", member_only=True)),
    db: Session = Depends(get_db),
) -> list[ConsentOut]:
    rows = db.query(Consent).filter(Consent.household_id == acc.household.id).order_by(Consent.granted_at.desc()).all()
    return [consent_out(c) for c in rows]


@router.post("/households/{household_id}/consents", response_model=ConsentOut, status_code=201)
def grant_consent(
    body: ConsentIn,
    acc: HouseholdAccess = Depends(household_access("animals", member_only=True)),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> ConsentOut:
    if acc.role != "owner":
        raise forbidden("owner_only")
    scopes = sorted(set(body.scopes))
    unknown = set(scopes) - set(SCOPES)
    if unknown:
        raise HTTPException(422, f"unknown_scopes:{','.join(sorted(unknown))}")
    org = _org_by_code(db, principal, body.org_code)

    previous = active_consent(db, acc.household.id, org.id)
    if previous is not None:  # a new grant supersedes the old one
        previous.revoked_at = _now()
        previous.revoked_by_user_id = principal.user.id
        audit(db, "consent.superseded", principal=principal, resource_type="consent", resource_id=previous.id,
              household_id=acc.household.id, org_id=org.id)

    c = Consent(
        household_id=acc.household.id,
        org_id=org.id,
        scopes_csv=",".join(scopes),
        granted_by_user_id=principal.user.id,
        expires_at=_now() + timedelta(days=body.expires_in_days) if body.expires_in_days else None,
    )
    db.add(c)
    db.flush()
    audit(db, "consent.grant", principal=principal, resource_type="consent", resource_id=c.id,
          household_id=acc.household.id, org_id=org.id, scopes=scopes, expires_at=c.expires_at)
    db.commit()
    db.refresh(c)
    return consent_out(c)


@router.post("/consents/{consent_id}/revoke", response_model=ConsentOut)
def revoke_consent(
    consent_id: str,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> ConsentOut:
    c = db.get(Consent, consent_id)
    if c is None:
        raise HTTPException(404, "consent_not_found")
    acc = authorize_household(db, principal, c.household, "animals", member_only=True)
    if acc.role != "owner":
        raise forbidden("owner_only")
    if c.revoked_at is None:
        c.revoked_at = _now()
        c.revoked_by_user_id = principal.user.id
        ended = 0
        for a in db.query(Assignment).filter(
            Assignment.org_id == c.org_id, Assignment.household_id == c.household_id, Assignment.ended_at.is_(None)
        ):
            a.ended_at = _now()
            ended += 1
        audit(db, "consent.revoke", principal=principal, resource_type="consent", resource_id=c.id,
              household_id=c.household_id, org_id=c.org_id, assignments_ended=ended)
        db.commit()
    return consent_out(c)
