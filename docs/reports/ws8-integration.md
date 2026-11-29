# WS8: Integration, regression and demo readiness

| | |
| --- | --- |
| Branch | `ws8-integration` (stacked on `ws7-coop`, so it contains all workstreams) |
| Status | Done for everything that can run locally. Staging deploy, real devices and the backup video are **pending** (external) |

## What was added

- **API contract check:**
  - `backend/scripts/export_openapi.py` → `frontend/openapi.json` → `npm run api:types` →
    `frontend/src/generated/api-schema.ts`.
  - `frontend/src/contract.ts` makes `tsc` fail if a response field the app reads disappears
    from the server, or a request field the app sends isn't accepted. The check was proven
    with a deliberate drift probe.
  - A new CI job, `api-contract`, regenerates both files, fails on any diff, then type-checks.
- **Resilience and log hygiene** (`backend/tests/test_resilience.py`):
  - no PIN, token or OTP reaches the logs across register, failed login, login and demo OTP;
  - a case survives a "server restart" (pool disposed, fresh app lifespan) and continues;
  - `/health` exposes nothing sensitive.
  - Earlier workstreams already cover routing failure and retry, agent tool errors and resume,
    lost sync responses, and 401 pauses.
- **Demo dataset:** `scripts/seed_demo.py --reset` now also creates one example red case,
  run through the **real** agent and approval path, so the co-op work list and a full timeline
  are visible from the start. A test covers it.
- **Docs:**
  - `docs/demo-script.md`: the §6 journey step by step, the agentic checklist, the reset
    procedure and fallbacks;
  - `docs/limitations.md`;
  - `docs/external-reviews.md`: every external review is marked **pending / not obtained**;
  - the README is rewritten with no unsupported claims, plus a "real vs simulated" table and
    current run and test instructions.

## Final regression (this branch)

```
backend:  python -m pytest -q            -> 86 passed
frontend: npm test                       -> 51 passed
frontend: npm run build                  -> PASS (tsc incl. API contract + vite + versioned sw.js)
CI (fork): backend SQLite + backend Postgres 16 + frontend + api-contract
```

**Critical-journey regression coverage:**

| Area | Tests |
| --- | --- |
| Enrolment / identification / quality / duplicates / embedder isolation | `test_api_e2e`, `test_identity_smoke`, `test_noseprint` |
| Event logging and vaccine reminders | `test_events_reminders`, `test_reminders`, `extract.test.ts` |
| Triage and the case workflow | `test_cases` |
| Permissions, consent, demo isolation, audit | `test_access_control`, `test_auth`, `test_demo_seed` |
| Organisation views and export | `test_org_dashboard` |
| Offline queue and sync | `sync.test.ts` |
| Migrations and backup/restore | `test_migrations`, `test_backup_restore` |
| Contract and translations | `contract.ts`, `completeness.test.ts` |

## Integrated walk-through (local, reset demo data)

The workstreams were each verified in the browser; see their reports. The final integrated pass:
- Judge demo → **DEMO Co-op admin** → dashboard → **Work list** shows the seeded urgent case
  for DEMO Kali and FMD 12 days overdue for DEMO Gauri.
- Opening the case shows it read-only for the admin:
  - urgent, with the rule reason;
  - "vet review pending";
  - in the co-op queue and assigned to the DEMO vet;
  - SMS *simulated*;
  - follow-up date;
  - the full 👤 / 🤖 / ⚙️ / 🤝 timeline.

## Pending (cannot be done from this machine, and not claimed)

- **Staging deploy and smoke test** on Render/Vercel: it needs the repository owner's
  accounts. The runbook is in `docs/deployment.md`.
- **Production database backup, restore drill and expiry migration:** it needs Render access
  (`docs/database.md`).
- **Entry-level Android device test**, including real airplane mode and Web Speech per language.
- **Recorded backup demo video.**
- **External reviews**, all pending (`docs/external-reviews.md`).
