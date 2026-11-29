from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal
from ..auth.deps import authorize_household, current_principal, household_access
from ..db import get_db
from ..models import Animal, Reminder
from ..reminders.engine import RULES_VERSION, SCHEDULE, VET_REVIEW_STATUS, complete
from ..schemas import ReminderDoneIn, ReminderOut

router = APIRouter(tags=["reminders"])


@router.get("/reminder-rules")
def reminder_rules() -> dict:
    """The schedule the engine applies, with its review status (shown to users honestly)."""
    return {
        "version": RULES_VERSION,
        "vet_review_status": VET_REVIEW_STATUS,
        "items": [
            {"key": s.key, "label": s.label, "interval_months": s.interval_months,
             "species": list(s.species), "is_vaccine": s.is_vaccine}
            for s in SCHEDULE
        ],
    }


@router.get("/households/{household_id}/reminders", response_model=list[ReminderOut])
def list_reminders(
    include_done: bool = Query(default=False),
    acc: HouseholdAccess = Depends(household_access("reminders")),
    db: Session = Depends(get_db),
) -> list[Reminder]:
    """Pure read: schedules are created when an animal is added (and backfilled by migration 0003)."""
    q = db.query(Reminder).join(Animal, Animal.id == Reminder.animal_id).filter(Animal.household_id == acc.household.id)
    if not include_done:
        q = q.filter(Reminder.status == "pending")
    return q.order_by(Reminder.due_on).all()


@router.post("/reminders/{reminder_id}/done", response_model=ReminderOut)
def complete_reminder(
    reminder_id: str,
    body: ReminderDoneIn | None = Body(default=None),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> Reminder:
    """Manual completion (an override of the event-driven path). Audited.
    Repeating it on an already-completed reminder is a no-op (safe to retry)."""
    r = db.query(Reminder).filter(Reminder.id == reminder_id).with_for_update().one_or_none()
    if r is None:
        raise HTTPException(404, "Reminder not found")
    authorize_household(db, principal, r.animal.household, "reminders", write=True)
    if r.status != "pending":
        return r
    done_on = (body.done_on if body else None) or date.today()
    try:
        changes = complete(db, r, done_on, source="manual", user_id=principal.user.id)
        audit(db, "reminder.complete_manual", principal=principal, resource_type="reminder", resource_id=r.id,
              household_id=r.animal.household_id, type=r.type, done_on=done_on,
              next_due=[str(c.due_on) for c in changes if c.action == "created"])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return r
