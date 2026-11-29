"""Runs the planner until a person must act, persisting after EVERY step.

Each tool call is written to the case timeline with its input and output, then
committed, so the case survives a reload, a network drop or a server restart and
resumes exactly where it stopped. Failures are recorded on the timeline and on
``case.last_error``; they never silently disappear.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..auth.access import Principal
from ..cases.state import log, transition
from ..models import Case
from .planner import Step, next_step
from .tools import REGISTRY, ToolContext

MAX_STEPS = 30
MAX_DELIVERY_ATTEMPTS = 3


def advance(db: Session, principal: Principal, case: Case) -> Step:
    """Advance ``case`` as far as possible; returns the step it stopped on."""
    for _ in range(MAX_STEPS):
        step = next_step(db, case)
        if step.kind == "stop":
            return step
        if step.kind == "transition":
            transition(db, case, step.to, role="agent", reason=step.reason)
            db.commit()
            continue
        fn = REGISTRY[step.tool]
        ctx = ToolContext(db=db, principal=principal, case=case)
        try:
            output = fn(ctx)
        except (HTTPException, PermissionError, ValueError) as e:
            db.rollback()
            msg = getattr(e, "detail", None) or str(e)
            case.last_error = f"{step.tool}: {msg}"[:200]
            log(db, case, "error", actor_kind="agent", tool=step.tool, message=str(msg))
            db.commit()
            return Step("stop", needs="error")
        log(db, case, "tool_call", actor_kind="agent", actor_user_id=principal.user.id, tool=step.tool,
            input={"case_id": case.id, "status": case.status}, output=output)
        db.commit()
    log(db, case, "error", actor_kind="agent", message="step limit reached")
    db.commit()
    return Step("stop", needs="error")


def waiting_for(db: Session, case: Case) -> str | None:
    step = next_step(db, case)
    return step.needs if step.kind == "stop" else None


def can_retry(case: Case) -> bool:
    return case.status == "routing_failed" and case.delivery_attempts < MAX_DELIVERY_ATTEMPTS
