"""Server-side sessions with opaque bearer tokens.

The client holds a random 256-bit token; the database stores only its SHA-256
hash, so a database leak does not leak usable sessions. Sessions expire and can be
revoked (logout) individually.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AuthSession, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; treat them as UTC.
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, method: str) -> tuple[str, AuthSession]:
    s = get_settings()
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(hours=s.demo_session_hours) if user.is_demo else timedelta(days=s.session_days)
    row = AuthSession(
        user_id=user.id,
        token_hash=hash_token(token),
        method=method,
        is_demo=user.is_demo,
        expires_at=_now() + lifetime,
    )
    db.add(row)
    return token, row


def resolve_session(db: Session, token: str) -> AuthSession | None:
    row = db.query(AuthSession).filter(AuthSession.token_hash == hash_token(token)).one_or_none()
    if row is None or row.revoked_at is not None:
        return None
    if _aware(row.expires_at) <= _now():
        return None
    return row


def touch(db: Session, row: AuthSession) -> None:
    """Record activity at most once a minute (avoids a write on every request)."""
    last = _aware(row.last_seen_at)
    if last is None or _now() - last > timedelta(minutes=1):
        row.last_seen_at = _now()
        db.commit()


def revoke(db: Session, row: AuthSession) -> None:
    row.revoked_at = _now()
