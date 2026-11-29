"""Generate a clearly-labelled SYNTHETIC dataset to exercise the evaluation pipeline.

Each synthetic "animal" is a random texture; each session adds its own lighting
shift and jitter, and a few shots are deliberately blurred or dark so the capture
failure rate is exercised. These images look nothing like real noses; results on
them say nothing about real-animal accuracy.

    python -m noseprint_eval.synthetic --out data/synth --animals 30
"""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def _image(animal_seed: int, session: int, shot: int, *, bad: str | None = None) -> bytes:
    rng = np.random.default_rng(animal_seed)
    low = rng.random((20, 20)).astype(np.float32)
    structure = np.asarray(Image.fromarray((low * 255).astype("uint8")).resize((256, 256), Image.BICUBIC), dtype=np.float32) * 0.7
    arr = structure + rng.random((256, 256)).astype(np.float32) * 70.0
    srng = np.random.default_rng(animal_seed * 7919 + session * 104729 + shot)
    arr = arr * srng.uniform(0.85, 1.15) + srng.uniform(-12, 12)          # session lighting
    arr = arr + srng.normal(0, 6, arr.shape)                                # sensor noise
    arr = np.roll(arr, int(srng.integers(-3, 4)), axis=int(srng.integers(0, 2)))  # framing
    img = Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).convert("RGB")
    if bad == "blur":
        img = img.filter(ImageFilter.GaussianBlur(6))
    elif bad == "dark":
        img = Image.fromarray((np.asarray(img, dtype=np.float32) * 0.12).astype("uint8"))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def generate(out: Path, animals: int = 30, sessions: int = 3, shots: int = 3, seed: int = 1) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for a in range(animals):
        rid = f"SYN-{a:04d}"
        species = "cattle" if a % 3 else "buffalo"
        for s in range(sessions):
            for k in range(shots):
                bad = "blur" if (a + s + k) % 17 == 0 else "dark" if (a + s + k) % 23 == 0 else None
                name = f"{rid}_s{s}_{k}.jpg"
                (out / name).write_bytes(_image(seed * 1000 + a, s, k, bad=bad))
                rows.append({
                    "image_path": name, "research_animal_id": rid, "species": species, "session": f"s{s}",
                    "device": "synthetic", "lighting": "varied", "angle": "front", "synthetic": "1",
                })
    manifest = out / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return manifest


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--animals", type=int, default=30)
    p.add_argument("--sessions", type=int, default=3)
    p.add_argument("--shots", type=int, default=3)
    a = p.parse_args()
    print(generate(Path(a.out), a.animals, a.sessions, a.shots))


if __name__ == "__main__":
    main()
