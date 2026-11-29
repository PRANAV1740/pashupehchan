"""ORM data model — the product's spine.

Every later feature (voice logging, reminders, triage, co-op view) writes into
these tables. Embeddings are stored as JSON text so the schema stays portable
across SQLite (dev) and Postgres (prod).
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Household(Base):
    __tablename__ = "households"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120))
    village: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Legacy household reference code (shown in the app footer). Access is NOT
    # granted by knowing it: co-ops get access only through a Consent record.
    share_code: Mapped[str] = mapped_column(String(12), default=lambda: _uuid()[:8].upper(), index=True)
    # Seeded demonstration data for judges. Demo sessions can only reach demo
    # records and real sessions can never reach them (see app/auth/access.py).
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    animals: Mapped[list["Animal"]] = relationship(back_populates="household", cascade="all, delete-orphan")
    members: Mapped[list["HouseholdMember"]] = relationship(back_populates="household", cascade="all, delete-orphan")


class Animal(Base):
    __tablename__ = "animals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(String(20), default="cattle")  # cattle | buffalo
    approx_age_months: Mapped[int | None] = mapped_column(nullable=True)
    # Where a government ear tag (Pashu Aadhaar) exists, store it. We do not replace it.
    ear_tag_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    household: Mapped[Household] = relationship(back_populates="animals")
    noseprints: Mapped[list["NosePrint"]] = relationship(back_populates="animal", cascade="all, delete-orphan")
    events: Mapped[list["Event"]] = relationship(back_populates="animal", cascade="all, delete-orphan")
    reminders: Mapped[list["Reminder"]] = relationship(back_populates="animal", cascade="all, delete-orphan")


class NosePrint(Base):
    """One enrolled nose photo and its fingerprint vector."""

    __tablename__ = "noseprints"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    animal_id: Mapped[str] = mapped_column(ForeignKey("animals.id"), index=True)
    embedding_json: Mapped[str] = mapped_column(Text)  # JSON list[float], L2-normalized
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    embedder: Mapped[str] = mapped_column(String(40), default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    animal: Mapped[Animal] = relationship(back_populates="noseprints")

    @property
    def embedding(self) -> list[float]:
        return json.loads(self.embedding_json)

    @embedding.setter
    def embedding(self, vector: list[float]) -> None:
        self.embedding_json = json.dumps([round(float(x), 6) for x in vector])


class Event(Base):
    """A health/record event: vaccination, illness, breeding, note, triage."""

    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    animal_id: Mapped[str] = mapped_column(ForeignKey("animals.id"), index=True)
    # vaccination | deworming | illness | breeding | note | triage. A vaccination's
    # vaccine (fmd|hs|bq) lives in payload["vaccine"]; absent = generic vaccination.
    type: Mapped[str] = mapped_column(String(30))
    note_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # structured extras
    source: Mapped[str] = mapped_column(String(20), default="manual")  # voice | icon | manual | ...
    occurred_on: Mapped[date] = mapped_column(Date, default=lambda: date.today())
    # Client-generated id: retries / offline re-sync of the same event are idempotent.
    client_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    animal: Mapped[Animal] = relationship(back_populates="events")

    @property
    def payload(self) -> dict:
        return json.loads(self.payload_json) if self.payload_json else {}

    @payload.setter
    def payload(self, value: dict | None) -> None:
        self.payload_json = json.dumps(value) if value else None


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    animal_id: Mapped[str] = mapped_column(ForeignKey("animals.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))  # vaccination | breeding | followup
    label: Mapped[str] = mapped_column(String(120))
    due_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | done | missed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Traceability (WS2): which event created this reminder, and how it was completed.
    source_event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_by_event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id"), nullable=True)
    completed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    completion_source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # event | manual

    animal: Mapped[Animal] = relationship(back_populates="reminders")


# --------------------------------------------------------------------------- #
# Identity, membership, organisations, consent and audit (WS1)
# --------------------------------------------------------------------------- #


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # E.164-style, e.g. +919812345678
    name: Mapped[str] = mapped_column(String(120))
    # pbkdf2_sha256$iterations$salt$hash. Demo accounts sign in by simulated OTP and have no PIN.
    pin_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthSession(Base):
    """A signed-in device. Only a SHA-256 hash of the bearer token is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    method: Mapped[str] = mapped_column(String(20))  # pin | demo_otp
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship()


class DemoOtp(Base):
    """Simulated one-time code for the judge demo. No SMS is ever sent."""

    __tablename__ = "demo_otps"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class HouseholdMember(Base):
    __tablename__ = "household_members"
    __table_args__ = (UniqueConstraint("household_id", "user_id", name="uq_household_member"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # owner | member
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    household: Mapped[Household] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Organisation(Base):
    """A co-operative, livestock-service MSME or vet service."""

    __tablename__ = "organisations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(20), default="coop")  # coop | msme | vet_service
    # Code a family enters to share records with this organisation (consent flow).
    join_code: Mapped[str] = mapped_column(String(12), unique=True, index=True, default=lambda: _uuid()[:8].upper())
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class OrgMember(Base):
    __tablename__ = "org_members"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_org_member"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # admin | field_worker | vet
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    org: Mapped[Organisation] = relationship()
    user: Mapped[User] = relationship()


class Assignment(Base):
    """An org staff member (field worker / vet) assigned to a consented household."""

    __tablename__ = "assignments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Consent(Base):
    """A household's permission for one organisation to access its records."""

    __tablename__ = "consents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    household_id: Mapped[str] = mapped_column(ForeignKey("households.id"), index=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)
    scopes_csv: Mapped[str] = mapped_column(String(120))  # e.g. "animals,events,reminders,cases"
    granted_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    org: Mapped[Organisation] = relationship()
    household: Mapped[Household] = relationship()

    @property
    def scopes(self) -> list[str]:
        return [s for s in self.scopes_csv.split(",") if s]


class AuditLog(Base):
    """Append-only record of sensitive reads, writes, sharing, exports and admin actions."""

    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor_kind: Mapped[str] = mapped_column(String(20), default="user")  # user | system | agent
    action: Mapped[str] = mapped_column(String(60), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    household_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    org_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
