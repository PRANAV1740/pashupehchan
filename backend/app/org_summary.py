"""Organisation-scoped dashboard numbers.

Replaces the old global ``/coop/summary`` (which aggregated *every* household).
Only households with an active consent for this organisation are counted, and
each section only uses data whose scope the household consented to:

* ``animals``   → enrolled-animal counts and village breakdown
* ``reminders`` → vaccination coverage / overdue worklist
* ``cases``     → open red/amber health cases the family shared with this org
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from .cases.state import OPEN_STATUSES
from .models import Animal, Case, Household, Reminder
from .reminders.engine import SCHEDULE_KEYS



def build_summary(db: Session, scoped_ids: dict[str, set[str]], village: str | None = None, org_id: str | None = None) -> dict:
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

    # Alerts = open red/amber health cases the family explicitly shared with THIS
    # organisation (consent with the 'cases' scope + per-case approval).
    case_hh = scoped_ids.get("cases", set())
    open_cases = (
        db.query(Case)
        .filter(
            Case.share_org_id == org_id,
            Case.household_id.in_(case_hh),
            Case.status.in_(OPEN_STATUSES),
        )
        .order_by(Case.created_at.desc())
        .all()
        if (org_id and case_hh)
        else []
    )
    if village:  # same village filter as every other section
        open_cases = [c for c in open_cases if c.household_id in hh_by_id]
    alert_list = []
    for c in open_cases:
        a = an_by_id.get(c.animal_id)
        if a is None or c.triage_level not in ("red", "amber"):  # out of scope/filter, or not urgent
            continue
        alert_list.append(
            {
                "case_id": c.id,
                "animal": a.name,
                "species": a.species,
                "level": c.triage_level,
                "status": c.status,
                "symptoms": c.reported_symptoms,
                "date": str(c.created_at.date()),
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
            "open_cases": len(open_cases),
            "followups_overdue": sum(1 for c in open_cases if c.follow_up_due_on and c.follow_up_due_on < today),
        },
        "villages": villages,
        "overdue_list": overdue_list[:50],
        "alert_list": alert_list[:50],
    }
