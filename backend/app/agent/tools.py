"""The agent's approved tools.

Each tool is narrow, takes typed input, returns JSON-serialisable output, and
re-checks the acting user's permission itself (``authorize_household``), so a
tool can never reach data the user could not reach through the API.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .. import triage
from ..auth.access import Principal, active_consent, consented_household_ids
from ..auth.deps import authorize_household
from ..cases.routing import ExternalNotifyRouter, InAppQueueRouter, RoutingError
from ..models import Case, Consent, Event, Organisation, Reminder


@dataclass
class ToolContext:
    db: Session
    principal: Principal
    case: Case

    def require(self, scope: str, *, write: bool = False, member_only: bool = False) -> None:
        authorize_household(self.db, self.principal, self.case.household, scope, write=write, member_only=member_only)


ToolFn = Callable[[ToolContext], dict]
REGISTRY: dict[str, ToolFn] = {}


def tool(name: str):
    def deco(fn: ToolFn) -> ToolFn:
        REGISTRY[name] = fn
        return fn

    return deco


@tool("lookup_animal")
def lookup_animal(ctx: ToolContext) -> dict:
    ctx.require("animals")
    a = ctx.case.animal
    return {
        "animal_id": a.id,
        "name": a.name,
        "species": a.species,
        "approx_age_months": a.approx_age_months,
        "ear_tag_number": a.ear_tag_number,
        "identity_method": ctx.case.identity_method,
        "identity_similarity": ctx.case.identity_similarity,
    }


@tool("get_event_history")
def get_event_history(ctx: ToolContext) -> dict:
    ctx.require("events")
    rows = (
        ctx.db.query(Event)
        .filter(Event.animal_id == ctx.case.animal_id)
        .order_by(Event.occurred_on.desc(), Event.created_at.desc())
        .limit(10)
        .all()
    )
    return {"events": [{"id": e.id, "type": e.type, "vaccine": (e.payload or {}).get("vaccine"),
                        "occurred_on": str(e.occurred_on)} for e in rows]}


@tool("get_reminders")
def get_reminders(ctx: ToolContext) -> dict:
    ctx.require("reminders")
    today = date.today()
    rows = (
        ctx.db.query(Reminder)
        .filter(Reminder.animal_id == ctx.case.animal_id, Reminder.status == "pending")
        .order_by(Reminder.due_on)
        .all()
    )
    return {
        "pending": [{"id": r.id, "type": r.type, "due_on": str(r.due_on)} for r in rows],
        "overdue": [r.type for r in rows if r.due_on < today],
    }


@tool("ask_clarification")
def ask_clarification(ctx: ToolContext) -> dict:
    ctx.require("cases", write=True)
    return {"questions": triage.questions_needed(ctx.case.reported_symptoms, ctx.case.answers)}


@tool("evaluate_triage")
def evaluate_triage(ctx: ToolContext) -> dict:
    """Calls the deterministic rule engine. The agent passes facts in; it cannot
    alter what comes out."""
    ctx.require("cases", write=True)
    result = triage.evaluate(ctx.case.reported_symptoms, ctx.case.answers)
    c = ctx.case
    c.triage_level = result.level
    c.triage_rule_version = result.rule_version
    c.triage_reasons_json = json.dumps(result.reasons)
    return result.as_dict()


@tool("prepare_case_summary")
def prepare_case_summary(ctx: ToolContext) -> dict:
    """A template summary built ONLY from record fields (no free generation).
    Every line cites the record it came from."""
    ctx.require("cases", write=True)
    c, a = ctx.case, ctx.case.animal
    lines, sources = [], []
    age = f"{round(a.approx_age_months / 12)} yr" if a.approx_age_months else "age not recorded"
    lines.append(f"Animal: {a.name} ({a.species}, {age}). Identified by: {c.identity_method.replace('_', ' ')}.")
    sources.append({"field": "animal", "id": a.id})
    lines.append(f"Farmer-reported signs: {', '.join(c.reported_symptoms) or 'none selected'}.")
    sources.append({"field": "case.reported_symptoms", "id": c.id})
    if c.answers:
        lines.append("Farmer answers: " + "; ".join(f"{k}={v}" for k, v in c.answers.items()) + ".")
        sources.append({"field": "case.answers", "id": c.id})
    if ctx.principal is not None:
        try:
            ctx.require("reminders")
            overdue = [r.type for r in ctx.db.query(Reminder).filter(
                Reminder.animal_id == a.id, Reminder.status == "pending", Reminder.due_on < date.today())]
            lines.append(f"Overdue schedule items: {', '.join(overdue) or 'none'}.")
            sources.append({"field": "reminders.pending", "animal_id": a.id})
        except Exception:  # noqa: BLE001 - reminders not in scope: omit rather than guess
            pass
    lines.append(f"Urgency (rules {c.triage_rule_version}, vet review pending): {c.triage_level}.")
    sources.append({"field": "case.triage", "id": c.id})
    lines.append("No diagnosis or medicine is suggested; a veterinarian decides treatment.")
    c.summary_text = "\n".join(lines)
    c.summary_sources_json = json.dumps(sources)
    return {"summary": c.summary_text, "sources": sources}


@tool("check_consent")
def check_consent(ctx: ToolContext) -> dict:
    """Which organisations may receive this case (active consent incl. 'cases')."""
    ctx.require("cases", member_only=True)
    orgs = []
    for consent in ctx.db.query(Consent).filter(Consent.household_id == ctx.case.household_id):
        live = active_consent(ctx.db, ctx.case.household_id, consent.org_id)
        if live is not None and live.id == consent.id and "cases" in consent.scopes:
            org = ctx.db.get(Organisation, consent.org_id)
            orgs.append({"org_id": org.id, "name": org.name})
    return {"orgs": orgs}


@tool("request_assignment")
def request_assignment(ctx: ToolContext) -> dict:
    """Route an APPROVED case to the organisation's in-app queue. Reports
    success only when the queue write actually happened."""
    ctx.require("cases", member_only=True)
    c = ctx.case
    if c.share_decision != "approved" or not c.share_org_id:
        raise PermissionError("sharing_not_approved")
    if c.household_id not in consented_household_ids(ctx.db, c.share_org_id, "cases"):
        raise PermissionError("consent_missing_or_revoked")
    c.delivery_attempts += 1
    try:
        result = InAppQueueRouter().deliver(ctx.db, c, c.share_org_id)
    except RoutingError as e:
        c.delivery_status = "failed"
        c.last_error = str(e)
        return {"delivered": False, "error": str(e), "attempt": c.delivery_attempts}
    c.delivery_status = "delivered"
    c.assignee_user_id = result.assignee_user_id
    c.external_notice = ExternalNotifyRouter().notify(c)  # "simulated": no SMS/call integration exists
    c.last_error = None
    return {"delivered": True, "channel": result.channel, "org_id": result.org_id,
            "assignee_user_id": result.assignee_user_id, "external_notice": c.external_notice,
            "attempt": c.delivery_attempts}


@tool("create_follow_up")
def create_follow_up(ctx: ToolContext) -> dict:
    ctx.require("cases", write=True)
    c = ctx.case
    if c.follow_up_due_on is None:
        days = triage.rules()["follow_up_days"].get(c.triage_level or "green", 1)
        c.follow_up_due_on = date.today() + timedelta(days=days)
        ctx.db.add(Reminder(animal_id=c.animal_id, type="followup", label="Case follow-up",
                            due_on=c.follow_up_due_on, status="pending"))
    return {"follow_up_due_on": str(c.follow_up_due_on)}
