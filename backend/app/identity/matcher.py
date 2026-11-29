"""Within-household matcher.

Compares a query embedding against the enrolled nose-prints of one household's
animals (3-10, not thousands) and returns a ranked, confidence-scored result.
Each animal's score is the mean of its top-2 print similarities, which is more
stable than a single best match.

Safety rules:
* only prints from the SAME embedder name/version and dimension are compared;
  incompatible prints are counted and reported (they need re-enrolment);
* decisions are ``match`` / ``review`` / ``no_match`` / ``low_quality``; the app
  asks a person to confirm anything that is not a confident ``match`` and never
  creates an animal on its own.

The thresholds are defaults, NOT calibrated on real animals yet (see
backend/eval and docs/noseprint-data-protocol.md).
"""
from __future__ import annotations

import numpy as np
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Animal, NosePrint
from ..schemas import IdentifyResult, MatchCandidate, QualityReport


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    # Vectors are stored L2-normalized, so a dot product is the cosine similarity.
    return float(np.dot(a, b))


def _score_animal(query: np.ndarray, prints: list[NosePrint]) -> float:
    sims = sorted((_cosine(query, np.asarray(p.embedding, dtype=np.float32)) for p in prints), reverse=True)
    top = sims[:2] if len(sims) >= 2 else sims
    return float(np.mean(top)) if top else -1.0


def _compatible(p: NosePrint, embedder_name: str, dim: int) -> bool:
    if p.embedder != embedder_name:
        return False
    return (p.embedding_dim or len(p.embedding)) == dim


def score_household(
    db: Session,
    household_id: str,
    query_embedding: list[float],
    embedder_name: str,
    exclude_animal_id: str | None = None,
) -> tuple[list[MatchCandidate], int, int]:
    """Rank the household's animals. Returns (candidates, compatible_prints, incompatible_prints)."""
    q = np.asarray(query_embedding, dtype=np.float32)
    dim = int(q.shape[0])
    animals = db.query(Animal).filter(Animal.household_id == household_id).all()
    scored: list[MatchCandidate] = []
    ok = bad = 0
    for animal in animals:
        if animal.id == exclude_animal_id:
            continue
        prints = [p for p in animal.noseprints if _compatible(p, embedder_name, dim)]
        bad += len(animal.noseprints) - len(prints)
        ok += len(prints)
        if not prints:
            continue
        sim = _score_animal(q, prints)
        scored.append(MatchCandidate(animal_id=animal.id, name=animal.name, species=animal.species, similarity=round(sim, 4)))
    scored.sort(key=lambda c: c.similarity, reverse=True)
    return scored, ok, bad


def decide(best: float, second: float | None, accept: float, review: float, margin: float) -> str:
    """match only if confident AND clearly ahead of the runner-up; else review / no_match.
    Shared with the evaluation harness so both apply exactly the same rule."""
    if best >= accept and (second is None or best - second >= margin):
        return "match"
    return "review" if best >= review else "no_match"


def identify(
    db: Session,
    household_id: str,
    query_embedding: list[float],
    embedder_name: str,
    quality: QualityReport,
) -> IdentifyResult:
    s = get_settings()
    scored, ok, bad = score_household(db, household_id, query_embedding, embedder_name)
    best = scored[0] if scored else None
    common = {"quality": quality, "candidates": scored[:5], "embedder": embedder_name,
              "gallery_prints": ok, "incompatible_prints": bad, "thresholds": s.thresholds_source}

    if best is None:
        return IdentifyResult(decision="no_match", message="Koi enrolled jaanwar nahi mila. Pehle enrol karein.", **common)

    decision = decide(best.similarity, scored[1].similarity if len(scored) > 1 else None,
                      s.match_accept_threshold, s.match_review_threshold, s.match_min_margin)
    if decision == "match":
        message = f"{best.name} pehchani gayi."
    elif decision == "review":
        message = "Pakka nahi. Dobara photo lein ya kisi insaan se jaanch karayein."
    else:
        message = "Yeh jaanwar enrolled nahi lagti. Nayi enrol karein?"

    return IdentifyResult(decision=decision, best=best, message=message, **common)
