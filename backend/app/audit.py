"""Audit trail helper.

Adds an AuditLog row to the *current* transaction, so the audit entry commits (or
rolls back) together with the action it describes. Never put PINs, OTPs or tokens
in ``detail``.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from .models import AuditLog

_FORBIDDEN_DETAIL_KEYS = {"pin", "otp", "token", "password", "pin_hash", "code"}


def audit(
    db: Session,
    action: str,
    *,
    principal=None,
    actor_kind: str = "user",
    resource_type: str | None = None,
    resource_id: str | None = None,
    household_id: str | None = None,
    org_id: str | None = None,
    is_demo: bool | None = None,
    **detail: Any,
) -> AuditLog:
    leaked = _FORBIDDEN_DETAIL_KEYS & set(detail)
    if leaked:
        raise ValueError(f"refusing to audit secret fields: {sorted(leaked)}")
    row = AuditLog(
        actor_user_id=principal.user.id if principal is not None else None,
        actor_kind=actor_kind,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        household_id=household_id,
        org_id=org_id,
        detail_json=json.dumps(detail, default=str) if detail else None,
        is_demo=principal.is_demo if principal is not None else bool(is_demo),
    )
    db.add(row)
    return row
