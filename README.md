# PashuPehchan 🐃

**पशु पहचान, "animal identity"**

> **Naak se pehchan, awaaz se khata**: identity by the nose, a record kept by voice.

PashuPehchan connects an animal's identity to its healthcare journey. It gives every
**untagged** cattle or buffalo an identity from a photo of its nose and keeps its health record
by **voice or touch**. Vaccinations are tracked per vaccine, and health concerns move through a
recoverable **health-case workflow** that the family controls. Co-operatives see only what
families choose to share. The app is phone-first, has a UI in 9 Indian languages, and is
designed for people who don't type.

### ▶ Live demo: https://pashupehchan-psi.vercel.app

| | Link |
| --- | --- |
| **App** | https://pashupehchan-psi.vercel.app |
| **API** | https://pashupehchan-api.onrender.com ([docs](https://pashupehchan-api.onrender.com/docs)) |

> **Live vs. this branch.** The live URLs run the version deployed before the
> production-readiness workstreams. The features below take effect once these changes are merged
> and deployed. The backend is on a free tier: the **first request after a pause takes 30–60 s**.

## What it does

| Module | What it does |
| --- | --- |
| 🔐 **Sign-in, ownership and consent** | Real sign-in with phone + PIN. Each family sees only its own households. Co-ops get access **only** through a family's consent, scoped (animals / health records / reminders / cases), time-limited and revocable. Every sensitive read, write, share and export is audited. |
| 🧪 **Judge demo (simulated)** | A separate sign-in tab with seeded **DEMO** accounts and a one-time code shown on screen (no SMS). Demo sessions can never reach real data. |
| 🐽 **Nose-photo identity** | Enrol 5 nose photos per animal. Identify from one photo, within the household. A quality gate rejects blurry or dark photos, and a duplicate check runs before enrolment. **A person always confirms the animal**, because the thresholds are not yet calibrated on real animals. |
| 🎙️ **Voice / touch logging** | The transcript is editable. The app extracts event, vaccine and date, catches negation ("no fever" is not logged), asks when unsure ("कल" = yesterday?), and saves only after a check screen. Tapping always works. |
| 🔔 **Vaccine-specific reminders** | FMD/HS/BQ/deworming schedules. Only the named vaccine's reminder changes, and a generic "vaccination" changes nothing. Retries are idempotent, and the passbook shows what each event completed. |
| 🚑 **Agentic health cases** | A rules-only agent with narrow, permission-checked tools. It confirms identity, reads permitted history, asks clarifying questions, applies **deterministic** triage (never a diagnosis or medicine), asks the family before sharing, routes to the co-op queue with truthful status (SMS **simulated**), recovers from failure, and tracks follow-up and outcome. The case survives a reload. |
| 📴 **Bounded offline** | After one online visit, the app opens offline. You can record events into an on-phone queue, which syncs **exactly once** with honest status. |
| 📊 **Co-op dashboard** | Only consented households: coverage, overdue vaccinations, open cases, overdue follow-ups, village filter, staff assignment, and admin-only audited CSV export. |

**Languages:** English, हिन्दी, मराठी, ગુજરાતી, ਪੰਜਾਬੀ, বাংলা, தமிழ், తెలుగు, ಕನ್ನಡ. Every screen
string exists in all 9 (enforced by a test). Translations other than English are a first pass,
pending native review.

## Accuracy status

**No identification accuracy has been measured on real animals yet.** The evaluation harness
(`backend/noseprint_eval`) has only been run on synthetic textures, so its numbers are pipeline
checks, not accuracy claims. Any accuracy figure presented elsewhere (for example in a pitch
deck, based on a public dataset) has **not been reproduced in this repository**. Until consented
real-animal data is collected under [`docs/noseprint-data-protocol.md`](docs/noseprint-data-protocol.md)
and evaluated, the correct statement is "not yet measured". See
[`docs/limitations.md`](docs/limitations.md).

## What is real, and what is not (yet)

| Real and tested | Simulated or pending |
| --- | --- |
| Accounts, sessions, per-household access, consent, audit | Judge-demo OTP (**simulated**, demo data only) |
| In-app routing of cases to the co-op queue | SMS / phone / 1962 notification (**simulated**, labelled) |
| Deterministic triage rules, vaccine schedule | **Veterinary review pending** for both |
| Nose-print pipeline and evaluation harness | **No real-animal accuracy yet**: synthetic-data pipeline checks only |
| Voice extraction logic (unit-tested in 9 languages) | **Speech recognition untested on devices** |
| Offline queue + exactly-once sync (tested on a production build) | Not yet tested on a real phone in airplane mode |

See [`docs/limitations.md`](docs/limitations.md) and [`docs/external-reviews.md`](docs/external-reviews.md).

## Run locally

**Backend** (Python 3.12):
```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt      # optional: -r requirements-ml.txt for MobileNet
python -m app.migrate                    # schema migrations (also run automatically at startup)
python scripts/seed_demo.py --reset      # optional: labelled DEMO data for the judge-demo tab
uvicorn app.main:app --reload            # http://localhost:8000
```

**Frontend** (Node 22+):
```bash
cd frontend
npm ci
npm run dev                              # http://localhost:5173
npm run build && npm run preview         # production build incl. the offline service worker
```

**Tests:**

| Command | What it runs |
| --- | --- |
| `cd backend && python -m pytest -q` | 86 tests |
| `cd frontend && npm test` | 51 tests |
| `npm run build` | type-check, plus the API contract check against `src/generated/api-schema.ts` |

CI runs the backend tests on SQLite **and** Postgres, plus the frontend tests, the build and the API-contract drift check.

## Documentation

- [`docs/demo-script.md`](docs/demo-script.md): the end-to-end judge journey and the reset procedure
- [`docs/deployment.md`](docs/deployment.md): env vars (names only) and rollback
- [`docs/database.md`](docs/database.md): migrations, backup/restore/verify, the expiry runbook
- [`docs/noseprint-data-protocol.md`](docs/noseprint-data-protocol.md): consented data collection and evaluation
- [`docs/voice-capability-matrix.md`](docs/voice-capability-matrix.md) and [`docs/voice-test-phrases.md`](docs/voice-test-phrases.md)
- [`docs/reports/`](docs/reports/): one evidence report per workstream (WS0–WS8)

## Tech stack

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, Pillow and NumPy, with optional PyTorch for MobileNetV3. SQLite for dev, Postgres in production.
- **Frontend:** Vite, React and TypeScript PWA, with IndexedDB for the offline queue.
- **Integrations:** none yet. SMS is simulated.

## License

[MIT](./LICENSE) © 2026 Pranav
