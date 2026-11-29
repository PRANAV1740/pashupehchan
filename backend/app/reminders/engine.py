"""Reminder rules engine.

Plain rules, no AI. Each animal gets one pending reminder per applicable schedule
item. Only an event that *names* the item completes it:

* ``vaccination`` with ``vaccine = fmd | hs | bq`` → completes that vaccine's reminder only.
* ``vaccination`` with no vaccine (the farmer was unsure) → saved as a general event,
  and **no reminder changes**.
* ``deworming`` → completes the deworming reminder.
* ``breeding`` / ``illness`` / ``triage`` → may add a follow-up reminder.

The next due date is always calculated from the event's ``occurred_on`` date.
Functions here never commit: the caller commits the event and its reminder changes
in ONE transaction, so a failure cannot leave a half-applied state.

RULE STATUS: the intervals and species applicability below are the default
national (NDDB-style) schedule. They have **not** been reviewed by a veterinarian
for field use (``VET_REVIEW_STATUS``). Intervals (months):
  FMD every 6 · HS every 12 · BQ every 12 (cattle only) · Deworming every 3
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import Animal, Event, Reminder

RULES_VERSION = "default-schedule-v1"
VET_REVIEW_STATUS = "pending"  # pending | approved — see docs/external-reviews.md


@dataclass(frozen=True)
class Sched:
    key: str
    label: str  # default English label; the UI localizes by key and falls back to this
    interval_months: int
    initial_lead_days: int
    species: tuple[str, ...]
    is_vaccine: bool


SCHEDULE: list[Sched] = [
    Sched("fmd", "FMD vaccine", 6, 7, ("cattle", "buffalo"), True),
    Sched("deworm", "Deworming", 3, 14, ("cattle", "buffalo"), False),
    Sched("hs", "HS vaccine", 12, 30, ("cattle", "buffalo"), True),
    Sched("bq", "BQ vaccine", 12, 45, ("cattle",), True),
]
SCHED_BY_KEY = {s.key: s for s in SCHEDULE}
SCHEDULE_KEYS = frozenset(SCHED_BY_KEY)                        # everything with a recurring schedule
VACCINES = frozenset(s.key for s in SCHEDULE if s.is_vaccine)  # fmd, hs, bq
# Back-compat alias used by dashboards: "overdue schedule items" (vaccines + deworming).
VACCINE_KEYS = SCHEDULE_KEYS


class RuleViolation(ValueError):
    """An event the rules do not allow (e.g. a vaccine not used for this species)."""


@dataclass
class ReminderChange:
    reminder_id: str
    type: str
    action: str  # completed | created
    due_on: date


def _now() -> datetime:
    return datetime.now(timezone.utc)


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def vaccines_for(species: str) -> list[str]:
    return [s.key for s in SCHEDULE if s.is_vaccine and species in s.species]


def check_vaccine_applicable(species: str, vaccine: str) -> None:
    if vaccine not in VACCINES:
        raise RuleViolation("unknown_vaccine")
    if species not in SCHED_BY_KEY[vaccine].species:
        raise RuleViolation("vaccine_not_applicable")


def _pending(db: Session, animal_id: str, rtype: str) -> Reminder | None:
    # Query (not the relationship cache) so changes made earlier in this transaction are seen.
    return (
        db.query(Reminder)
        .filter(Reminder.animal_id == animal_id, Reminder.type == rtype, Reminder.status == "pending")
        .order_by(Reminder.due_on)
        .with_for_update()
        .first()
    )


def seed_reminders(db: Session, animal: Animal, *, commit: bool = True) -> bool:
    """Create any missing schedule reminders for an animal. Idempotent."""
    existing = {r.type for r in db.query(Reminder).filter(Reminder.animal_id == animal.id)}
    today = date.today()
    created = False
    for s in SCHEDULE:
        if animal.species not in s.species or s.key in existing:
            continue
        db.add(Reminder(animal_id=animal.id, type=s.key, label=s.label,
                        due_on=today + timedelta(days=s.initial_lead_days), status="pending"))
        created = True
    if created and commit:
        db.commit()
    return created


def complete(
    db: Session,
    reminder: Reminder,
    done_on: date,
    *,
    source: str,
    event: Event | None = None,
    user_id: str | None = None,
) -> list[ReminderChange]:
    """Mark ``reminder`` done and schedule its next occurrence. Does not commit."""
    reminder.status = "done"
    reminder.completed_at = _now()
    reminder.completed_on = done_on
    reminder.completed_by_event_id = event.id if event is not None else None
    reminder.completed_by_user_id = user_id
    reminder.completion_source = source
    changes = [ReminderChange(reminder.id, reminder.type, "completed", reminder.due_on)]
    s = SCHED_BY_KEY.get(reminder.type)
    if s:
        nxt = Reminder(
            animal_id=reminder.animal_id,
            type=s.key,
            label=s.label,
            due_on=add_months(done_on, s.interval_months),
            status="pending",
            source_event_id=event.id if event is not None else None,
        )
        db.add(nxt)
        db.flush()
        changes.append(ReminderChange(nxt.id, nxt.type, "created", nxt.due_on))
    return changes


def _add_followup(db: Session, animal: Animal, event: Event, rtype: str, label: str, days: int) -> list[ReminderChange]:
    if _pending(db, animal.id, rtype) is not None:
        return []
    r = Reminder(animal_id=animal.id, type=rtype, label=label, due_on=event.occurred_on + timedelta(days=days),
                 status="pending", source_event_id=event.id)
    db.add(r)
    db.flush()
    return [ReminderChange(r.id, r.type, "created", r.due_on)]


def apply_event(db: Session, animal: Animal, event: Event, *, user_id: str | None = None) -> list[ReminderChange]:
    """Update reminders for a newly logged event. Does not commit."""
    payload = event.payload or {}
    if event.type == "vaccination":
        vaccine = payload.get("vaccine")
        if not vaccine:
            return []  # generic entry: saved as a record, never clears a specific reminder
        check_vaccine_applicable(animal.species, vaccine)
        target = _pending(db, animal.id, vaccine)
        if target is None:  # e.g. legacy animal without a schedule: start one from this dose
            seed_reminders(db, animal, commit=False)
            db.flush()
            target = _pending(db, animal.id, vaccine)
        return complete(db, target, event.occurred_on, source="event", event=event, user_id=user_id) if target else []
    if event.type == "deworming":
        target = _pending(db, animal.id, "deworm")
        return complete(db, target, event.occurred_on, source="event", event=event, user_id=user_id) if target else []
    if event.type == "breeding":
        return _add_followup(db, animal, event, "breeding_check", "Pregnancy check", 60)
    if event.type == "illness":
        return _add_followup(db, animal, event, "followup", "Follow-up check", 2)
    if event.type == "triage" and payload.get("level") in ("green", "amber"):
        # Green/amber triage results promise a next-day check-in.
        return _add_followup(db, animal, event, "followup", "Follow-up check", 1)
    return []


def changes_for_event(db: Session, event_id: str) -> list[ReminderChange]:
    """Reconstruct which reminders an event completed/created (for history views)."""
    out = [
        ReminderChange(r.id, r.type, "completed", r.due_on)
        for r in db.query(Reminder).filter(Reminder.completed_by_event_id == event_id)
    ]
    out += [
        ReminderChange(r.id, r.type, "created", r.due_on)
        for r in db.query(Reminder).filter(Reminder.source_event_id == event_id)
    ]
    return out
