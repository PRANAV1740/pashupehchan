"""Organisation-scoped dashboard numbers.

Replaces the old global ``/coop/summary`` (which aggregated *every* household).
Only households with an active consent for this organisation are counted, and
each section only uses data whose scope the household consented to:

* ``animals``   → enrolled-animal counts and village breakdown
* ``reminders`` → vaccination coverage / overdue worklist
* ``events``    → recent red/amber triage alerts
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .models import Animal, Event, Household, Reminder
from .reminders.engine import SCHEDULE_KEYS

ALERT_WINDOW_DAYS = 7


def build_summary(db: Session, scoped_ids: dict[str, set[str]], village: str | None = None) -> dict:
    """``scoped_ids`` maps scope -> household ids this viewer may see for that scope."""
    today = date.today()
    animal_hh = scoped_ids.get("animals", set())
    households = db.query(Household).filter(Household.id.in_(animal_hh)).all() if animal_hh else []
    if village:
        households = [h for h in households if (h.village or "—") == village]
    hh_by_id = {h.id: h for h in households}
    animals = db.query(Animal).filter(Animal.household_id.in_(hh_by_id)).all() if hh_by_id else []
    an_by_id = {a.id: a for a in animals}

    def village_of(a: Animal) -> str:
        hh = hh_by_id.get(a.household_id)
        return (hh.village or "—") if hh else "—"

    rem_hh = scoped_ids.get("reminders", set())
    rem_animals = [a.id for a in animals if a.household_id in rem_hh]
    pending = (
        db.query(Reminder).filter(Reminder.animal_id.in_(rem_animals), Reminder.status == "pending").all()
        if rem_animals
        else []
    )
    overdue = [r for r in pending if r.type in SCHEDULE_KEYS and r.due_on < today]
    overdue_by_animal: dict[str, list[Reminder]] = defaultdict(list)
    for r in overdue:
        overdue_by_animal[r.animal_id].append(r)

    covered_pool = [a for a in animals if a.household_id in rem_hh]
    covered = sum(1 for a in covered_pool if a.id not in overdue_by_animal)
    coverage_pct = round(covered / len(covered_pool) * 100) if covered_pool else None

    ev_hh = scoped_ids.get("events", set())
    ev_animals = [a.id for a in animals if a.household_id in ev_hh]
    since = today - timedelta(days=ALERT_WINDOW_DAYS)
    triage_events = (
        db.query(Event)
        .filter(Event.animal_id.in_(ev_animals), Event.type == "triage", Event.occurred_on >= since)
        .order_by(Event.occurred_on.desc())
        .all()
        if ev_animals
        else []
    )
    alert_list = []
    for e in triage_events:
        level = e.payload.get("level")
        if level not in ("red", "amber"):
            continue
        a = an_by_id[e.animal_id]
        alert_list.append(
            {
                "animal": a.name,
                "species": a.species,
                "level": level,
                "symptoms": e.payload.get("symptoms", []),
                "date": str(e.occurred_on),
                "village": village_of(a),
                "household": hh_by_id[a.household_id].name,
            }
        )

    vstats: dict[str, dict] = {}
    for a in animals:
        v = village_of(a)
        vm = vstats.setdefault(v, {"village": v, "animals": 0, "covered": 0, "tracked": 0, "overdue": 0, "alerts": 0})
        vm["animals"] += 1
        if a.household_id in rem_hh:
            vm["tracked"] += 1
            if a.id not in overdue_by_animal:
                vm["covered"] += 1
        vm["overdue"] += len(overdue_by_animal.get(a.id, []))
    for al in alert_list:
        vstats[al["village"]]["alerts"] += 1
    villages = [
        {
            "village": vm["village"],
            "animals": vm["animals"],
            "coverage_pct": round(vm["covered"] / vm["tracked"] * 100) if vm["tracked"] else None,
            "overdue": vm["overdue"],
            "alerts": vm["alerts"],
        }
        for vm in vstats.values()
    ]
    villages.sort(key=lambda x: (-x["overdue"], -x["alerts"], x["village"]))

    overdue_list = sorted(
        (
            {
                "animal": an_by_id[r.animal_id].name,
                "species": an_by_id[r.animal_id].species,
                "vaccine": r.type,
                "days_overdue": (today - r.due_on).days,
                "village": village_of(an_by_id[r.animal_id]),
                "household": hh_by_id[an_by_id[r.animal_id].household_id].name,
            }
            for r in overdue
        ),
        key=lambda x: -x["days_overdue"],
    )

    return {
        "generated_on": str(today),
        "totals": {
            "households": len(households),
            "animals": len(animals),
            "villages": len(vstats),
            "coverage_pct": coverage_pct,
            "overdue_vaccinations": len(overdue),
            "open_alerts": len(alert_list),
        },
        "villages": villages,
        "overdue_list": overdue_list[:50],
        "alert_list": alert_list[:50],
    }
