# Known technical limitations (as of 2026-11-29)

This is honest status, not a roadmap. Each workstream report in `docs/reports/` has more detail.

## Identity (nose prints)
- **Not validated on real animals.** No accuracy may be claimed. The evaluation harness exists
  (`backend/noseprint_eval`); it has only run on **synthetic** textures.
- **Default thresholds are uncalibrated**, and the app says so. A person always confirms the
  identified animal.
- **Unknown animals in small households.** With the classical embedder, different textures can
  look alike (similarity about 0.84). A margin rule sends close calls to human review, but in a
  household with **one** enrolled animal an unknown animal can still be *proposed* as that animal.
- **MobileNetV3 not benchmarked**, and latency/memory were measured only on a laptop, not an
  entry-level phone.

## Voice
- **Speech recognition is untested on real devices** in all 9 languages
  (`docs/voice-capability-matrix.md`). Typing and tap-entry always work.
- **First-pass word lists** written without native review. Extraction is unit-tested with
  fixtures, not with real speech, dialects or noise.

## Health rules
- **No veterinary review yet.** Triage rules (`triage-v1`) and the vaccination schedule are
  labelled *pending veterinary review*. Nothing in the app diagnoses or suggests medicine.

## Health cases / agent
- **Rules-only agent.** It is deterministic, with no language model. This was a project
  decision, not a fallback.
- **No real SMS, phone or 1962 integration.** External notification is **simulated** and
  labelled as such. The in-app queue to the co-op is real.
- **The case summary is a template in English** (it is meant for the vet).

## Offline
- **Limited scope.** Only event capture, the minimal animal list, and sync work offline.
  Identification, enrolment, cases and reminders need a connection.
- **Not tested in real airplane mode on a phone.** Offline was simulated by stopping both servers.
- **Unencrypted local data.** IndexedDB data is minimal and wiped on sign-out, but is not
  encrypted beyond the browser.

## Accounts and security
- **No SMS verification.** The real sign-in is phone + PIN, with no OTP check of the phone
  number. Registration reveals that a number already exists (409).
- **No self-service PIN reset.** Recovery and claiming pre-existing households go through an
  operator (`scripts/assign_owner.py`).
- **Bearer token in localStorage.** The frontend and API are on different sites, so an httpOnly
  cookie wasn't used. Tokens are revocable and expire.

## Operations
- **Production database not yet backed up or migrated** (it needs Render access), and the
  20 Dec 2026 expiry is **unverified** (`docs/database.md`).
- **Not deployed.** These changes are not on the live demo URLs until the PRs are merged and
  deployed. No staging environment has been tested.
- **No backup demo video yet.**
