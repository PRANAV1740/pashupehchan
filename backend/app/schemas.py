"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    village: str | None = Field(default=None, max_length=120)


class HouseholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    village: str | None
    share_code: str
    is_demo: bool = False
    created_at: datetime


class HouseholdAccessOut(HouseholdOut):
    """A household plus how the signed-in user reaches it."""

    access_via: str  # member | org
    role: str  # owner | member | admin | field_worker | vet
    org_id: str | None = None
    org_name: str | None = None
    scopes: list[str]
    write_scopes: list[str]


# ----------------------------------------------------------------- auth (WS1)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=10, max_length=20)
    pin: str = Field(min_length=4, max_length=6)
    household_name: str | None = Field(default=None, max_length=120)
    village: str | None = Field(default=None, max_length=120)


class LoginIn(BaseModel):
    phone: str = Field(min_length=4, max_length=20)
    pin: str = Field(min_length=1, max_length=12)


class DemoOtpRequestIn(BaseModel):
    phone: str = Field(min_length=4, max_length=20)


class DemoOtpVerifyIn(BaseModel):
    phone: str = Field(min_length=4, max_length=20)
    otp: str = Field(min_length=4, max_length=8)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    phone: str
    is_demo: bool


class SessionOut(BaseModel):
    token: str
    expires_at: datetime
    method: str
    is_demo: bool
    user: UserOut


class DemoAccountOut(BaseModel):
    phone: str
    name: str
    description: str


class DemoOtpOut(BaseModel):
    simulated: bool = True
    otp: str
    expires_in_seconds: int
    notice: str


class OrgRoleOut(BaseModel):
    org_id: str
    org_name: str
    kind: str
    role: str
    join_code: str | None = None  # shown to admins only


class MeOut(BaseModel):
    user: UserOut
    session_method: str
    session_expires_at: datetime
    is_demo: bool
    households: list[HouseholdAccessOut]
    orgs: list[OrgRoleOut]


# ------------------------------------------------- organisations & consent


class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: str = Field(default="coop", pattern="^(coop|msme|vet_service)$")


class OrgOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    kind: str
    is_demo: bool


class OrgPublicOut(BaseModel):
    """What a family sees about an organisation before sharing with it."""

    id: str
    name: str
    kind: str


class OrgMemberIn(BaseModel):
    phone: str = Field(min_length=4, max_length=20)
    role: str = Field(pattern="^(admin|field_worker|vet)$")


class OrgMemberOut(BaseModel):
    user_id: str
    name: str
    phone: str
    role: str


class AssignmentIn(BaseModel):
    household_id: str
    user_id: str


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    household_id: str
    user_id: str
    created_at: datetime
    ended_at: datetime | None


class ConsentIn(BaseModel):
    org_code: str = Field(min_length=4, max_length=12)
    scopes: list[str] = Field(min_length=1)
    expires_in_days: int | None = Field(default=180, ge=1, le=365)


class ConsentOut(BaseModel):
    id: str
    household_id: str
    org_id: str
    org_name: str
    scopes: list[str]
    granted_by_user_id: str
    granted_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    status: str  # active | expired | revoked


class AnimalCreate(BaseModel):
    household_id: str
    name: str
    species: str = "cattle"
    approx_age_months: int | None = None
    ear_tag_number: str | None = None


class AnimalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    household_id: str
    name: str
    species: str
    approx_age_months: int | None
    ear_tag_number: str | None
    created_at: datetime
    noseprint_count: int = 0


class QualityReport(BaseModel):
    ok: bool
    sharpness: float
    brightness: float
    reason: str | None = None


class EnrolResult(BaseModel):
    animal: AnimalOut
    accepted_shots: int
    rejected: list[QualityReport] = Field(default_factory=list)


class MatchCandidate(BaseModel):
    animal_id: str
    name: str
    species: str
    similarity: float


class IdentifyResult(BaseModel):
    decision: str  # match | review | no_match | low_quality
    quality: QualityReport
    best: MatchCandidate | None = None
    candidates: list[MatchCandidate] = Field(default_factory=list)
    message: str
    embedder: str | None = None
    gallery_prints: int = 0         # compatible enrolled prints compared
    incompatible_prints: int = 0    # prints from another embedder/version (need re-enrolment)
    thresholds: str = "default-uncalibrated"


class DuplicateCheckResult(BaseModel):
    candidates: list[MatchCandidate] = Field(default_factory=list)
    threshold: float


EventType = Literal["vaccination", "deworming", "illness", "breeding", "note", "triage"]
VaccineKey = Literal["fmd", "hs", "bq"]
EventSource = Literal["manual", "voice", "icon", "triage", "offline", "case"]


