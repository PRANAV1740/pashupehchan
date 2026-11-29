"""WS3: safe image intake, duplicate-enrolment guard, embedder-version isolation,
the shared match/review/no_match rule, and the reproducible evaluation harness."""
from __future__ import annotations

import io
import json

import pytest
from PIL import Image

from app.config import get_settings
from app.db import SessionLocal
from app.identity.matcher import decide
from app.models import NosePrint
from helpers import make_nose, seed_household_with_animals, shots


def _png(size: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (size, size), (90, 60, 30)).save(buf, format="PNG")
    return buf.getvalue()


def _identify(actor, data, ctype="image/jpeg"):
    return actor.post(f"/households/{actor.household_id}/identify", files={"file": ("p.jpg", data, ctype)})


# ------------------------------------------------------------- upload safety


def test_invalid_uploads_are_422_not_500(farmer, monkeypatch):
    assert _identify(farmer, b"definitely not an image").json()["detail"] == "invalid_image:not_an_image"
    assert _identify(farmer, make_nose(1), ctype="application/pdf").json()["detail"] == "invalid_image:unsupported_type"
    assert _identify(farmer, _png(32), ctype="image/png").json()["detail"] == "invalid_image:too_small"
    assert _identify(farmer, b"", ctype="image/jpeg").json()["detail"] == "invalid_image:empty"
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 1000)
    assert _identify(farmer, make_nose(1)).json()["detail"] == "invalid_image:too_large"
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 8 * 1024 * 1024)
    monkeypatch.setattr(get_settings(), "max_image_pixels", 1000)  # 256x256 now counts as a "bomb"
    assert _identify(farmer, make_nose(1)).json()["detail"] == "invalid_image:too_many_pixels"


def test_enrol_file_count_limit(farmer, monkeypatch):
    a = farmer.post("/animals", json={"household_id": farmer.household_id, "name": "X"}).json()
    monkeypatch.setattr(get_settings(), "max_enrol_files", 3)
    r = farmer.post(f"/animals/{a['id']}/enrol", files=shots(4, n=4))
    assert r.status_code == 422 and r.json()["detail"] == "too_many_files"


# ------------------------------------------------------- duplicate enrolment


def test_possible_duplicate_requires_explicit_confirmation(farmer):
    ids = seed_household_with_animals(farmer, {"Radha": 7})
    again = farmer.post("/animals", json={"household_id": farmer.household_id, "name": "Radha again"}).json()

    check = farmer.post(f"/households/{farmer.household_id}/duplicate-check", files=shots(7, n=2)).json()
    assert check["candidates"][0]["animal_id"] == ids["Radha"]

    r = farmer.post(f"/animals/{again['id']}/enrol", files=shots(7))
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["code"] == "possible_duplicate" and detail["candidates"][0]["animal_id"] == ids["Radha"]
    db = SessionLocal()
    try:
        assert db.query(NosePrint).filter(NosePrint.animal_id == again["id"]).count() == 0  # nothing stored
    finally:
        db.close()

    ok = farmer.post(f"/animals/{again['id']}/enrol", files=shots(7), data={"confirm_new": "true"})
    assert ok.status_code == 200 and ok.json()["accepted_shots"] == 5


def test_adding_photos_to_an_existing_animal_is_not_a_duplicate(farmer):
    ids = seed_household_with_animals(farmer, {"Radha": 7})
    r = farmer.post(f"/animals/{ids['Radha']}/enrol", files=shots(7, n=2))
    assert r.status_code == 200 and r.json()["animal"]["noseprint_count"] == 7


def test_distinct_animal_enrols_without_warning(farmer):
    seed_household_with_animals(farmer, {"Radha": 7})
    other = farmer.post("/animals", json={"household_id": farmer.household_id, "name": "Kali"}).json()
    r = farmer.post(f"/animals/{other['id']}/enrol", files=shots(29))
    assert r.status_code == 200, r.text


# ------------------------------------------------- embedder/version isolation


def test_prints_from_another_embedder_or_dimension_are_never_compared(farmer):
    ids = seed_household_with_animals(farmer, {"Radha": 7})
    db = SessionLocal()
    try:
        foreign = NosePrint(animal_id=ids["Radha"], embedder="mobilenetv3-large-in1k", quality_score=100)
        foreign.embedding = [0.1] * 960
        wrong_dim = NosePrint(animal_id=ids["Radha"], embedder="classical-grad-v1", quality_score=100)
        wrong_dim.embedding = [0.2] * 128
        db.add_all([foreign, wrong_dim])
        db.commit()
        assert foreign.embedding_dim == 960
    finally:
        db.close()
    r = _identify(farmer, make_nose(7, 99)).json()
    assert r["best"]["name"] == "Radha"
    assert r["incompatible_prints"] == 2 and r["gallery_prints"] == 5
    assert r["thresholds"] == "default-uncalibrated"


# -------------------------------------------------------------- decision rule


def test_decision_rule_requires_margin_over_runner_up():
    assert decide(0.95, 0.80, accept=0.72, review=0.55, margin=0.03) == "match"
    assert decide(0.95, 0.94, accept=0.72, review=0.55, margin=0.03) == "review"  # too close to call
    assert decide(0.95, None, accept=0.72, review=0.55, margin=0.03) == "match"
    assert decide(0.60, 0.20, accept=0.72, review=0.55, margin=0.03) == "review"
    assert decide(0.40, 0.20, accept=0.72, review=0.55, margin=0.03) == "no_match"


# ---------------------------------------------------------- evaluation harness


@pytest.fixture(scope="module")
def synth_report(tmp_path_factory):
    from noseprint_eval.run import evaluate, to_markdown
    from noseprint_eval.synthetic import generate

    root = tmp_path_factory.mktemp("synth")
    manifest = generate(root / "data", animals=30, sessions=2, shots=2)
    report = evaluate(manifest)
    return report, to_markdown(report)


def test_eval_splits_by_animal_and_holds_out_unknowns(synth_report):
    report, _md = synth_report
    splits = report["_split_animals"]
    seen: set[str] = set()
    for name, animals in splits.items():
        assert not (seen & set(animals)), f"animal leaked into {name}"
        seen |= set(animals)
    assert splits["unknown"] and splits["test"] and splits["val"]
    assert report["test_with_calibrated_thresholds"]["unknown_probes"] > 0


def test_eval_calibrates_on_validation_only(synth_report):
    report, _md = synth_report
    assert report["calibration"]["split"] == "val"
    assert report["calibration"]["impostor_scores"] > 0


def test_eval_report_is_labelled_synthetic_and_complete(synth_report):
    report, md = synth_report
    assert report["synthetic_data"] is True
    assert "NOT an accuracy claim" in md and "synthetic textures" in md
    for key in ("rank1_accuracy", "false_rejection_rate", "false_acceptance_rate_known",
                "unknown_rejection_rate", "unknown_false_acceptance_rate"):
        assert key in report["test_with_calibrated_thresholds"]
    for key in ("capture_failure_rate", "embed_latency_ms_mean", "python_peak_memory_mb"):
        assert key in report["capture"]
    json.dumps(report)  # serialisable
