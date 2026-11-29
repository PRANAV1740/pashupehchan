from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..audit import audit
from ..auth.access import HouseholdAccess, Principal, accessible_households
from ..auth.deps import current_principal, household_access
from ..db import get_db
from ..models import Animal, Household, HouseholdMember, Organisation
from ..schemas import AnimalOut, HouseholdAccessOut, HouseholdCreate, HouseholdOut

router = APIRouter(prefix="/households", tags=["households"])


def animal_to_out(a: Animal) -> AnimalOut:
    return AnimalOut(
        id=a.id,
        household_id=a.household_id,
        name=a.name,
        species=a.species,
        approx_age_months=a.approx_age_months,
        ear_tag_number=a.ear_tag_number,
        created_at=a.created_at,
        noseprint_count=len(a.noseprints),
    )


def access_to_out(db: Session, acc: HouseholdAccess) -> HouseholdAccessOut:
    org_name = None
    if acc.org_id:
        org = db.get(Organisation, acc.org_id)
        org_name = org.name if org else None
    base = HouseholdOut.model_validate(acc.household).model_dump()
    return HouseholdAccessOut(
        **base,
        access_via=acc.via,
        role=acc.role,
        org_id=acc.org_id,
        org_name=org_name,
        scopes=sorted(acc.scopes),
        write_scopes=sorted(acc.write_scopes),
    )


@router.post("", response_model=HouseholdOut, status_code=201)
def create_household(
    body: HouseholdCreate,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> Household:
    """Create another household owned by the signed-in user."""
    hh = Household(name=body.name, village=body.village, is_demo=principal.is_demo)
    db.add(hh)
    db.flush()
    db.add(HouseholdMember(household_id=hh.id, user_id=principal.user.id, role="owner"))
    audit(db, "household.create", principal=principal, resource_type="household", resource_id=hh.id, household_id=hh.id)
    db.commit()
    return hh


@router.get("", response_model=list[HouseholdAccessOut])
def list_households(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> list[HouseholdAccessOut]:
    """Only the households this user may open (never a global list)."""
    return [access_to_out(db, a) for a in accessible_households(db, principal)]


@router.get("/{household_id}", response_model=HouseholdAccessOut)
def get_household(
    acc: HouseholdAccess = Depends(household_access("animals")),
    db: Session = Depends(get_db),
) -> HouseholdAccessOut:
    return access_to_out(db, acc)


@router.get("/{household_id}/animals", response_model=list[AnimalOut])
def list_animals(
    acc: HouseholdAccess = Depends(household_access("animals")),
    db: Session = Depends(get_db),
) -> list[AnimalOut]:
    animals = db.query(Animal).filter(Animal.household_id == acc.household.id).order_by(Animal.created_at).all()
    return [animal_to_out(a) for a in animals]
