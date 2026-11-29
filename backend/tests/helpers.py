"""Test helpers: synthetic, clearly-not-real "nose" images.

Per-animal low-frequency structure + fine grain, so the quality gate passes, shots
of one synthetic animal embed close together and different ones apart. These test
the *pipeline* only; they say nothing about accuracy on real animals.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image


def make_nose(seed: int, jitter: int = 0) -> bytes:
    rng = np.random.default_rng(seed)
    low = rng.random((20, 20)).astype(np.float32)
    structure = np.asarray(
        Image.fromarray((low * 255).astype("uint8")).resize((256, 256), Image.BICUBIC), dtype=np.float32
    ) * 0.7
    fine = rng.random((256, 256)).astype(np.float32) * 70.0
    arr = structure + fine
    if jitter:
        jr = np.random.default_rng(seed * 1000 + jitter)
        arr = arr + jr.normal(0, 5, arr.shape)
        arr = np.roll(arr, jitter % 3 - 1, axis=0)
    buf = io.BytesIO()
    Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).convert("RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def flat_image() -> bytes:
    """A featureless grey photo: must fail the quality gate."""
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), (120, 120, 120)).save(buf, format="JPEG")
    return buf.getvalue()


def shots(seed: int, n: int = 5) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (f"s{i}.jpg", make_nose(seed, i + 1), "image/jpeg")) for i in range(n)]


def seed_household_with_animals(client, animals: dict[str, int] | None = None) -> dict:
    """Create one household with enrolled animals plus an event; returns ids."""
    animals = animals or {"Radha": 7, "Shyama": 23}
    hh = client.post("/households", json={"name": "Test Ghar", "village": "Testpur"}).json()
    ids: dict[str, str] = {}
    for name, seed in animals.items():
        a = client.post("/animals", json={"household_id": hh["id"], "name": name, "species": "cattle"}).json()
        ids[name] = a["id"]
        res = client.post(f"/animals/{a['id']}/enrol", files=shots(seed)).json()
        assert res["accepted_shots"] == 5, res
    first = next(iter(ids.values()))
    client.post("/events", json={"animal_id": first, "type": "illness", "note_text": "test"})
    return {"household": hh, "animals": ids}
