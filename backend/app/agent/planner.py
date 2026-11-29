"""Deterministic planner: (case state + facts already gathered) -> next step.

A pure function of what is stored, so the same case always resumes at the same
point after a reload or a restart. It stops whenever a PERSON must act:
confirm identity, answer a question, approve/decline sharing, retry routing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .. import triage
from ..models import Case, CaseEvent


@dataclass(frozen=True)
class Step:
    kind: str  # tool | transition | stop
    tool: str | None = None
    to: str | None = None
    needs: str | None = None  # what a person must do when kind == "stop"
    reason: str | None = None


def _done(db: Session, case: Case, tool: str) -> CaseEvent | None:
    return (
        db.query(CaseEvent)
        .filter(CaseEvent.case_id == case.id, CaseEvent.kind == "tool_call", CaseEvent.tool == tool)
        .order_by(CaseEvent.seq.desc())
        .first()
    )


def _tool(name: str) -> Step:
    return Step("tool", tool=name)


def _go(to: str, reason: str | None = None) -> Step:
    return Step("transition", to=to, reason=reason)


def _stop(needs: str | None) -> Step:
    return Step("stop", needs=needs)


def next_step(db: Session, case: Case) -> Step:
    s = case.status
    if s == "reported":
        return _tool("lookup_animal") if not _done(db, case, "lookup_animal") else _go("awaiting_confirmation")

    if s == "awaiting_confirmation":
        if case.identity_confirmed_at is None:
            return _stop("identity_confirmation")
        for t in ("get_event_history", "get_reminders"):
            if not _done(db, case, t):
                return _tool(t)
        return _go("context_retrieved", "permitted history retrieved")

    if s == "context_retrieved":
        if triage.questions_needed(case.reported_symptoms, case.answers):
            return _tool("ask_clarification") if not _done(db, case, "ask_clarification") else _go("awaiting_clarification")
        if case.triage_level is None:
            return _tool("evaluate_triage")
        return _go("triaged", "deterministic rules applied")

    if s == "awaiting_clarification":
        if triage.questions_needed(case.reported_symptoms, case.answers):
            return _stop("clarification")
        if case.triage_level is None:
            return _tool("evaluate_triage")
        return _go("triaged", "deterministic rules applied")

    if s == "triaged":
        if case.follow_up_due_on is None:
            return _tool("create_follow_up")
        if case.summary_text is None:
            return _tool("prepare_case_summary")
        consent_check = _done(db, case, "check_consent")
        if consent_check is None:
            return _tool("check_consent")
        orgs = json.loads(consent_check.output_json or "{}").get("orgs", [])
        if orgs:
            return _go("awaiting_approval", "an organisation could receive this case")
        return _go("follow_up_due", "no organisation has consent; family uses the helpline")

    if s == "awaiting_approval":
        if case.share_decision is None:
            return _stop("share_approval")
        if case.share_decision == "declined":
            return _go("not_shared", "family declined sharing")
        if case.delivery_status == "pending":
            return _tool("request_assignment")
        if case.delivery_status == "delivered":
            return _go("assigned", "in the organisation's queue")
        return _go("routing_failed", case.last_error)

    if s == "routing_failed":
        if case.delivery_status == "pending":
            return _tool("request_assignment")
        if case.delivery_status == "delivered":
            return _go("assigned", "delivered on retry")
        return _stop("routing_retry")

    if s == "not_shared":
        return _go("follow_up_due", "self-managed with helpline")

    if s in ("assigned", "in_progress"):
        return _stop("staff_action")
    if s == "follow_up_due":
        return _stop("outcome")
    return _stop(None)  # resolved / cancelled
