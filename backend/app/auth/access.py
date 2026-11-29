"""Access-control rules: the ONE place that decides who may touch a household.

Rules (enforced on the server; the UI only mirrors them):

* A household **member** (owner or member) has full access to that household.
  Only members may enrol animals, manage consent or complete reminders.
* **Organisation staff** reach a household only while the household has an
  *active consent* (not revoked, not expired) for that organisation, and only
  within the consented scopes:
    - ``admin``                 – every consented household of the org (read);
    - ``field_worker`` / ``vet`` – only households they are *assigned* to; they
      may also write ``events`` and ``cases`` when those scopes are consented.
* **Demo isolation**: a demo session only reaches demo households/orgs and a real
  session never reaches demo ones.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import Assignment, AuthSession, Consent, Household, HouseholdMember, Organisation, OrgMember, User

SCOPES: tuple[str, ...] = ("animals", "events", "reminders", "cases")
ORG_ROLES: tuple[str, ...] = ("admin", "field_worker", "vet")
STAFF_WRITE_ROLES = frozenset({"field_worker", "vet"})
STAFF_WRITE_SCOPES = frozenset({"events", "cases"})


@dataclass(frozen=True)
class Principal:
    user: User
    session: AuthSession

    @property
    def is_demo(self) -> bool:
        return bool(self.session.is_demo)


@dataclass(frozen=True)
class HouseholdAccess:
    household: Household
    via: str  # "member" | "org"
    role: str  # owner | member | admin | field_worker | vet
    org_id: str | None
    scopes: frozenset[str]
    write_scopes: frozenset[str]

    @property
    def is_member(self) -> bool:
        return self.via == "member"

    def allows(self, scope: str, write: bool = False) -> bool:
        if scope not in self.scopes:
            return False
        return scope in self.write_scopes if write else True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _active_consents_q(db: Session, household_id: str | None = None, org_id: str | None = None):
    q = db.query(Consent).filter(Consent.revoked_at.is_(None)).filter(
        or_(Consent.expires_at.is_(None), Consent.expires_at > _now())
    )
    if household_id:
        q = q.filter(Consent.household_id == household_id)
    if org_id:
        q = q.filter(Consent.org_id == org_id)
    return q


def active_consent(db: Session, household_id: str, org_id: str) -> Consent | None:
    return _active_consents_q(db, household_id, org_id).order_by(Consent.granted_at.desc()).first()


def active_assignment(db: Session, org_id: str, household_id: str, user_id: str) -> Assignment | None:
    return (
        db.query(Assignment)
        .filter(
            Assignment.org_id == org_id,
            Assignment.household_id == household_id,
            Assignment.user_id == user_id,
            Assignment.ended_at.is_(None),
        )
        .first()
    )


def same_world(principal: Principal, obj: Household | Organisation) -> bool:
    """Demo sessions see only demo records; real sessions only real ones."""
    return bool(obj.is_demo) == principal.is_demo


def membership(db: Session, user_id: str, household_id: str) -> HouseholdMember | None:
    return db.query(HouseholdMember).filter_by(household_id=household_id, user_id=user_id).one_or_none()


def resolve_household_access(db: Session, principal: Principal, household: Household) -> HouseholdAccess | None:
    if not same_world(principal, household):
        return None
    m = membership(db, principal.user.id, household.id)
    if m is not None:
        all_scopes = frozenset(SCOPES)
        return HouseholdAccess(household, "member", m.role, None, all_scopes, all_scopes)

    best: HouseholdAccess | None = None
    for om in db.query(OrgMember).filter(OrgMember.user_id == principal.user.id).all():
        consent = active_consent(db, household.id, om.org_id)
        if consent is None:
            continue
        if om.role != "admin" and active_assignment(db, om.org_id, household.id, principal.user.id) is None:
            continue
        scopes = frozenset(consent.scopes)
        writes = scopes & STAFF_WRITE_SCOPES if om.role in STAFF_WRITE_ROLES else frozenset()
        grant = HouseholdAccess(household, "org", om.role, om.org_id, scopes, writes)
        if best is None or (len(grant.write_scopes), len(grant.scopes)) > (len(best.write_scopes), len(best.scopes)):
            best = grant
    return best


def accessible_households(db: Session, principal: Principal) -> list[HouseholdAccess]:
    """Every household this principal may open, with how and why."""
    out: dict[str, HouseholdAccess] = {}
    member_hh = (
        db.query(Household)
        .join(HouseholdMember, HouseholdMember.household_id == Household.id)
        .filter(HouseholdMember.user_id == principal.user.id)
        .all()
    )
    candidates = list(member_hh)
    org_ids = [om.org_id for om in db.query(OrgMember).filter(OrgMember.user_id == principal.user.id)]
    if org_ids:
        consented_ids = {c.household_id for c in _active_consents_q(db).filter(Consent.org_id.in_(org_ids))}
        if consented_ids:
            candidates += db.query(Household).filter(Household.id.in_(consented_ids)).all()
    for hh in candidates:
        if hh.id in out:
            continue
        acc = resolve_household_access(db, principal, hh)
        if acc is not None:
            out[hh.id] = acc
    return sorted(out.values(), key=lambda a: (a.via != "member", a.household.created_at))


def org_membership(db: Session, principal: Principal, org_id: str) -> OrgMember | None:
    om = db.query(OrgMember).filter_by(org_id=org_id, user_id=principal.user.id).one_or_none()
    if om is None or not same_world(principal, om.org):
        return None
    return om


def consented_household_ids(db: Session, org_id: str, scope: str | None = None) -> set[str]:
    ids = set()
    for c in _active_consents_q(db, org_id=org_id):
        if scope is None or scope in c.scopes:
            ids.add(c.household_id)
    return ids
