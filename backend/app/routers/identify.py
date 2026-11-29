from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from ..auth.access import HouseholdAccess
from ..auth.deps import household_access
from ..db import get_db
from ..config import get_settings
from ..identity.embedder import get_embedder
from ..identity.images import read_upload
from ..identity.matcher import identify as run_identify
from ..identity.quality import assess_quality
from ..schemas import DuplicateCheckResult, IdentifyResult
from .animals import _check_file_count, duplicate_candidates

router = APIRouter(tags=["identify"])


@router.post("/households/{household_id}/identify", response_model=IdentifyResult)
async def identify_animal(
    file: UploadFile = File(...),
    acc: HouseholdAccess = Depends(household_access("animals")),
    db: Session = Depends(get_db),
) -> IdentifyResult:
    data = await read_upload(file)  # 422 on any unsafe/invalid file
    quality = assess_quality(data)
    if not quality.ok:
        return IdentifyResult(
            decision="low_quality",
            quality=quality,
            message="Photo saaf nahi hai. Dobara, roshni mein aur paas se lein.",
            embedder=get_embedder().name,
        )

    embedder = get_embedder()
    query = embedder.embed(data)
    return run_identify(db, acc.household.id, query, embedder.name, quality)


@router.post("/households/{household_id}/duplicate-check", response_model=DuplicateCheckResult)
async def duplicate_check(
    files: list[UploadFile] = File(...),
    acc: HouseholdAccess = Depends(household_access("animals", member_only=True)),
    db: Session = Depends(get_db),
) -> DuplicateCheckResult:
    """Before enrolling a NEW animal: does it look like one already enrolled here?
    Nothing is stored."""
    _check_file_count(files)
    embedder = get_embedder()
    vectors = []
    for f in files:
        data = await read_upload(f)
        if assess_quality(data).ok:
            vectors.append(embedder.embed(data))
    cands = duplicate_candidates(db, acc.household.id, vectors, embedder.name) if vectors else []
    return DuplicateCheckResult(candidates=cands[:3], threshold=get_settings().duplicate_threshold)
