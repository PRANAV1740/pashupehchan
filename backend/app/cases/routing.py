"""Case routing adapters.

* ``InAppQueueRouter`` — a REAL action: puts the case in the consented
  organisation's in-app queue and, where one exists, assigns the vet / field
  worker already assigned to this household. "delivered" means visible in the
  organisation's queue, nothing more.
* ``ExternalNotifyRouter`` — SIMULATED. There is no SMS / phone / 1962
  integration, so it only records ``external_notice = "simulated"``. It never
  reports a message as sent.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..auth.access import active_assignment
from ..models import Assignment, Case, OrgMember


class RoutingError(Exception):
    pass


@dataclass
class RoutingResult:
    channel: str
    delivered: bool
    org_id: str
    assignee_user_id: str | None
    external_notice: str


class InAppQueueRouter:
    channel = "in_app_queue"

    def deliver(self, db: Session, case: Case, org_id: str) -> RoutingResult:
        if case.demo_fail_routing > 0:
            # Demo-only failure drill (set only by demo sessions): fail, then recover on retry.
            case.demo_fail_routing -= 1
            raise RoutingError("simulated_routing_failure")
        preferred = ("vet", "field_worker") if case.triage_level == "red" else ("field_worker", "vet")
        assignee = None
        staff = {
            a.user_id: a
            for a in db.query(Assignment).filter(
                Assignment.org_id == org_id, Assignment.household_id == case.household_id, Assignment.ended_at.is_(None)
            )
        }
        for role in preferred:
            for m in db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.role == role):
                if m.user_id in staff and active_assignment(db, org_id, case.household_id, m.user_id):
                    assignee = m.user_id
                    break
            if assignee:
                break
        return RoutingResult(self.channel, True, org_id, assignee, "none")


class ExternalNotifyRouter:
    """Simulated SMS/call notification. Records intent only."""

    channel = "external_sms_simulated"

    def notify(self, case: Case) -> str:
        return "simulated"
