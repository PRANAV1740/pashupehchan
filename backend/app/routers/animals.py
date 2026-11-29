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
from ..identity.images import read_upload
from ..identity.matcher import score_household
from ..identity.quality import assess_quality
from ..models import Animal, Household, NosePrint
from ..reminders.engine import seed_reminders
from ..schemas import AnimalCreate, AnimalOut, EnrolResult, MatchCandidate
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


def _check_file_count(files: list[UploadFile]) -> None:
    if not files:
        raise HTTPException(422, "no_files")
    if len(files) > get_settings().max_enrol_files:
        raise HTTPException(422, "too_many_files")


def duplicate_candidates(db: Session, household_id: str, vectors: list[list[float]], embedder_name: str,
                         exclude_animal_id: str | None = None) -> list[MatchCandidate]:
    """Other animals in the household these new photos look very like (>= duplicate_threshold)."""
    threshold = get_settings().duplicate_threshold
    best: dict[str, MatchCandidate] = {}
    for v in vectors:
        ranked, _ok, _bad = score_household(db, household_id, v, embedder_name, exclude_animal_id=exclude_animal_id)
        for c in ranked:
            if c.similarity >= threshold and (c.animal_id not in best or c.similarity > best[c.animal_id].similarity):
                best[c.animal_id] = c
    return sorted(best.values(), key=lambda c: c.similarity, reverse=True)


@router.post("/{animal_id}/enrol", response_model=EnrolResult)
async def enrol(
    animal_id: str,
    files: list[UploadFile] = File(...),
    confirm_new: bool = Form(False),
    ctx: tuple[HouseholdAccess, Animal] = Depends(animal_access("animals", write=True, member_only=True)),
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> EnrolResult:
    """Enrol nose photos for an animal. Each photo is validated (type, size,
    decodes), passes the quality gate, then becomes a stored fingerprint vector.
    Low-quality shots are rejected and reported so the family is asked for a retake.

    On an animal's FIRST enrolment, if the photos look like another animal already
    in the household, the request is refused (409 possible_duplicate) unless the
    family confirms it really is a different animal (``confirm_new=true``)."""
    _check_file_count(files)
    animal = ctx[1]
    settings = get_settings()
    embedder = get_embedder()

    payloads = [await read_upload(u) for u in files]  # 422 on any unsafe/invalid file
    good: list[tuple[bytes, float, list[float]]] = []
    rejected = []
    for data in payloads:
        quality = assess_quality(data)
        if not quality.ok:
            rejected.append(quality)
            continue
        good.append((data, quality.sharpness, embedder.embed(data)))

    first_enrolment = len(animal.noseprints) == 0
    if good and first_enrolment and not confirm_new:
        dupes = duplicate_candidates(db, animal.household_id, [v for _, _, v in good], embedder.name, exclude_animal_id=animal.id)
        if dupes:
            raise HTTPException(409, {"code": "possible_duplicate", "candidates": [d.model_dump() for d in dupes[:3]]})

    # Only touch disk when configured to (off in production and on serverless hosts —
    # the filesystem is ephemeral or read-only).
    media_dir: Path | None = None
    if settings.images_on_disk and good:
        media_dir = settings.media_path / "noseprints" / animal_id
        media_dir.mkdir(parents=True, exist_ok=True)
    for data, sharpness, vector in good:
        image_path: str | None = None
        if media_dir is not None:
            fname = f"{uuid.uuid4().hex}.jpg"
            (media_dir / fname).write_bytes(data)
            image_path = str(Path("noseprints") / animal_id / fname)
        print_row = NosePrint(animal_id=animal_id, image_path=image_path, quality_score=sharpness, embedder=embedder.name)
        print_row.embedding = vector  # fingerprint vector -> always stored in DB (sets embedding_dim)
        db.add(print_row)

    audit(db, "animal.enrol", principal=principal, resource_type="animal", resource_id=animal_id,
          household_id=animal.household_id, accepted=len(good), rejected=len(rejected), confirm_new=confirm_new)
    db.commit()
    db.refresh(animal)
    return EnrolResult(animal=animal_to_out(animal), accepted_shots=len(good), rejected=rejected)
