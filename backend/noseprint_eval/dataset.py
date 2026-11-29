"""Manifest loading and animal-level splitting."""
from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

REQUIRED = ["image_path", "research_animal_id", "species", "session", "device", "lighting", "angle"]


@dataclass(frozen=True)
class Record:
    image_path: Path
    animal: str          # research id — NOT a household/public identifier
    species: str
    session: str
    device: str
    lighting: str
    angle: str
    synthetic: bool


def load_manifest(path: str | Path) -> list[Record]:
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"manifest is missing columns: {missing}")
        rows = list(reader)
    out = []
    for r in rows:
        img = Path(r["image_path"])
        if not img.is_absolute():
            img = path.parent / img
        out.append(
            Record(
                image_path=img,
                animal=r["research_animal_id"].strip(),
                species=r["species"].strip(),
                session=r["session"].strip(),
                device=r["device"].strip(),
                lighting=r["lighting"].strip(),
                angle=r["angle"].strip(),
                synthetic=str(r.get("synthetic", "")).strip() in ("1", "true", "yes"),
            )
        )
    return out


def _unit(seed: str, animal: str) -> float:
    h = hashlib.sha256(f"{seed}:{animal}".encode()).hexdigest()
    return int(h[:12], 16) / float(16**12)


def split_animals(
    records: list[Record], *, seed: str = "pashu-eval-v1", val: float = 0.3, test: float = 0.4, unknown: float = 0.2
) -> dict[str, str]:
    """Deterministic ANIMAL-level split: research id -> train | val | test | unknown.

    The remainder (1 - val - test - unknown) is 'train' (reserved for future
    fine-tuning; unused by the current, untrained embedders)."""
    animals = sorted({r.animal for r in records})
    out = {}
    for a in animals:
        u = _unit(seed, a)
        if u < unknown:
            out[a] = "unknown"
        elif u < unknown + val:
            out[a] = "val"
        elif u < unknown + val + test:
            out[a] = "test"
        else:
            out[a] = "train"
    return out


def by_animal_session(records: list[Record]) -> dict[str, dict[str, list[Record]]]:
    d: dict[str, dict[str, list[Record]]] = defaultdict(lambda: defaultdict(list))
    for r in records:
        d[r.animal][r.session].append(r)
    return d
