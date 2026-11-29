"""Test helpers: users/sessions, and synthetic, clearly-not-real "nose" images.

Synthetic images (per-animal low-frequency structure + fine grain) let the quality
gate pass and make shots of one synthetic animal embed close together. They test
the *pipeline* only and say nothing about accuracy on real animals.
"""
from __future__ import annotations

import io
import itertools
from dataclasses import dataclass, field

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

_phone_counter = itertools.count(1)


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


def new_phone() -> str:
    return f"98{next(_phone_counter):08d}"


@dataclass
class Actor:
    """A signed-in user with their own HTTP client."""

    client: TestClient
    user: dict
    token: str
    household_id: str | None = None
    extra: dict = field(default_factory=dict)

    def get(self, *a, **k):
        return self.client.get(*a, **k)

    def post(self, *a, **k):
        return self.client.post(*a, **k)


def authed(app, token: str) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


def register(app, anon: TestClient, name: str = "Ramesh", pin: str = "4826", village: str | None = "Testpur") -> Actor:
    phone = new_phone()
    r = anon.post("/auth/register", json={"name": name, "phone": phone, "pin": pin, "village": village})
    assert r.status_code == 201, r.text
    body = r.json()
    actor = Actor(client=authed(app, body["token"]), user=body["user"], token=body["token"])
    me = actor.get("/me").json()
    actor.household_id = next(h["id"] for h in me["households"] if h["role"] == "owner")
    actor.extra["phone"] = phone
    actor.extra["pin"] = pin
    return actor


def seed_household_with_animals(actor: Actor, animals: dict[str, int] | None = None) -> dict[str, str]:
    """Enrol synthetic animals into the actor's household plus one event; returns name -> id."""
    animals = animals or {"Radha": 7, "Shyama": 23}
    ids: dict[str, str] = {}
    for name, seed in animals.items():
        r = actor.post("/animals", json={"household_id": actor.household_id, "name": name, "species": "cattle"})
        assert r.status_code == 200, r.text
        ids[name] = r.json()["id"]
        res = actor.post(f"/animals/{ids[name]}/enrol", files=shots(seed)).json()
        assert res["accepted_shots"] == 5, res
    first = next(iter(ids.values()))
    actor.post("/events", json={"animal_id": first, "type": "illness", "note_text": "test"})
    return ids


def make_demo_user(db, name: str, phone: str):
    """Create a demo (judge) account directly; demo accounts have no PIN."""
    from app.models import User

    u = User(phone=phone, name=name, pin_hash=None, is_demo=True)
    db.add(u)
    db.commit()
    return u
