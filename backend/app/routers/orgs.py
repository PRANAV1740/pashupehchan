"""Organisations (co-ops, livestock-service MSMEs, vet services): membership,
staff assignment and the consent-scoped dashboard.

Every query here is scoped to ONE organisation the caller belongs to, and to the
households that have an active consent for that organisation.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import (
    ORG_ROLES,
    Principal,
    active_assignment,
    active_consent,
    consented_household_ids,
    org_membership,
)
from ..auth.deps import current_principal, forbidden
from ..db import get_db
from ..models import Assignment, Household, Organisation, OrgMember, User
from ..org_summary import build_summary
from ..schemas import AssignmentIn, AssignmentOut, HouseholdOut, OrgCreate, OrgMemberIn, OrgMemberOut, OrgOut

router = APIRouter(prefix="/orgs", tags=["organisations"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def require_org_role(db: Session, principal: Principal, org_id: str, roles: tuple[str, ...] = ORG_ROLES) -> OrgMember:
    if db.get(Organisation, org_id) is None:
        raise HTTPException(404, "org_not_found")
    om = org_membership(db, principal, org_id)
    if om is None or om.role not in roles:
        raise forbidden()
    return om


def visible_household_ids(db: Session, om: OrgMember, scope: str | None = None) -> set[str]:
    """Consented households; staff other than admins see only their assignments."""
    ids = consented_household_ids(db, om.org_id, scope)
    if om.role != "admin":
        ids = {h for h in ids if active_assignment(db, om.org_id, h, om.user_id) is not None}
    return ids


@router.post("", response_model=OrgOut, status_code=201)
def create_org(body: OrgCreate, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> Organisation:
    org = Organisation(name=body.name, kind=body.kind, is_demo=principal.is_demo)
    db.add(org)
    db.flush()
    db.add(OrgMember(org_id=org.id, user_id=principal.user.id, role="admin"))
    audit(db, "org.create", principal=principal, resource_type="org", resource_id=org.id, org_id=org.id)
    db.commit()
    return org


@router.get("/{org_id}", response_model=OrgOut)
def get_org(org_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> Organisation:
    require_org_role(db, principal, org_id)
    return db.get(Organisation, org_id)


@router.get("/{org_id}/members", response_model=list[OrgMemberOut])
def list_members(org_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> list[OrgMemberOut]:
    require_org_role(db, principal, org_id, ("admin",))
    return [
        OrgMemberOut(user_id=m.user_id, name=m.user.name, phone=m.user.phone, role=m.role)
        for m in db.query(OrgMember).filter(OrgMember.org_id == org_id).order_by(OrgMember.created_at)
    ]


@router.post("/{org_id}/members", response_model=OrgMemberOut, status_code=201)
def add_member(
    org_id: str, body: OrgMemberIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)
) -> OrgMemberOut:
    require_org_role(db, principal, org_id, ("admin",))
    from ..auth.pins import normalise_phone

    phone = normalise_phone(body.phone) if not principal.is_demo else body.phone.strip()
    user = db.query(User).filter(User.phone == phone).one_or_none() if phone else None
    if user is None or bool(user.is_demo) != principal.is_demo:
        raise HTTPException(404, "user_not_found")
    existing = db.query(OrgMember).filter_by(org_id=org_id, user_id=user.id).one_or_none()
    if existing:
        existing.role = body.role
    else:
        db.add(OrgMember(org_id=org_id, user_id=user.id, role=body.role))
    audit(db, "org.member_set", principal=principal, resource_type="user", resource_id=user.id, org_id=org_id, role=body.role)
    db.commit()
    return OrgMemberOut(user_id=user.id, name=user.name, phone=user.phone, role=body.role)


@router.get("/{org_id}/households", response_model=list[HouseholdOut])
def list_org_households(org_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> list[Household]:
    om = require_org_role(db, principal, org_id)
    ids = visible_household_ids(db, om)
    return db.query(Household).filter(Household.id.in_(ids)).order_by(Household.name).all() if ids else []


@router.get("/{org_id}/assignments", response_model=list[AssignmentOut])
def list_assignments(org_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> list[Assignment]:
    om = require_org_role(db, principal, org_id)
    q = db.query(Assignment).filter(Assignment.org_id == org_id, Assignment.ended_at.is_(None))
    if om.role != "admin":
        q = q.filter(Assignment.user_id == principal.user.id)
    return q.order_by(Assignment.created_at).all()


@router.post("/{org_id}/assignments", response_model=AssignmentOut, status_code=201)
def create_assignment(
    org_id: str, body: AssignmentIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)
) -> Assignment:
    require_org_role(db, principal, org_id, ("admin",))
    if active_consent(db, body.household_id, org_id) is None:
        raise HTTPException(409, "no_active_consent")
    staff = db.query(OrgMember).filter_by(org_id=org_id, user_id=body.user_id).one_or_none()
    if staff is None or staff.role not in ("field_worker", "vet"):
        raise HTTPException(422, "assignee_must_be_field_worker_or_vet")
    existing = active_assignment(db, org_id, body.household_id, body.user_id)
    if existing:
        return existing
    a = Assignment(org_id=org_id, household_id=body.household_id, user_id=body.user_id, assigned_by_user_id=principal.user.id)
    db.add(a)
    db.flush()
    audit(db, "assignment.create", principal=principal, resource_type="assignment", resource_id=a.id,
          household_id=body.household_id, org_id=org_id, assignee=body.user_id)
    db.commit()
    return a


@router.post("/{org_id}/assignments/{assignment_id}/end", response_model=AssignmentOut)
def end_assignment(
    org_id: str, assignment_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)
) -> Assignment:
    require_org_role(db, principal, org_id, ("admin",))
    a = db.get(Assignment, assignment_id)
    if a is None or a.org_id != org_id:
        raise HTTPException(404, "assignment_not_found")
    if a.ended_at is None:
        a.ended_at = _now()
        audit(db, "assignment.end", principal=principal, resource_type="assignment", resource_id=a.id,
              household_id=a.household_id, org_id=org_id)
        db.commit()
    return a


@router.get("/{org_id}/summary")
def org_summary(
    org_id: str,
    village: str | None = Query(default=None, max_length=120),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> dict:
    om = require_org_role(db, principal, org_id)
    scoped = {s: visible_household_ids(db, om, s) for s in ("animals", "events", "reminders", "cases")}
    data = build_summary(db, scoped, village=village, org_id=org_id)
    audit(db, "org.summary_read", principal=principal, resource_type="org", resource_id=org_id, org_id=org_id,
          households=data["totals"]["households"])
    db.commit()
    org = db.get(Organisation, org_id)
    data["org"] = {"id": org.id, "name": org.name, "is_demo": org.is_demo}
    return data
