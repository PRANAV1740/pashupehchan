"""Retired public co-op endpoints.

The old ``/coop`` page and ``/coop/summary`` aggregated EVERY household without
sign-in or consent. They are replaced by the consent-scoped, authenticated
``/orgs/{org_id}/summary`` and the in-app organisation dashboard.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["coop"])

_GONE = (
    "The public co-op dashboard was retired because it exposed all households without consent. "
    "Sign in as an organisation member and use /orgs/{org_id}/summary (or the app's organisation view)."
)


@router.get("/coop", include_in_schema=False)
def coop_page() -> None:
    raise HTTPException(410, _GONE)


@router.get("/coop/summary", include_in_schema=False)
def coop_summary() -> None:
    raise HTTPException(410, _GONE)
