"""Health-case API (WS5).

People act through these endpoints; after each human step the rules-only agent
(app/agent) is advanced until it next needs a person. Every endpoint checks the
caller's access, and staff only ever see cases the family chose to share with
their organisation.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import triage
from ..agent.runner import MAX_DELIVERY_ATTEMPTS, advance, can_retry, waiting_for
from ..audit import audit
from ..auth.access import HouseholdAccess, Principal, active_assignment, consented_household_ids
from ..auth.deps import animal_access, authorize_household, current_principal, forbidden
from ..cases.state import InvalidTransition, log, transition
from ..db import get_db
from ..models import Animal, Case, CaseEvent, Organisation, User
from ..schemas import (
    CaseAnswersIn,
    CaseCreate,
    CaseEventOut,
    CaseExtractIn,
    CaseIdentityIn,
    CaseOut,
    CaseOutcomeIn,
    CaseShareIn,
    CaseStatusIn,
)
from ..triage.extract import suggest_symptoms
from .orgs import require_org_role

router = APIRouter(tags=["cases"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _share_candidates(db: Session, case: Case) -> list[dict]:
    ev = (
        db.query(CaseEvent)
        .filter(CaseEvent.case_id == case.id, CaseEvent.kind == "tool_call", CaseEvent.tool == "check_consent")
        .order_by(CaseEvent.seq.desc())
        .first()
    )
    return json.loads(ev.output_json or "{}").get("orgs", []) if ev else []


def case_out(db: Session, case: Case, *, timeline: bool = True) -> CaseOut:
    org = db.get(Organisation, case.share_org_id) if case.share_org_id else None
    assignee = db.get(User, case.assignee_user_id) if case.assignee_user_id else None
    events = (
        db.query(CaseEvent).filter(CaseEvent.case_id == case.id).order_by(CaseEvent.seq).all() if timeline else []
    )
    return CaseOut(
        id=case.id,
        household_id=case.household_id,
        animal_id=case.animal_id,
        animal_name=case.animal.name,
        species=case.animal.species,
        status=case.status,
        version=case.version,
        waiting_for=waiting_for(db, case),
        identity_method=case.identity_method,
        identity_similarity=case.identity_similarity,
        identity_confirmed=case.identity_confirmed_at is not None,
        reported_symptoms=case.reported_symptoms,
        reported_text=case.reported_text,
        answers=case.answers,
        extracted=case.extracted,
        questions=triage.questions_needed(case.reported_symptoms, case.answers)
        if case.status == "awaiting_clarification"
        else [],
        summary_text=case.summary_text,
        summary_sources=case.summary_sources,
        triage_level=case.triage_level,
        triage_rule_version=case.triage_rule_version,
        triage_reasons=case.triage_reasons,
        vet_review=triage.rules()["vet_review"],
        share_decision=case.share_decision,
        share_candidates=_share_candidates(db, case),
        share_org_id=case.share_org_id,
        share_org_name=org.name if org else None,
        assignee_name=assignee.name if assignee else None,
        delivery_status=case.delivery_status,
        external_notice=case.external_notice,
        delivery_attempts=case.delivery_attempts,
        can_retry=can_retry(case),
        last_error=case.last_error,
        follow_up_due_on=case.follow_up_due_on,
        outcome=case.outcome,
        outcome_note=case.outcome_note,
        is_demo=bool(case.household.is_demo),
        created_at=case.created_at,
        updated_at=case.updated_at,
        timeline=[
            CaseEventOut(
                seq=e.seq, at=e.at, actor_kind=e.actor_kind, kind=e.kind, from_status=e.from_status,
                to_status=e.to_status, tool=e.tool,
                input=json.loads(e.input_json) if e.input_json else None,
                output=json.loads(e.output_json) if e.output_json else None,
                message=e.message,
            )
            for e in events
        ],
    )


def _get_case(db: Session, principal: Principal, case_id: str, *, write: bool = False, member_only: bool = False) -> tuple[Case, HouseholdAccess]:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "case_not_found")
    acc = authorize_household(db, principal, case.household, "cases", write=write, member_only=member_only)
    if not acc.is_member and case.share_org_id != acc.org_id:
        raise forbidden("case_not_shared_with_your_organisation")
    return case, acc


def _check_version(case: Case, expected: int | None) -> None:
    if expected is not None and expected != case.version:
        raise HTTPException(409, "stale_version")


def _human_transition(db: Session, case: Case, acc: HouseholdAccess, principal: Principal, to: str, reason: str | None = None) -> None:
    role = "member" if acc.is_member else "staff"
    try:
        transition(db, case, to, role=role, actor_user_id=principal.user.id, reason=reason)
    except InvalidTransition as e:
        db.rollback()
        raise HTTPException(409, str(e)) from e


# ----------------------------------------------------------------- endpoints


@router.post("/cases/extract")
def extract(body: CaseExtractIn, principal: Principal = Depends(current_principal)) -> dict:
    """Suggest symptom keys from free text. Nothing is stored; the farmer confirms."""
    return suggest_symptoms(body.text)


@router.post("/cases", response_model=CaseOut)
def create_case(body: CaseCreate, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    existing = db.query(Case).filter(Case.idempotency_key == body.idempotency_key).one_or_none()
    if existing is not None:  # retry of the same report: never a duplicate case
        if existing.animal_id != body.animal_id:
            raise HTTPException(409, "idempotency_key_reused")
        _get_case(db, principal, existing.id)
        return case_out(db, existing)

    animal = db.get(Animal, body.animal_id)
    if animal is None:
        raise HTTPException(404, "Animal not found")
    authorize_household(db, principal, animal.household, "cases", write=True, member_only=True)
    unknown = set(body.symptoms) - triage.symptom_keys()
    if unknown:
        raise HTTPException(422, f"unknown_symptoms:{','.join(sorted(unknown))}")
    if not body.symptoms and not (body.text or "").strip():
        raise HTTPException(422, "describe_the_problem")

    extracted = suggest_symptoms(body.text) if body.text else {}
    case = Case(
        household_id=animal.household_id,
        animal_id=animal.id,
        created_by_user_id=principal.user.id,
        status="reported",
        idempotency_key=body.idempotency_key,
        identity_method=body.identity_method,
        identity_similarity=body.identity_similarity,
        identity_confirmed_at=_now() if body.identity_confirmed else None,
        reported_symptoms_csv=",".join(dict.fromkeys(body.symptoms)),
        reported_text=(body.text or "").strip() or None,
        extracted_json=json.dumps(extracted) if extracted else None,
        demo_fail_routing=1 if (body.simulate_routing_failure and principal.is_demo) else 0,
    )
    try:
        db.add(case)
        db.flush()
        log(db, case, "note", actor_kind="user", actor_user_id=principal.user.id,
            input={"symptoms": case.reported_symptoms, "text": case.reported_text},
            message="farmer reported a concern", to_status="reported")
        if extracted:
            log(db, case, "note", actor_kind="system", output=extracted, message="symptoms suggested from the farmer's words")
        audit(db, "case.create", principal=principal, resource_type="case", resource_id=case.id,
              household_id=case.household_id, symptoms=case.reported_symptoms)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(Case).filter(Case.idempotency_key == body.idempotency_key).one()
        return case_out(db, existing)
    advance(db, principal, case)
    return case_out(db, case)


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(case_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, _ = _get_case(db, principal, case_id)
    return case_out(db, case)


@router.get("/animals/{animal_id}/cases", response_model=list[CaseOut])
def list_animal_cases(
    ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("cases")),
    db: Session = Depends(get_db),
) -> list[CaseOut]:
    acc, animal = ctx
    q = db.query(Case).filter(Case.animal_id == animal.id)
    if not acc.is_member:
        q = q.filter(Case.share_org_id == acc.org_id)
    return [case_out(db, c, timeline=False) for c in q.order_by(Case.created_at.desc()).all()]


@router.post("/cases/{case_id}/confirm-identity", response_model=CaseOut)
def confirm_identity(case_id: str, body: CaseIdentityIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, acc = _get_case(db, principal, case_id, write=True, member_only=True)
    _check_version(case, body.expected_version)
    if case.status != "awaiting_confirmation":
        raise HTTPException(409, "not_awaiting_confirmation")
    if body.confirmed:
        case.identity_confirmed_at = _now()
        log(db, case, "answer", actor_kind="user", actor_user_id=principal.user.id, message="identity confirmed")
        db.commit()
        advance(db, principal, case)
    else:
        log(db, case, "answer", actor_kind="user", actor_user_id=principal.user.id, message="wrong animal")
        _human_transition(db, case, acc, principal, "cancelled", "family said this is not the right animal")
        db.commit()
    return case_out(db, case)


@router.post("/cases/{case_id}/answers", response_model=CaseOut)
def answer(case_id: str, body: CaseAnswersIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, _ = _get_case(db, principal, case_id, write=True, member_only=True)
    _check_version(case, body.expected_version)
    if case.status != "awaiting_clarification":
        raise HTTPException(409, "not_awaiting_clarification")
    try:
        triage.validate_answers(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    case.answers_json = json.dumps({**case.answers, **body.answers})
    log(db, case, "answer", actor_kind="user", actor_user_id=principal.user.id, input=body.answers, message="farmer answered")
    db.commit()
    advance(db, principal, case)
    return case_out(db, case)


@router.post("/cases/{case_id}/share", response_model=CaseOut)
def share(case_id: str, body: CaseShareIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    """The family's explicit approval (or refusal) before ANY record leaves the household."""
    case, _ = _get_case(db, principal, case_id, write=True, member_only=True)
    _check_version(case, body.expected_version)
    if case.status != "awaiting_approval" or case.share_decision is not None:
        raise HTTPException(409, "not_awaiting_approval")
    if body.approve:
        allowed_orgs = {o["org_id"] for o in _share_candidates(db, case)}
        org_id = body.org_id or (next(iter(allowed_orgs)) if len(allowed_orgs) == 1 else None)
        if org_id not in allowed_orgs or case.household_id not in consented_household_ids(db, org_id, "cases"):
            raise HTTPException(422, "org_not_permitted")
        case.share_decision, case.share_org_id, case.delivery_status = "approved", org_id, "pending"
    else:
        case.share_decision = "declined"
    case.share_decided_by_user_id, case.share_decided_at = principal.user.id, _now()
    log(db, case, "approval", actor_kind="user", actor_user_id=principal.user.id,
        output={"decision": case.share_decision, "org_id": case.share_org_id})
    audit(db, "case.share_decision", principal=principal, resource_type="case", resource_id=case.id,
          household_id=case.household_id, org_id=case.share_org_id, decision=case.share_decision)
    db.commit()
    advance(db, principal, case)
    return case_out(db, case)


