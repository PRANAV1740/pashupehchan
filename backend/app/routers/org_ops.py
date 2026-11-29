"""Organisation operations (WS7): household roster, field worklist, controlled export.

Everything is scoped to ONE organisation the caller belongs to, to households
with an active consent for it, and to the scopes each household consented to.
Field workers / vets see only households they are assigned to. Exports are
admin-only, contain only listed fields, and are audited.
"""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import Principal, active_consent
from ..auth.deps import current_principal
from ..cases.state import OPEN_STATUSES
from ..db import get_db
from ..models import Animal, Assignment, Case, Household, OrgMember, Reminder
from ..reminders.engine import SCHEDULE_KEYS
from .orgs import require_org_role, visible_household_ids

router = APIRouter(prefix="/orgs", tags=["organisations"])

def _village(hh: Household) -> str:
    return hh.village or "—"


@router.get("/{org_id}/roster")
def roster(
    org_id: str,
    village: str | None = Query(default=None, max_length=120),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Consented households with their consent scope/expiry and assigned staff."""
    om = require_org_role(db, principal, org_id)
    ids = visible_household_ids(db, om)
    out = []
    for hh in db.query(Household).filter(Household.id.in_(ids)).order_by(Household.name).all() if ids else []:
        if village and _village(hh) != village:
            continue
        consent = active_consent(db, hh.id, org_id)
        staff = [
            {"user_id": a.user_id, "name": m.user.name, "role": m.role}
            for a in db.query(Assignment).filter(Assignment.org_id == org_id, Assignment.household_id == hh.id, Assignment.ended_at.is_(None))
            for m in db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == a.user_id)
        ]
        animals = db.query(Animal).filter(Animal.household_id == hh.id).count() if "animals" in consent.scopes else None
        out.append({
            "household_id": hh.id, "name": hh.name, "village": _village(hh), "is_demo": hh.is_demo,
            "scopes": consent.scopes, "consent_expires_at": consent.expires_at, "animals": animals, "staff": staff,
        })
    audit(db, "org.roster_read", principal=principal, resource_type="org", resource_id=org_id, org_id=org_id, count=len(out))
    db.commit()
    return out


def _worklist_data(db: Session, om: OrgMember, org_id: str, village: str | None) -> dict:
    today = date.today()
    hh_by_id = {h.id: h for h in db.query(Household).filter(Household.id.in_(visible_household_ids(db, om))).all()}
    if village:
        hh_by_id = {k: h for k, h in hh_by_id.items() if _village(h) == village}

    rem_ids = visible_household_ids(db, om, "reminders") & set(hh_by_id)
    overdue = []
    if rem_ids:
        rows = (
            db.query(Reminder, Animal)
            .join(Animal, Animal.id == Reminder.animal_id)
            .filter(Animal.household_id.in_(rem_ids), Reminder.status == "pending", Reminder.due_on < today,
                    Reminder.type.in_(SCHEDULE_KEYS))
            .order_by(Reminder.due_on)
            .all()
        )
        overdue = [
            {"animal": a.name, "species": a.species, "item": r.type, "due_on": str(r.due_on),
             "days_overdue": (today - r.due_on).days, "household": hh_by_id[a.household_id].name,
             "village": _village(hh_by_id[a.household_id])}
            for r, a in rows
        ]

    case_ids = visible_household_ids(db, om, "cases") & set(hh_by_id)
    cases = (
        db.query(Case).filter(Case.share_org_id == org_id, Case.household_id.in_(case_ids), Case.status.in_(OPEN_STATUSES))
        .order_by(Case.created_at.desc()).all()
        if case_ids else []
    )
    open_cases = [
        {"case_id": c.id, "animal": c.animal.name, "level": c.triage_level, "status": c.status,
         "household": hh_by_id[c.household_id].name, "village": _village(hh_by_id[c.household_id]),
         "follow_up_due_on": str(c.follow_up_due_on) if c.follow_up_due_on else None,
         "assignee_user_id": c.assignee_user_id}
        for c in cases
    ]
    followups_overdue = [c for c in open_cases if c["follow_up_due_on"] and c["follow_up_due_on"] < str(today)]
    return {"generated_on": str(today), "overdue_vaccinations": overdue, "open_cases": open_cases,
            "followups_overdue": followups_overdue}


@router.get("/{org_id}/worklist")
def worklist(
    org_id: str,
    village: str | None = Query(default=None, max_length=120),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> dict:
    """What needs doing: overdue vaccinations, open shared cases, overdue follow-ups."""
    om = require_org_role(db, principal, org_id)
    data = _worklist_data(db, om, org_id, village)
    audit(db, "org.worklist_read", principal=principal, resource_type="org", resource_id=org_id, org_id=org_id,
          overdue=len(data["overdue_vaccinations"]), cases=len(data["open_cases"]))
    db.commit()
    return data


@router.get("/{org_id}/export.csv")
def export_csv(
    org_id: str,
    kind: str = Query(pattern="^(animals|overdue|cases)$"),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> Response:
    """Admin-only CSV of permitted fields. No phone numbers, ear-tag numbers, notes or images."""
    om = require_org_role(db, principal, org_id, ("admin",))
    buf = io.StringIO()
    w = csv.writer(buf)
    rows = 0
    if kind == "animals":
        ids = visible_household_ids(db, om, "animals")
        w.writerow(["household", "village", "animal", "species", "approx_age_months", "nose_photos_enrolled"])
        for a, h in (db.query(Animal, Household).join(Household, Household.id == Animal.household_id)
                     .filter(Household.id.in_(ids)).order_by(Household.name, Animal.name).all() if ids else []):
            w.writerow([h.name, _village(h), a.name, a.species, a.approx_age_months or "", len(a.noseprints)])
            rows += 1
    elif kind == "overdue":
        data = _worklist_data(db, om, org_id, None)["overdue_vaccinations"]
        w.writerow(["household", "village", "animal", "species", "item", "due_on", "days_overdue"])
        for r in data:
            w.writerow([r["household"], r["village"], r["animal"], r["species"], r["item"], r["due_on"], r["days_overdue"]])
            rows += 1
    else:
        data = _worklist_data(db, om, org_id, None)["open_cases"]
        w.writerow(["household", "village", "animal", "urgency", "status", "follow_up_due_on"])
        for r in data:
            w.writerow([r["household"], r["village"], r["animal"], r["level"] or "", r["status"], r["follow_up_due_on"] or ""])
            rows += 1
    audit(db, "org.export", principal=principal, resource_type="org", resource_id=org_id, org_id=org_id, kind=kind, rows=rows)
    db.commit()
    tag = "DEMO-" if principal.is_demo else ""
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pashupehchan-{tag}{kind}-{date.today()}.csv"'},
    )
