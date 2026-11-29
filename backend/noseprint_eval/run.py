"""Run the nose-print identification evaluation and write JSON + Markdown reports.

    python -m noseprint_eval.run --manifest data/real/manifest.csv --out reports/eval

Uses the app's own quality gate and embedder (``get_embedder()``), so the numbers
describe exactly what the app would do on these images.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import time
import tracemalloc
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.identity.embedder import get_embedder
from app.identity.matcher import decide
from app.identity.quality import assess_quality

from .dataset import Record, by_animal_session, load_manifest, split_animals

MIN_SAMPLES_FOR_BREAKDOWN = 30


@dataclass
class Probe:
    kind: str           # known | unknown
    truth: str | None   # research id (None for unknown)
    species: str
    best: str | None
    best_score: float
    correct_score: float | None
    best_wrong_score: float
    second_score: float | None


def _embed_all(records: list[Record], embedder) -> tuple[dict[Path, np.ndarray], dict]:
    vectors: dict[Path, np.ndarray] = {}
    fails: Counter = Counter()
    times: list[float] = []
    tracemalloc.start()
    for r in records:
        data = r.image_path.read_bytes()
        q = assess_quality(data)
        if not q.ok:
            fails[q.reason or "unknown"] += 1
            continue
        t0 = time.perf_counter()
        vectors[r.image_path] = np.asarray(embedder.embed(data), dtype=np.float32)
        times.append((time.perf_counter() - t0) * 1000)
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    stats = {
        "images": len(records),
        "capture_failures": sum(fails.values()),
        "capture_failure_rate": round(sum(fails.values()) / len(records), 4) if records else None,
        "capture_failure_reasons": dict(fails),
        "embed_latency_ms_mean": round(statistics.mean(times), 2) if times else None,
        "embed_latency_ms_p95": round(float(np.percentile(times, 95)), 2) if times else None,
        "python_peak_memory_mb": round(peak / 1e6, 2),
    }
    return vectors, stats


def _score(q: np.ndarray, gallery: list[np.ndarray]) -> float:
    sims = sorted((float(np.dot(q, g)) for g in gallery), reverse=True)[:2]
    return float(np.mean(sims)) if sims else -1.0


def _households(animals: list[str], size: int, seed: str) -> list[list[str]]:
    order = sorted(animals, key=lambda a: hashlib.sha256(f"{seed}:hh:{a}".encode()).hexdigest())
    return [order[i:i + size] for i in range(0, len(order), size) if len(order[i:i + size]) >= 2]


def _galleries_and_probes(animals, grouped, vectors):
    """Gallery = first session's good vectors; probes = good vectors from OTHER sessions."""
    gallery, probes = {}, {}
    for a in animals:
        sessions = sorted(grouped[a])
        g = [vectors[r.image_path] for r in grouped[a][sessions[0]] if r.image_path in vectors]
        if not g:
            continue
        gallery[a] = g
        probes[a] = [
            (vectors[r.image_path], r.species)
            for s in sessions[1:]
            for r in grouped[a][s]
            if r.image_path in vectors
        ]
    return gallery, probes


def _run_split(animals, grouped, vectors, size, seed, unknown_animals=()) -> tuple[list[Probe], int]:
    gallery, probes = _galleries_and_probes(animals, grouped, vectors)
    hhs = _households(sorted(gallery), size, seed)
    out: list[Probe] = []
    for hh in hhs:
        for a in hh:
            for vec, species in probes.get(a, []):
                scores = {b: _score(vec, gallery[b]) for b in hh}
                ranked = sorted(scores.values(), reverse=True)
                best = max(scores, key=scores.get)
                wrong = max(v for b, v in scores.items() if b != a)
                out.append(Probe("known", a, species, best, scores[best], scores[a], wrong, ranked[1] if len(ranked) > 1 else None))
    # Unknown animals: every good image is a probe against one household they are NOT in.
    for i, u in enumerate(sorted(unknown_animals)):
        if not hhs:
            break
        hh = hhs[i % len(hhs)]
        for s in sorted(grouped[u]):
            for r in grouped[u][s]:
                if r.image_path not in vectors:
                    continue
                scores = {b: _score(vectors[r.image_path], gallery[b]) for b in hh}
                ranked = sorted(scores.values(), reverse=True)
                best = max(scores, key=scores.get)
                out.append(Probe("unknown", None, r.species, best, scores[best], None, scores[best], ranked[1] if len(ranked) > 1 else None))
    return out, len(hhs)


