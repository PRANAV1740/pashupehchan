"""Identity core (ported from scripts/smoke_test.py): synthetic animals are
re-identified within the household and the quality gate rejects a flat photo.
Synthetic images test the pipeline, not real-animal accuracy."""
from __future__ import annotations

from app.db import SessionLocal
from app.identity.embedder import get_embedder
from app.identity.matcher import identify
from app.identity.quality import assess_quality
from app.models import Animal, Household, NosePrint
from helpers import flat_image, make_nose

SEEDS = {"Gauri": 11, "Kali": 29, "Lali": 47}


def test_within_household_identification_and_quality_gate():
    embedder = get_embedder()
    db = SessionLocal()
    try:
        hh = Household(name="Smoke Household", village="Testpur")
        db.add(hh)
        db.commit()
        for name, seed in SEEDS.items():
            a = Animal(household_id=hh.id, name=name, species="cattle")
            db.add(a)
            db.commit()
            for shot in range(5):
                data = make_nose(seed, jitter=shot + 1)
                q = assess_quality(data)
                assert q.ok, (name, q)
                p = NosePrint(animal_id=a.id, embedder=embedder.name, quality_score=q.sharpness)
                p.embedding = embedder.embed(data)
                db.add(p)
            db.commit()

        for name, seed in SEEDS.items():
            probe = make_nose(seed, jitter=99)
            res = identify(db, hh.id, embedder.embed(probe), embedder.name, assess_quality(probe))
            assert res.best is not None and res.best.name == name, res
    finally:
        db.close()

    assert assess_quality(flat_image()).ok is False
