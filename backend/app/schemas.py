"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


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


class EventCreate(BaseModel):
    animal_id: str
    type: str
    note_text: str | None = None
    source: str = "manual"
    occurred_on: date | None = None
    payload: dict | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    animal_id: str
    type: str
    note_text: str | None
    source: str
    occurred_on: date
    created_at: datetime


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    animal_id: str
    type: str
    label: str
    due_on: date
    status: str
