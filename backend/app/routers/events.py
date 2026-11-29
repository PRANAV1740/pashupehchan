from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal
from ..auth.deps import animal_access, authorize_household, current_principal
from ..db import get_db
from ..models import Animal, Event
from ..reminders.engine import RuleViolation, apply_event, changes_for_event, check_vaccine_applicable
from ..schemas import EventCreate, EventOut, ReminderChangeOut

router = APIRouter(tags=["events"])


def event_to_out(db: Session, ev: Event) -> EventOut:
    payload = ev.payload or {}
    return EventOut(
        id=ev.id,
        animal_id=ev.animal_id,
        type=ev.type,
        vaccine=payload.get("vaccine"),
        note_text=ev.note_text,
        source=ev.source,
        occurred_on=ev.occurred_on,
        client_id=ev.client_id,
        created_at=ev.created_at,
        reminder_changes=[ReminderChangeOut(**c.__dict__) for c in changes_for_event(db, ev.id)],
    )


def _replay(db: Session, principal: Principal, body: EventCreate, response: Response) -> EventOut | None:
    """Same client_id seen before: return the stored event, apply nothing twice."""
    if not body.client_id:
        return None
    existing = db.query(Event).filter(Event.client_id == body.client_id).one_or_none()
    if existing is None:
        return None
    if existing.animal_id != body.animal_id or existing.type != body.type:
        raise HTTPException(409, "client_id_reused_for_different_event")
    authorize_household(db, principal, existing.animal.household, "events")
    response.headers["Idempotent-Replay"] = "true"
    return event_to_out(db, existing)


@router.post("/events", response_model=EventOut)
def create_event(
    body: EventCreate,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> EventOut:
    animal = db.get(Animal, body.animal_id)
    if animal is None:
        raise HTTPException(404, "Animal not found")
    authorize_household(db, principal, animal.household, "events", write=True)

    replay = _replay(db, principal, body, response)
    if replay is not None:
        return replay

    if body.vaccine is not None:
        try:
            check_vaccine_applicable(animal.species, body.vaccine)
        except RuleViolation as e:
            raise HTTPException(422, str(e)) from e

    payload = dict(body.payload or {})
    if body.vaccine:
        payload["vaccine"] = body.vaccine
    ev = Event(
        animal_id=animal.id,
        type=body.type,
        note_text=body.note_text,
        source=body.source,
        occurred_on=body.occurred_on or date.today(),
        client_id=body.client_id,
        created_by_user_id=principal.user.id,
    )
    ev.payload = payload or None
    # Event + reminder updates + audit commit together, or not at all.
    try:
        db.add(ev)
        db.flush()
        changes = apply_event(db, animal, ev, user_id=principal.user.id)
        audit(db, "event.create", principal=principal, resource_type="event", resource_id=ev.id,
              household_id=animal.household_id, type=ev.type, vaccine=body.vaccine,
              reminders=[f"{c.action}:{c.type}" for c in changes])
        db.commit()
    except IntegrityError:
        # A concurrent retry with the same client_id won the race: return its result.
        db.rollback()
        replay = _replay(db, principal, body, response)
        if replay is not None:
            return replay
        raise
    except RuleViolation as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    except Exception:
        db.rollback()
        raise
    return event_to_out(db, ev)


@router.get("/animals/{animal_id}/events", response_model=list[EventOut])
def list_events(
    ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("events")),
    db: Session = Depends(get_db),
) -> list[EventOut]:
    events = (
        db.query(Event)
        .filter(Event.animal_id == ctx[1].id)
        .order_by(Event.occurred_on.desc(), Event.created_at.desc())
        .all()
    )
    return [event_to_out(db, e) for e in events]