def calibrate(val: list[Probe], far_accept: float, far_review: float) -> dict:
    """Thresholds from VALIDATION impostor scores only (best wrong-animal score per probe)."""
    impostor = [p.best_wrong_score for p in val if p.kind == "known"]
    if len(impostor) < 5:
        raise ValueError("too few validation probes to calibrate (need >= 5)")
    accept = float(np.quantile(impostor, 1 - far_accept))
    review = float(min(np.quantile(impostor, 1 - far_review), accept))
    return {"accept": round(accept, 4), "review": round(review, 4), "target_far_accept": far_accept,
            "target_far_review": far_review, "impostor_scores": len(impostor), "split": "val"}


def metrics(probes: list[Probe], accept: float, review: float, margin: float) -> dict:
    def _decide(p: Probe, a: float, r: float) -> str:
        return decide(p.best_score, p.second_score, a, r, margin)

    known = [p for p in probes if p.kind == "known"]
    unknown = [p for p in probes if p.kind == "unknown"]
    kd = [(p, _decide(p, accept, review)) for p in known]
    ud = [_decide(p, accept, review) for p in unknown]

    def rate(n, d):
        return round(n / d, 4) if d else None

    m = {
        "known_probes": len(known),
        "unknown_probes": len(unknown),
        "rank1_accuracy": rate(sum(p.best == p.truth for p in known), len(known)),
        "correct_match_rate": rate(sum(d == "match" and p.best == p.truth for p, d in kd), len(known)),
        "false_rejection_rate": rate(sum(not (d == "match" and p.best == p.truth) for p, d in kd), len(known)),
        "false_acceptance_rate_known": rate(sum(d == "match" and p.best != p.truth for p, d in kd), len(known)),
        "review_rate_known": rate(sum(d == "review" for _p, d in kd), len(known)),
        "unknown_false_acceptance_rate": rate(sum(d == "match" for d in ud), len(unknown)),
        "unknown_rejection_rate": rate(sum(d == "no_match" for d in ud), len(unknown)),
        "unknown_review_rate": rate(sum(d == "review" for d in ud), len(unknown)),
    }
    by_species: dict[str, list] = defaultdict(list)
    for p, d in kd:
        by_species[p.species].append((p, d))
    m["by_species"] = {
        sp: (
            {"probes": len(rows), "rank1_accuracy": rate(sum(p.best == p.truth for p, _ in rows), len(rows)),
             "false_rejection_rate": rate(sum(not (d == "match" and p.best == p.truth) for p, d in rows), len(rows))}
            if len(rows) >= MIN_SAMPLES_FOR_BREAKDOWN
            else {"probes": len(rows), "note": f"fewer than {MIN_SAMPLES_FOR_BREAKDOWN} probes: not reported"}
        )
        for sp, rows in sorted(by_species.items())
    }
    return m


def evaluate(manifest: str | Path, *, household_size: int = 5, seed: str = "pashu-eval-v1",
             far_accept: float = 0.01, far_review: float = 0.10) -> dict:
    records = load_manifest(manifest)
    embedder = get_embedder()
    splits = split_animals(records, seed=seed)
    grouped = by_animal_session(records)
    vectors, capture = _embed_all(records, embedder)
    single_session = sorted(a for a, s in grouped.items() if len(s) < 2)

    animals_in = {k: sorted(a for a, s in splits.items() if s == k) for k in ("train", "val", "test", "unknown")}
    val_probes, val_hh = _run_split(animals_in["val"], grouped, vectors, household_size, seed)
    test_probes, test_hh = _run_split(animals_in["test"], grouped, vectors, household_size, seed, animals_in["unknown"])

    cal = calibrate(val_probes, far_accept, far_review)
    s = get_settings()
    species_counts = Counter(r.species for r in records)
    animals_by_species = Counter({sp: len({r.animal for r in records if r.species == sp}) for sp in species_counts})
    synthetic = any(r.synthetic for r in records)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "synthetic_data": synthetic,
        "claim_status": "SYNTHETIC DATA — pipeline check only, NOT an accuracy claim" if synthetic
        else "Real images — results valid only for this dataset and capture protocol",
        "embedder": {"name": embedder.name, "dim": embedder.dim,
                     "model_params": _param_count(embedder), "runtime": platform.platform()},
        "dataset": {
            "images": len(records),
            "animals": len(grouped),
            "images_by_species": dict(species_counts),
            "animals_by_species": dict(animals_by_species),
            "sessions_per_animal_mean": round(statistics.mean(len(v) for v in grouped.values()), 2),
            "animals_with_single_session_excluded_as_probes": single_session,
            "conditions": {
                "device": dict(Counter(r.device for r in records)),
                "lighting": dict(Counter(r.lighting for r in records)),
                "angle": dict(Counter(r.angle for r in records)),
            },
        },
        "protocol": {
            "split": "animal-level (sha256 of research id)", "seed": seed, "household_size": household_size,
            "animals_per_split": {k: len(v) for k, v in animals_in.items()},
            "households": {"val": val_hh, "test": test_hh},
            "gallery": "first session", "probes": "other sessions only",
        },
        "capture": capture,
        "calibration": cal,
        "margin": s.match_min_margin,
        "test_with_calibrated_thresholds": metrics(test_probes, cal["accept"], cal["review"], s.match_min_margin),
        "test_with_app_default_thresholds": {
            "accept": s.match_accept_threshold, "review": s.match_review_threshold,
            **metrics(test_probes, s.match_accept_threshold, s.match_review_threshold, s.match_min_margin),
        },
        "_split_animals": animals_in,  # kept for audit: proves no animal crosses splits
    }


