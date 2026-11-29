from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal
from ..auth.deps import animal_access, authorize_household, current_principal
from ..db import get_db
from ..models import Animal, Event
from ..reminders.engine import on_event
from ..schemas import EventCreate, EventOut

router = APIRouter(tags=["events"])


@router.post("/events", response_model=EventOut)
def create_event(
    body: EventCreate,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> Event:
    animal = db.get(Animal, body.animal_id)
    if animal is None:
        raise HTTPException(404, "Animal not found")
    authorize_household(db, principal, animal.household, "events", write=True)
    ev = Event(
        animal_id=body.animal_id,
        type=body.type,
        note_text=body.note_text,
        source=body.source,
        occurred_on=body.occurred_on or date.today(),
    )
    ev.payload = body.payload
    db.add(ev)
    db.flush()
    audit(db, "event.create", principal=principal, resource_type="event", resource_id=ev.id,
          household_id=animal.household_id, type=ev.type)
    db.commit()

    on_event(db, animal, ev)  # update reminders from this event
    return ev


@router.get("/animals/{animal_id}/events", response_model=list[EventOut])
def list_events(
    ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("events")),
    db: Session = Depends(get_db),
) -> list[Event]:
    return (
        db.query(Event)
        .filter(Event.animal_id == ctx[1].id)
        .order_by(Event.occurred_on.desc(), Event.created_at.desc())
        .all()
    )