@router.post("/cases/{case_id}/retry-routing", response_model=CaseOut)
def retry_routing(case_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    """Safe to call repeatedly: the case is never duplicated, attempts are bounded."""
    case, _ = _get_case(db, principal, case_id, write=True, member_only=True)
    if case.status == "assigned":
        return case_out(db, case)  # already delivered (e.g. a double tap)
    if case.status != "routing_failed":
        raise HTTPException(409, "not_in_routing_failed")
    if case.delivery_attempts >= MAX_DELIVERY_ATTEMPTS:
        raise HTTPException(409, "retry_limit_reached")
    case.delivery_status = "pending"
    log(db, case, "note", actor_kind="user", actor_user_id=principal.user.id, message="retry requested")
    db.commit()
    advance(db, principal, case)
    return case_out(db, case)


@router.post("/cases/{case_id}/resume", response_model=CaseOut)
def resume(case_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    """Re-run the agent from the stored state (e.g. after a recorded tool error).
    Idempotent: completed steps are not repeated."""
    case, _ = _get_case(db, principal, case_id, write=True, member_only=True)
    case.last_error = None
    db.commit()
    advance(db, principal, case)
    return case_out(db, case)


@router.post("/cases/{case_id}/status", response_model=CaseOut)
def set_status(case_id: str, body: CaseStatusIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, acc = _get_case(db, principal, case_id, write=True)
    _check_version(case, body.expected_version)
    _human_transition(db, case, acc, principal, body.to, body.note)
    audit(db, "case.status", principal=principal, resource_type="case", resource_id=case.id,
          household_id=case.household_id, org_id=acc.org_id, to=body.to)
    db.commit()
    return case_out(db, case)


@router.post("/cases/{case_id}/outcome", response_model=CaseOut)
def record_outcome(case_id: str, body: CaseOutcomeIn, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, acc = _get_case(db, principal, case_id, write=True)
    _check_version(case, body.expected_version)
    case.outcome, case.outcome_note = body.outcome, body.note
    _human_transition(db, case, acc, principal, "resolved", f"outcome: {body.outcome}")
    audit(db, "case.outcome", principal=principal, resource_type="case", resource_id=case.id,
          household_id=case.household_id, org_id=acc.org_id, outcome=body.outcome)
    db.commit()
    return case_out(db, case)


@router.post("/cases/{case_id}/cancel", response_model=CaseOut)
def cancel(case_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> CaseOut:
    case, acc = _get_case(db, principal, case_id, write=True, member_only=True)
    _human_transition(db, case, acc, principal, "cancelled", "cancelled by the family")
    db.commit()
    return case_out(db, case)


@router.get("/orgs/{org_id}/cases", response_model=list[CaseOut])
def org_case_queue(org_id: str, principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> list[CaseOut]:
    """Cases families shared with this organisation, filtered to what the caller may see."""
    om = require_org_role(db, principal, org_id)
    allowed = consented_household_ids(db, org_id, "cases")
    cases = db.query(Case).filter(Case.share_org_id == org_id, Case.household_id.in_(allowed)).order_by(Case.created_at.desc()).all() if allowed else []
    if om.role != "admin":
        cases = [c for c in cases if active_assignment(db, org_id, c.household_id, principal.user.id)]
    if cases:
        audit(db, "org.case_queue_read", principal=principal, resource_type="org", resource_id=org_id, org_id=org_id, count=len(cases))
        db.commit()
    return [case_out(db, c, timeline=False) for c in cases]
