"""Seeded, clearly-labelled DEMO dataset for judges.

Everything created here has ``is_demo=True``. It is reachable only through the
simulated-OTP "Judge demo" sign-in, and demo sessions can never reach real data
(see app/auth/access.py). Names are prefixed "DEMO" and phone numbers use the
non-existent +91 00000 0000x range, so nothing can be mistaken for a real farmer.

``reset_demo`` deletes ONLY demo records (and their dependants), then re-seeds.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from .models import (
    Animal,
    Assignment,
    AuditLog,
    AuthSession,
    Consent,
    DemoOtp,
    Event,
    Household,
    HouseholdMember,
    NosePrint,
    Organisation,
    OrgMember,
    Reminder,
    User,
)
from .reminders.engine import seed_reminders

DEMO_PHONES = {
    "farmer": "+910000000001",
    "farmer2": "+910000000002",
    "admin": "+910000000003",
    "field_worker": "+910000000004",
    "vet": "+910000000005",
}


def _demo_user(db: Session, key: str, name: str) -> User:
    u = User(phone=DEMO_PHONES[key], name=name, pin_hash=None, is_demo=True)
    db.add(u)
    db.flush()
    return u


def wipe_demo(db: Session) -> None:
    """Delete demo records only. Real records are never touched."""
    demo_hh = [h.id for h in db.query(Household).filter(Household.is_demo.is_(True))]
    demo_orgs = [o.id for o in db.query(Organisation).filter(Organisation.is_demo.is_(True))]
    demo_users = [u.id for u in db.query(User).filter(User.is_demo.is_(True))]
    animal_ids = [a.id for a in db.query(Animal).filter(Animal.household_id.in_(demo_hh))] if demo_hh else []

    def _del(model, *conds):
        q = db.query(model)
        for c in conds:
            q = q.filter(c)
        q.delete(synchronize_session=False)

    # Optional tables added by later workstreams (cases) are cleaned if present.
    try:
        from .models import Case, CaseEvent  # type: ignore[attr-defined]

        case_ids = [c.id for c in db.query(Case).filter(Case.household_id.in_(demo_hh))] if demo_hh else []
        if case_ids:
            _del(CaseEvent, CaseEvent.case_id.in_(case_ids))
            _del(Case, Case.id.in_(case_ids))
    except ImportError:
        pass

    if animal_ids:
        for model in (NosePrint, Event, Reminder):
            _del(model, model.animal_id.in_(animal_ids))
        _del(Animal, Animal.id.in_(animal_ids))
    if demo_hh or demo_orgs:
        _del(Assignment, Assignment.household_id.in_(demo_hh) | Assignment.org_id.in_(demo_orgs))
        _del(Consent, Consent.household_id.in_(demo_hh) | Consent.org_id.in_(demo_orgs))
    if demo_hh:
        _del(HouseholdMember, HouseholdMember.household_id.in_(demo_hh))
    if demo_orgs:
        _del(OrgMember, OrgMember.org_id.in_(demo_orgs))
    if demo_users:
        _del(AuthSession, AuthSession.user_id.in_(demo_users))
        _del(DemoOtp, DemoOtp.user_id.in_(demo_users))
        _del(AuditLog, AuditLog.actor_user_id.in_(demo_users))
        _del(HouseholdMember, HouseholdMember.user_id.in_(demo_users))
        _del(OrgMember, OrgMember.user_id.in_(demo_users))
    _del(AuditLog, AuditLog.is_demo.is_(True))
    if demo_hh:
        _del(Household, Household.id.in_(demo_hh))
    if demo_orgs:
        _del(Organisation, Organisation.id.in_(demo_orgs))
    if demo_users:
        _del(User, User.id.in_(demo_users))
    db.commit()


def seed_demo(db: Session) -> dict:
    farmer = _demo_user(db, "farmer", "DEMO Lakshmi Devi (farmer)")
    farmer2 = _demo_user(db, "farmer2", "DEMO Harpal Singh (farmer, not shared)")
    admin = _demo_user(db, "admin", "DEMO Co-op admin")
    fw = _demo_user(db, "field_worker", "DEMO Field worker")
    vet = _demo_user(db, "vet", "DEMO Veterinarian")

    org = Organisation(name="DEMO Shree Krishna Dairy Co-op", kind="coop", join_code="DEMOCOOP", is_demo=True)
    db.add(org)
    db.flush()
    db.add_all(
        [
            OrgMember(org_id=org.id, user_id=admin.id, role="admin"),
            OrgMember(org_id=org.id, user_id=fw.id, role="field_worker"),
            OrgMember(org_id=org.id, user_id=vet.id, role="vet"),
        ]
    )

    hh = Household(name="DEMO Lakshmi's household", village="DEMO Rampur", is_demo=True)
    hh2 = Household(name="DEMO Harpal's household", village="DEMO Sundarpur", is_demo=True)
    db.add_all([hh, hh2])
    db.flush()
    db.add_all(
        [
            HouseholdMember(household_id=hh.id, user_id=farmer.id, role="owner"),
            HouseholdMember(household_id=hh2.id, user_id=farmer2.id, role="owner"),
        ]
    )

    animals = []
    for h, name, species, age in (
        (hh, "DEMO Gauri", "cattle", 48),
        (hh, "DEMO Kali", "buffalo", 60),
        (hh2, "DEMO Rani", "cattle", 36),
    ):
        a = Animal(household_id=h.id, name=name, species=species, approx_age_months=age)
        db.add(a)
        animals.append(a)
    db.flush()
    db.commit()
    for a in animals:
        seed_reminders(db, a)

    # Make one vaccine overdue so the co-op worklist has something to show.
    gauri = animals[0]
    fmd = db.query(Reminder).filter(Reminder.animal_id == gauri.id, Reminder.type == "fmd").one()
    fmd.due_on = date.today() - timedelta(days=12)
    db.add(Event(animal_id=gauri.id, type="note", note_text="DEMO: seeded sample record", source="manual",
                 occurred_on=date.today() - timedelta(days=3)))

    # Lakshmi shares with the co-op; the field worker and vet are assigned to her household.
    db.add(Consent(household_id=hh.id, org_id=org.id, scopes_csv="animals,cases,events,reminders",
                   granted_by_user_id=farmer.id))
    db.add_all(
        [
            Assignment(org_id=org.id, household_id=hh.id, user_id=fw.id, assigned_by_user_id=admin.id),
            Assignment(org_id=org.id, household_id=hh.id, user_id=vet.id, assigned_by_user_id=admin.id),
        ]
    )
    db.commit()
    _seed_example_case(db, farmer, animals[1], org.id)
    return {"org_join_code": org.join_code, "phones": DEMO_PHONES}


def _seed_example_case(db: Session, farmer: User, animal: Animal, org_id: str) -> None:
    """One example case run through the REAL agent and approval path, so the co-op
    work list and a full case timeline are visible from the start of a demo."""
    import json
    import uuid as _uuid
    from datetime import datetime, timezone

    from .agent.runner import advance
    from .auth.access import Principal
    from .auth.sessions import create_session, revoke
    from .cases.state import log
    from .models import Case

    _token, sess = create_session(db, farmer, method="demo_otp")  # internal-only, revoked below
    db.flush()
    principal = Principal(user=farmer, session=sess)
    case = Case(
        household_id=animal.household_id, animal_id=animal.id, created_by_user_id=farmer.id, status="reported",
        idempotency_key=f"demo-seed-{_uuid.uuid4().hex}", identity_method="manual_select",
        identity_confirmed_at=datetime.now(timezone.utc), reported_symptoms_csv="bloat",
        reported_text="DEMO: seeded example — belly swollen since morning",
        extracted_json=json.dumps({"suggested": ["bloat"], "negated": [], "method": "keyword-v1"}),
    )
    db.add(case)
    db.flush()
    log(db, case, "note", actor_kind="user", actor_user_id=farmer.id,
        input={"symptoms": ["bloat"], "text": case.reported_text}, message="farmer reported a concern", to_status="reported")
    db.commit()
    advance(db, principal, case)  # red flag -> triage -> awaiting the family's sharing decision
    if case.status == "awaiting_approval":
        case.share_decision, case.share_org_id, case.delivery_status = "approved", org_id, "pending"
        case.share_decided_by_user_id, case.share_decided_at = farmer.id, datetime.now(timezone.utc)
        log(db, case, "approval", actor_kind="user", actor_user_id=farmer.id,
            output={"decision": "approved", "org_id": org_id})
        db.commit()
        advance(db, principal, case)  # -> assigned to the co-op's vet (red)
    revoke(db, sess)
    db.commit()


def reset_demo(db: Session) -> dict:
    wipe_demo(db)
    return seed_demo(db)