class EventCreate(BaseModel):
    """A health-record event. Unknown types or vaccine keys are rejected (422)."""

    model_config = ConfigDict(extra="forbid")

    animal_id: str
    type: EventType
    # Only for type=vaccination. None = the farmer was unsure which vaccine: the event
    # is saved as a general record and does NOT complete any vaccine reminder.
    vaccine: VaccineKey | None = None
    note_text: str | None = Field(default=None, max_length=2000)
    source: EventSource = "manual"
    occurred_on: date | None = None
    payload: dict | None = None
    # Client-generated unique id (UUID) making retries / offline re-sync idempotent.
    client_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @model_validator(mode="after")
    def _check(self) -> "EventCreate":
        if self.vaccine is not None and self.type != "vaccination":
            raise ValueError("vaccine is only allowed for vaccination events")
        if self.payload and "vaccine" in self.payload:
            raise ValueError("send the vaccine as the top-level 'vaccine' field")
        if self.occurred_on is not None:
            if self.occurred_on > date.today():
                raise ValueError("occurred_on cannot be in the future")
            if self.occurred_on < date.today() - timedelta(days=366 * 3):
                raise ValueError("occurred_on is more than 3 years ago")
        return self


class ReminderChangeOut(BaseModel):
    reminder_id: str
    type: str
    action: str  # completed | created
    due_on: date


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    animal_id: str
    type: str
    vaccine: str | None = None
    note_text: str | None
    source: str
    occurred_on: date
    client_id: str | None = None
    created_at: datetime
    reminder_changes: list[ReminderChangeOut] = Field(default_factory=list)


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    animal_id: str
    type: str
    label: str
    due_on: date
    status: str
    completed_on: date | None = None
    completed_by_event_id: str | None = None
    completion_source: str | None = None
    source_event_id: str | None = None


class ReminderDoneIn(BaseModel):
    done_on: date | None = None

    @model_validator(mode="after")
    def _check(self) -> "ReminderDoneIn":
        if self.done_on is not None and self.done_on > date.today():
            raise ValueError("done_on cannot be in the future")
        return self


# ------------------------------------------------------------- cases (WS5)

IdentityMethod = Literal["nose_match", "nose_review", "manual_select"]
_KEY = r"^[A-Za-z0-9_-]+$"


class CaseExtractIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    animal_id: str
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=_KEY)
    identity_method: IdentityMethod
    identity_similarity: float | None = Field(default=None, ge=-1, le=1)
    identity_confirmed: bool = False
    symptoms: list[str] = Field(default_factory=list, max_length=20)
    text: str | None = Field(default=None, max_length=1000)
    # Demo sessions only: make the first routing attempt fail, to show recovery.
    simulate_routing_failure: bool = False


class VersionedIn(BaseModel):
    expected_version: int | None = None


class CaseIdentityIn(VersionedIn):
    confirmed: bool


class CaseAnswersIn(VersionedIn):
    answers: dict[str, str] = Field(min_length=1)


class CaseShareIn(VersionedIn):
    approve: bool
    org_id: str | None = None


class CaseStatusIn(VersionedIn):
    to: Literal["in_progress", "follow_up_due"]
    note: str | None = Field(default=None, max_length=300)


class CaseOutcomeIn(VersionedIn):
    outcome: Literal["improved", "same", "worse", "died", "other"]
    note: str | None = Field(default=None, max_length=500)


class CaseEventOut(BaseModel):
    seq: int
    at: datetime
    actor_kind: str
    kind: str
    from_status: str | None
    to_status: str | None
    tool: str | None
    input: dict | list | None
    output: dict | list | None
    message: str | None


class CaseOut(BaseModel):
    id: str
    household_id: str
    animal_id: str
    animal_name: str
    species: str
    status: str
    version: int
    waiting_for: str | None
    identity_method: str
    identity_similarity: float | None
    identity_confirmed: bool
    reported_symptoms: list[str]
    reported_text: str | None
    answers: dict
    extracted: dict
    questions: list[dict]
    summary_text: str | None
    summary_sources: list
    triage_level: str | None
    triage_rule_version: str | None
    triage_reasons: list
    vet_review: str
    share_decision: str | None
    share_candidates: list[dict]
    share_org_id: str | None
    share_org_name: str | None
    assignee_name: str | None
    delivery_status: str
    external_notice: str
    delivery_attempts: int
    can_retry: bool
    last_error: str | None
    follow_up_due_on: date | None
    outcome: str | None
    outcome_note: str | None
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    timeline: list[CaseEventOut] = Field(default_factory=list)
