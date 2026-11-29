from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal
from ..auth.deps import animal_access, authorize_household, current_principal
from ..config import get_settings
from ..db import get_db
from ..identity.embedder import get_embedder
from ..identity.quality import assess_quality
from ..models import Animal, Household, NosePrint
from ..reminders.engine import seed_reminders
from ..schemas import AnimalCreate, AnimalOut, EnrolResult
from .households import animal_to_out

router = APIRouter(prefix="/animals", tags=["animals"])


@router.post("", response_model=AnimalOut)
def create_animal(
    body: AnimalCreate,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> AnimalOut:
    hh = db.get(Household, body.household_id)
    if hh is None:
        raise HTTPException(404, "Household not found")
    authorize_household(db, principal, hh, "animals", write=True, member_only=True)
    animal = Animal(
        household_id=body.household_id,
        name=body.name,
        species=body.species,
        approx_age_months=body.approx_age_months,
        ear_tag_number=body.ear_tag_number,
    )
    db.add(animal)
    db.flush()
    seed_reminders(db, animal, commit=False)  # start the schedule in the same transaction
    audit(db, "animal.create", principal=principal, resource_type="animal", resource_id=animal.id, household_id=hh.id)
    db.commit()
    return animal_to_out(animal)


@router.get("/{animal_id}", response_model=AnimalOut)
def get_animal(ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("animals"))) -> AnimalOut:
    return animal_to_out(ctx[1])


@router.post("/{animal_id}/enrol", response_model=EnrolResult)
async def enrol(
    animal_id: str,
    files: list[UploadFile] = File(...),
    ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("animals", write=True, member_only=True)),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> EnrolResult:
    """Enrol nose photos for an animal. Each photo passes the quality gate,
    then becomes a stored fingerprint vector. Low-quality shots are rejected
    and reported so the family is asked for a retake."""
    animal = db.get(Animal, ctx[1].id)  # re-load in this request's session

    settings = get_settings()
    embedder = get_embedder()
    # Only touch disk when configured to (off in production — the FS is ephemeral).
    media_dir: Path | None = None
    if settings.store_images:
        media_dir = settings.media_path / "noseprints" / animal_id
        media_dir.mkdir(parents=True, exist_ok=True)

    accepted = 0
    rejected = []
    for upload in files:
        data = await upload.read()
        quality = assess_quality(data)
        if not quality.ok:
            rejected.append(quality)
            continue
        image_path: str | None = None
        if media_dir is not None:
            fname = f"{uuid.uuid4().hex}.jpg"
            (media_dir / fname).write_bytes(data)
            image_path = str(Path("noseprints") / animal_id / fname)
        print_row = NosePrint(
            animal_id=animal_id,
            image_path=image_path,
            quality_score=quality.sharpness,
            embedder=embedder.name,
        )
        print_row.embedding = embedder.embed(data)  # fingerprint vector -> always stored in DB
        db.add(print_row)
        accepted += 1

    audit(db, "animal.enrol", principal=principal, resource_type="animal", resource_id=animal_id,
          household_id=animal.household_id, accepted=accepted, rejected=len(rejected))
    db.commit()
    db.refresh(animal)
    return EnrolResult(animal=animal_to_out(animal), accepted_shots=accepted, rejected=rejected)
