"""Case state machine.

Only the transitions listed here are possible, and each one says WHO may make it:

* ``agent``  – the rules-only agent (app/agent), acting for the signed-in user;
* ``member`` – a member of the animal's household;
* ``staff``  – organisation staff with write access to the case (assigned
  field worker / vet, after the family approved sharing).

Arbitrary status strings and unlisted transitions raise ``InvalidTransition``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Case, CaseEvent

STATUSES = (
    "reported",
    "awaiting_confirmation",
    "context_retrieved",
    "awaiting_clarification",
    "triaged",
    "awaiting_approval",
    "assigned",
    "routing_failed",
    "not_shared",
    "in_progress",
    "follow_up_due",
    "resolved",
    "cancelled",
)
OPEN_STATUSES = tuple(s for s in STATUSES if s not in ("resolved", "cancelled"))

# (from, to) -> roles allowed to make that transition
TRANSITIONS: dict[tuple[str, str], frozenset[str]] = {}


def _allow(src: str, dst: str, *roles: str) -> None:
    TRANSITIONS[(src, dst)] = frozenset(roles)


_allow("reported", "awaiting_confirmation", "agent")
_allow("awaiting_confirmation", "context_retrieved", "agent")
_allow("context_retrieved", "awaiting_clarification", "agent")
_allow("context_retrieved", "triaged", "agent")
_allow("awaiting_clarification", "triaged", "agent")
_allow("triaged", "awaiting_approval", "agent")
_allow("triaged", "follow_up_due", "agent")          # nobody to share with: self-care + helpline
_allow("awaiting_approval", "assigned", "agent")
_allow("awaiting_approval", "routing_failed", "agent")
_allow("awaiting_approval", "not_shared", "agent")    # family declined sharing
_allow("routing_failed", "assigned", "agent")
_allow("routing_failed", "not_shared", "agent", "member")
_allow("not_shared", "follow_up_due", "agent")
_allow("assigned", "in_progress", "staff")
_allow("assigned", "follow_up_due", "staff", "member")
_allow("in_progress", "follow_up_due", "staff")
_allow("follow_up_due", "in_progress", "staff")
for _src in ("assigned", "in_progress", "follow_up_due", "not_shared"):
    _allow(_src, "resolved", "staff", "member")
for _src in OPEN_STATUSES:
    if _src not in ("resolved",):
        TRANSITIONS.setdefault((_src, "cancelled"), frozenset({"member"}))


class InvalidTransition(Exception):
    def __init__(self, src: str, dst: str, role: str):
        super().__init__(f"invalid_transition:{src}->{dst} ({role})")
        self.src, self.dst, self.role = src, dst, role


def allowed(src: str, dst: str, role: str) -> bool:
    return role in TRANSITIONS.get((src, dst), frozenset())


def _next_seq(db: Session, case_id: str) -> int:
    return (db.query(func.max(CaseEvent.seq)).filter(CaseEvent.case_id == case_id).scalar() or 0) + 1


def log(
    db: Session,
    case: Case,
    kind: str,
    *,
    actor_kind: str,
    actor_user_id: str | None = None,
    tool: str | None = None,
    input: Any = None,  # noqa: A002
    output: Any = None,
    message: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
) -> CaseEvent:
    ev = CaseEvent(
        case_id=case.id,
        seq=_next_seq(db, case.id),
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        kind=kind,
        tool=tool,
        input_json=json.dumps(input, default=str) if input is not None else None,
        output_json=json.dumps(output, default=str) if output is not None else None,
        message=message[:300] if message else None,
        from_status=from_status,
        to_status=to_status,
    )
    db.add(ev)
    db.flush()
    return ev


def transition(db: Session, case: Case, dst: str, *, role: str, actor_user_id: str | None = None, reason: str | None = None) -> None:
    if dst not in STATUSES:
        raise InvalidTransition(case.status, dst, role)
    if not allowed(case.status, dst, role):
        raise InvalidTransition(case.status, dst, role)
    src = case.status
    case.status = dst
    case.version += 1
    case.updated_at = datetime.now(timezone.utc)
    if dst == "resolved":
        case.resolved_at = datetime.now(timezone.utc)
    log(db, case, "state_change", actor_kind="agent" if role == "agent" else "user", actor_user_id=actor_user_id,
        from_status=src, to_status=dst, message=reason)
