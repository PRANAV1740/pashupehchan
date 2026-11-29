"""FastAPI dependencies for authentication and authorisation.

401 = not signed in / session expired.  403 = signed in but not allowed.
404 = the record does not exist (checked before permissions, so 403 never
reveals anything beyond "you may not").
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..models import Animal, Household
from .access import HouseholdAccess, Principal, resolve_household_access
from .sessions import resolve_session, touch

_bearer = HTTPBearer(auto_error=False)


def unauthorized(code: str) -> HTTPException:
    return HTTPException(401, detail=code, headers={"WWW-Authenticate": "Bearer"})


def forbidden(code: str = "forbidden") -> HTTPException:
    return HTTPException(403, detail=code)


def current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise unauthorized("not_authenticated")
    row = resolve_session(db, creds.credentials)
    if row is None:
        raise unauthorized("session_expired")
    touch(db, row)
    return Principal(user=row.user, session=row)


def authorize_household(
    db: Session,
    principal: Principal,
    household: Household,
    scope: str,
    *,
    write: bool = False,
    member_only: bool = False,
    audit_action: str | None = None,
) -> HouseholdAccess:
    access = resolve_household_access(db, principal, household)
    if access is None:
        raise forbidden()
    if member_only and not access.is_member:
        raise forbidden("members_only")
    if not access.allows(scope, write=write):
        raise forbidden("scope_not_permitted")
    if not access.is_member:
        # Organisation staff touching a family's records is always audited.
        audit(
            db,
            audit_action or (f"{scope}.write" if write else f"{scope}.read"),
            principal=principal,
            resource_type="household",
            resource_id=household.id,
            household_id=household.id,
            org_id=access.org_id,
            role=access.role,
        )
        db.commit()
    return access


def household_access(scope: str, *, write: bool = False, member_only: bool = False) -> Callable[..., HouseholdAccess]:
    def dep(
        household_id: str,
        principal: Principal = Depends(current_principal),
        db: Session = Depends(get_db),
    ) -> HouseholdAccess:
        hh = db.get(Household, household_id)
        if hh is None:
            raise HTTPException(404, "Household not found")
        return authorize_household(db, principal, hh, scope, write=write, member_only=member_only)

    return dep


def animal_access(scope: str, *, write: bool = False, member_only: bool = False) -> Callable[..., tuple[HouseholdAccess, Animal]]:
    def dep(
        animal_id: str,
        principal: Principal = Depends(current_principal),
        db: Session = Depends(get_db),
    ) -> tuple[HouseholdAccess, Animal]:
        animal = db.get(Animal, animal_id)
        if animal is None:
            raise HTTPException(404, "Animal not found")
        acc = authorize_household(db, principal, animal.household, scope, write=write, member_only=member_only)
        return acc, animal

    return dep
