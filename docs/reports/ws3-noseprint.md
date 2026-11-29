# WS3: Noseprint identity evaluation and safer matching

| | |
| --- | --- |
| Branch | `ws3-noseprint` (stacked on `ws5-cases`) |
| Status | Code done and tested. **There are no real-animal results:** that needs consented field data, an external dependency |

## 3a: Evaluation harness (`backend/noseprint_eval/`)

- **Manifest and protocol** (`docs/noseprint-data-protocol.md`): research IDs only, capture
  metadata, multi-session capture, and consent and access rules.
- **Splits:**
  - animal-level train/val/test splits (from a hash of the research ID), plus a held-out
    **unknown-animal** set;
  - gallery = first session, probes = other sessions only, so burst shots are never
    treated as independent.
- **Calibration and scope:**
  - thresholds are calibrated on **validation only**, for a target FAR, then applied to
    the test animals and the unknown set;
  - households are simulated (5 animals), as in the app.
- **Metrics:**
  - rank-1 accuracy, FRR, FAR (wrong known animal), and how often an unknown animal is
    accepted or rejected;
  - review rate and capture-failure rate;
  - latency (mean and p95), parameter count and peak Python memory;
  - species breakdowns only when there are 30 or more probes.
  - The JSON and Markdown reports carry a claim-status banner.
- `noseprint_eval/synthetic.py` makes a labelled **synthetic** dataset to exercise the
  pipeline.

### Benchmark of the current embedder (`classical-grad-v1`) on SYNTHETIC data

> **Synthetic textures, not noses. This is a pipeline check, not an accuracy claim.**

The run used 40 synthetic animals, 360 images and 3 sessions each, in households of 5.

| | Before the margin rule (defaults) | After the margin rule (defaults) |
| --- | --- | --- |
| Rank-1 / correct confident match (known animals) | 100% / 100% | 100% / 100% |
| **Unknown animal accepted as a match** | **100%** | **0%** (sent to human review instead) |
| Capture failure (deliberately blurred shots) | 7.8% | 7.8% |
| Embedding latency (this laptop) | mean 6.5 ms, p95 8.3 ms | same |

**The key finding.** The classical embedder gives different textures a similarity of about
0.83–0.86. That is *above* the default accept threshold (0.72). With the old rule, an
**unenrolled animal would have been "identified" as an enrolled one**. Two changes respond
to this:

1. **Margin rule** (`app.identity.matcher.decide`, shared with the evaluator):
   - a *match* now also needs to lead the runner-up by 0.03 or more;
   - otherwise the result is **review**, which a person decides.
2. **Always confirm while uncalibrated:**
   - results carry `thresholds: "default-uncalibrated"`;
   - the app says *"not yet validated on real animals — always check"*;
   - it **always** asks the person to confirm the animal before opening a record.

**Remaining limitation:** in a household with only **one** enrolled animal there is no
runner-up, so the margin rule can't help. An unknown animal can still be proposed as that
animal. The person must confirm, and "Not this animal" is always offered.

## 3b: Safer matching

**Safe image intake** (`app/identity/images.py`):
- Accepts JPEG, PNG or WebP only, with an 8 MB per-photo limit, a 10-files-per-request limit, a
  decompression-bomb guard (`MAX_IMAGE_PIXELS`) and a minimum side of 64 px.
- A file that fails to decode returns `422 invalid_image:<reason>`. Before, a bad file was a 500.

**Embedder versioning:**
- `noseprints.embedding_dim` (migration `0005`, backfilled).
- Prints are compared only when **both the embedder name and the dimension** match.
- Identify reports `incompatible_prints`, and the UI tells the family to re-enrol.

**Duplicate enrolment:**
- `POST /households/{id}/duplicate-check` runs *before* the animal is created.
- On an animal's **first** enrolment, look-alike photos (similarity at or above the
  separate `duplicate_threshold` of 0.90) are refused with `409 possible_duplicate` unless
  `confirm_new=true`.
- Adding photos to an existing animal is never blocked.

**Outcomes:**
- `match`, `review`, `no_match` and `low_quality` are all kept.
- **The app never creates an animal from an identify result.**
- "Enrol as a new animal" is an explicit button.

**Frontend:**
- **Enrolment:**
  - photo tips plus the ring, and "photo k of 5" slots;
  - the duplicate question ("These photos look like DEMO Laxmi — is it the same animal?");
  - if fewer than 3 photos are clear, the app stays and asks for more for *that* animal,
    with plain-language reasons.
- **Identify:**
  - "similarity score (not a probability)";
  - confirm before opening a record;
  - "Report a problem for {name}" starts a case with `identity_method = nose_match`;
  - "Not this animal" or a `review` result gives a manual pick with confirmation;
  - `no_match` offers retake or "Enrol as a new animal";
  - low quality gives a reason plus retake tips.

## API and database changes

- **Migration `0005_noseprint_dim`** adds `noseprints.embedding_dim`, backfilled from the stored vectors.
- **New endpoint:** `POST /households/{id}/duplicate-check`.
- **Changed:** `POST /animals/{id}/enrol` accepts `confirm_new` and may return 409.
  `IdentifyResult` adds `embedder`, `gallery_prints`, `incompatible_prints` and `thresholds`.
- **New settings:** `PASHU_MATCH_MIN_MARGIN`, `PASHU_DUPLICATE_THRESHOLD`, `PASHU_THRESHOLDS_SOURCE`,
  `PASHU_MAX_UPLOAD_BYTES`, `PASHU_MAX_ENROL_FILES`, `PASHU_MAX_IMAGE_PIXELS` and `PASHU_MIN_IMAGE_SIDE`.

## Tests

`python -m pytest -q`: **77 passed.** The new suite is `tests/test_noseprint.py`, with 10 tests:
- every kind of invalid upload returns 422;
- the file-count limit;
- duplicate refused without confirmation, and nothing stored;
- adding photos to an existing animal is not a duplicate;
- distinct animals enrol without a warning;
- prints from another embedder or dimension are never compared, and are counted;
- the margin rule;
- the evaluation splits by animal and holds out unknowns;
- calibration uses validation only;
- the report is labelled synthetic and contains every required metric.

`npm run build`: PASS.

## Browser walk-through (demo farmer)

The browser pane blocks the camera, so seeded synthetic photos were fed through the app's own
gallery picker.

1. **Enrol "DEMO Laxmi":** tips card, 5 photo slots, save. The animal shows 5 📸.
2. **Enrol again with photos of the same synthetic animal:** "These photos look like DEMO
   Laxmi (similarity 100) — is it the same animal?" No animal was created. "Yes" opens Laxmi.
3. **Identify with a new shot:** "DEMO Laxmi, similarity score 100 (not a probability). Please
   check it is the right animal." The "not yet validated on real animals" note shows, then
   *Yes, open …* / *Report a problem for …* / *Not this animal*.
4. **Identify with a flat grey photo:** "Photo not clear — The photo is blurred. Move closer,
   use daylight and hold steady."

## Dependencies and known gaps

- **Real-data evaluation not done (external):** it needs owners' consent, images and multi-session
  capture (see the protocol). Until then **no accuracy may be claimed**, and the thresholds stay
  `default-uncalibrated`.
- **MobileNetV3 not benchmarked here:** `requirements-ml.txt` is not installed; it needs about
  1 GB of PyTorch. Benchmark it with the same command and manifest when real data exists.
- **Not measured on a phone:** latency and memory are from this laptop, not an entry-level Android phone.
- **Single-animal households:** see the margin limitation above.