def _param_count(embedder) -> int | None:
    model = getattr(embedder, "_model", None)
    if model is None:
        return 0  # classical embedder has no learned parameters
    try:
        return int(sum(p.numel() for p in model.parameters()))
    except Exception:  # noqa: BLE001
        return None


def to_markdown(r: dict) -> str:
    t, d = r["test_with_calibrated_thresholds"], r["test_with_app_default_thresholds"]

    def pct(x):
        return "—" if x is None else f"{x * 100:.1f}%"

    lines = [
        "# Nose-print identification evaluation",
        "",
        f"> **{r['claim_status']}**",
        "",
        f"- Generated: {r['generated_at']}",
        f"- Embedder: `{r['embedder']['name']}` (dim {r['embedder']['dim']}, params {r['embedder']['model_params']})",
        f"- Dataset: {r['dataset']['images']} images of {r['dataset']['animals']} animals "
        f"({r['dataset']['animals_by_species']}), {r['dataset']['sessions_per_animal_mean']} sessions/animal",
        f"- Protocol: {r['protocol']['split']}; households of {r['protocol']['household_size']}; "
        f"gallery = first session, probes = other sessions; animals per split {r['protocol']['animals_per_split']}",
        f"- Thresholds calibrated on **validation only**: accept ≥ {r['calibration']['accept']}, "
        f"review ≥ {r['calibration']['review']} (target FAR {r['calibration']['target_far_accept']:.0%} / "
        f"{r['calibration']['target_far_review']:.0%}); a match must also lead the runner-up by ≥ {r['margin']}",
        "",
        "| Metric (TEST split + unknown animals) | Calibrated | App defaults |",
        "| --- | --- | --- |",
        f"| Known probes / unknown probes | {t['known_probes']} / {t['unknown_probes']} | same |",
        f"| Rank-1 identification accuracy | {pct(t['rank1_accuracy'])} | {pct(d['rank1_accuracy'])} |",
        f"| Correct confident match | {pct(t['correct_match_rate'])} | {pct(d['correct_match_rate'])} |",
        f"| False rejection rate | {pct(t['false_rejection_rate'])} | {pct(d['false_rejection_rate'])} |",
        f"| False acceptance (wrong known animal) | {pct(t['false_acceptance_rate_known'])} | {pct(d['false_acceptance_rate_known'])} |",
        f"| Sent to human review (known) | {pct(t['review_rate_known'])} | {pct(d['review_rate_known'])} |",
        f"| Unknown animal accepted as a match | {pct(t['unknown_false_acceptance_rate'])} | {pct(d['unknown_false_acceptance_rate'])} |",
        f"| Unknown animal rejected | {pct(t['unknown_rejection_rate'])} | {pct(d['unknown_rejection_rate'])} |",
        "",
        f"- Capture failure rate (quality gate): {pct(r['capture']['capture_failure_rate'])} "
        f"{r['capture']['capture_failure_reasons']}",
        f"- Embedding latency: mean {r['capture']['embed_latency_ms_mean']} ms, p95 {r['capture']['embed_latency_ms_p95']} ms "
        f"on `{r['embedder']['runtime']}` (not the target phone)",
        f"- Peak Python memory during embedding: {r['capture']['python_peak_memory_mb']} MB",
        f"- Species breakdown (only with ≥ {MIN_SAMPLES_FOR_BREAKDOWN} probes): {t['by_species']}",
        "",
        "## Limitations",
        "",
        "- Latency and memory were measured on this machine, not on an entry-level Android phone.",
        "- Results describe only this dataset's animals, devices, lighting and angles.",
    ]
    if r["synthetic_data"]:
        lines.append("- **These are synthetic textures, not nose photos. Do not quote these numbers as accuracy.**")
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--household-size", type=int, default=5)
    p.add_argument("--seed", default="pashu-eval-v1")
    p.add_argument("--far-accept", type=float, default=0.01)
    p.add_argument("--far-review", type=float, default=0.10)
    a = p.parse_args()
    report = evaluate(a.manifest, household_size=a.household_size, seed=a.seed,
                      far_accept=a.far_accept, far_review=a.far_review)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (out / "report.md").write_text(to_markdown(report), encoding="utf-8")
    print(to_markdown(report))


if __name__ == "__main__":
    main()
