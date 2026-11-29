# Nose-print evaluation: data collection protocol

The app's nose identification has **not** been validated on real animals. This protocol
says how to collect the data that would let us make honest claims, and how to run the
evaluation (`backend/noseprint_eval`).

## Consent and privacy (before any photo)

1. **Owner consent for every collection session.** Explain the purpose (testing the app),
   what is photographed (the animal's muzzle only), who can see the images (the evaluation
   team only), how long they are kept, and that the owner can withdraw.
   - Record the consent date and the owner's agreement in a consent register.
   - Owner names and phone numbers are not stored in the manifest.
2. **Research IDs only.**
   - Each animal gets a research ID (e.g. `R-0001`) that is **separate** from any household,
     ear-tag or app ID.
   - The register linking research IDs to owners is stored apart from the images, with
     restricted access.
3. **Restricted images.**
   - Store images in access-controlled storage, not in git and not in the app's media folder.
   - Do not publish or share identifiable images without separate, explicit permission.
   - Delete them at the end of the retention period.

## What to capture

- **Several sessions per animal.** At least **2 sessions, on different days or at
  different times**.
  - The first session becomes the *gallery*; the others are *probes*.
  - Several shots inside one session are near-identical bursts. They are never treated
    as independent test samples.
- **3–5 shots per session**, taken the way the app guides: muzzle filling the ring,
  daylight, steady.
- **Variety in the real conditions:** devices (record the phone model), lighting
  (sun/shade/indoor), angle (front/slight left/slight right), wet or dry muzzle, and both
  species (cattle and buffalo).
- **Unknown animals:** include animals that will be **held out entirely** (the split does
  this automatically). They test whether the app correctly says "not enrolled".
- **Bad photos:** keep the deliberately bad shots too (blurred or dark). They measure the
  capture-failure rate.

## Manifest format (`manifest.csv`)

| column | example | notes |
| --- | --- | --- |
| `image_path` | `img/R-0001_s1_02.jpg` | relative to the manifest |
| `research_animal_id` | `R-0001` | never a household or tag ID |
| `species` | `cattle` / `buffalo` | |
| `session` | `s1` | the session name; the gallery is the alphabetically first one |
| `device` | `Redmi 9A` | |
| `lighting` | `sun` / `shade` / `indoor` | |
| `angle` | `front` / `left` / `right` | |
| `synthetic` | *(blank)* | `1` only for generated test data |

## Running the evaluation

```bash
cd backend
python -m noseprint_eval.run --manifest /secure/data/manifest.csv --out /secure/reports/eval-YYYYMMDD
```

**How the evaluation works:**
- **Split by animal.** Splits are made by **animal**, using a SHA-256 hash of the research
  ID, never by image.
- **Unknown set.** A share of animals is kept as the **unknown** set and never enrolled.
- **Threshold calibration.** Thresholds are calibrated on **validation animals only**,
  against a target false-acceptance rate, and then applied unchanged to the **test**
  animals and the unknown set.
- **Households.** Identification runs inside simulated households of 5, as in the app.
- **App rules.** It uses the app's own quality gate, embedder and decision rule
  (`app.identity.matcher.decide`, which includes the margin over the runner-up).

**What it reports:**
- unique animals and images by species;
- rank-1 accuracy, false rejection, false acceptance (wrong known animal), and how often
  an unknown animal is accepted or rejected;
- review rate and capture-failure rate;
- embedding latency, model parameter count and peak memory;
- species breakdowns only when there are at least 30 probes.

## Reporting results honestly

- **Measure on the target device.** Latency and memory are measured on the machine that
  runs the evaluation. Repeat on the intended entry-level phone before quoting them.
- **Quote the context.** Quote numbers only together with the dataset size, the protocol
  and the date.
- **Change thresholds only on validation.** Change the app's thresholds
  (`PASHU_MATCH_ACCEPT_THRESHOLD`, `PASHU_MATCH_REVIEW_THRESHOLD`, `PASHU_MATCH_MIN_MARGIN`,
  `PASHU_DUPLICATE_THRESHOLD`) only from a validation calibration. Set
  `PASHU_THRESHOLDS_SOURCE` to identify that run (e.g. `calibrated-2027-01-15-val`). Until
  then the app labels results *not yet validated* and always asks a person to confirm.
- **Benchmark before switching.** Compare MobileNetV3 (`requirements-ml.txt`) with the
  classical embedder only by running this same command, on the same manifest and the same
  target runtime.
