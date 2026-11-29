from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal
from ..auth.deps import authorize_household, current_principal, household_access
from ..db import get_db
from ..models import Animal, Reminder
from ..reminders.engine import mark_done, seed_reminders
from ..schemas import ReminderOut

router = APIRouter(tags=["reminders"])


@router.get("/households/{household_id}/reminders", response_model=list[ReminderOut])
def list_reminders(
    acc: HouseholdAccess = Depends(household_access("reminders")),
    db: Session = Depends(get_db),
) -> list[Reminder]:
    animals = db.query(Animal).filter(Animal.household_id == acc.household.id).all()
    # Lazily seed the schedule for animals that predate the reminders engine.
    for animal in animals:
        if not animal.reminders:
            seed_reminders(db, animal)
    animal_ids = [a.id for a in animals]
    if not animal_ids:
        return []
    return (
        db.query(Reminder)
        .filter(Reminder.animal_id.in_(animal_ids), Reminder.status == "pending")
        .order_by(Reminder.due_on)
        .all()
    )


@router.post("/reminders/{reminder_id}/done", response_model=ReminderOut)
def complete_reminder(
    reminder_id: str,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> Reminder:
    r = db.get(Reminder, reminder_id)
    if not r:
        raise HTTPException(404, "Reminder not found")
    authorize_household(db, principal, r.animal.household, "reminders", write=True)
    audit(db, "reminder.complete", principal=principal, resource_type="reminder", resource_id=r.id,
          household_id=r.animal.household_id, type=r.type)
    mark_done(db, r)  # marks done and schedules the next occurrence (commits)
    return r
