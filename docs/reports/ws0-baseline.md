# WS0: Baseline, migrations, backup and release safety

| | |
| --- | --- |
| Branch | `ws0-baseline` (from `main` @ `804c596`) |
| Baseline commit | `804c596` "Update copyright owner name in LICENSE file" |
| Status | Code complete. Production backup and expiry check **pending** (needs Render access). |

## Baseline before any change (recorded 2026-11-29)

| Check | Result |
| --- | --- |
| `python scripts/smoke_test.py` | PASS: 3/3 synthetic animals identified; quality gate works |
| `python scripts/e2e_http_test.py` | PASS: enrol, identify, low-quality gate, events |
| `python scripts/reminders_test.py` | PASS. Note: it *asserts* the P0 bug (a generic "vaccination" clears the FMD reminder); WS2 fixes it |
| `npm run build` (frontend) | PASS: tsc + vite, 260 kB JS |
| Automated test runner / CI | None existed (only the 3 scripts and the keep-warm ping) |

Environment: Windows 11, Python 3.12.10, Node 26.13.1, embedder `classical-grad-v1`.

## What changed

- **Alembic migrations.** `backend/alembic.ini` and `backend/migrations/`. `0001_baseline`
  reproduces the `create_all` schema exactly.
- **`app/migrate.py`** (`python -m app.migrate [--check]`). It stamps legacy `create_all`
  databases at the baseline, then upgrades. `init_db()` now migrates and never calls
  `create_all`. Startup applies migrations when `PASHU_AUTO_MIGRATE=true` (the default).
  With it set to `false`, startup refuses to run against an out-of-date schema.
  - *Deviation from the plan:* auto-migrate on startup is the default, so the existing
    Render start command keeps working after merge. An explicit migrate step is documented.
- **`app/backup.py`** and `scripts/db_backup.py`, `db_restore.py` and `db_verify.py`.
  - A portable JSON backup covers rows, revision, per-table counts and a SHA-256 content hash.
  - Restore migrates an *empty* target to the backup's revision, inserts the rows in
    FK order and refuses non-empty targets.
  - Verify checks counts, hashes and FK orphans.
- **Pytest suite** (`backend/tests/`). It ports the 3 scripts (which still run) and adds
  migration and backup tests. It runs on SQLite locally, and also on Postgres 16 in CI
  via `PASHU_TEST_DATABASE_URL`.
- **CI** (`.github/workflows/ci.yml`): backend on SQLite, backend on Postgres, and the frontend build.
- **Docs.** `docs/deployment.md` (env vars by name only, rollback procedure) and
  `docs/database.md` (migrations, backup runbook, expiry procedure).
- **`.gitignore`** now excludes `backups/` and `*.backup.json`, because backups hold personal data.

## API / database changes

No API change. The schema is unchanged: it is formalised as revision `0001_baseline`.
**Migration note:** the first deploy of this branch stamps the existing production
database at `0001_baseline`. No tables are re-created.

## Tests

```
cd backend && python -m pytest -q        ->  11 passed
python scripts/{smoke,e2e_http,reminders}_test.py  ->  all PASS
python -m app.migrate / --check          ->  revision 0001_baseline, exit 0
db_backup -> db_restore -> verify (CLI)  ->  ok: true, no orphans, no mismatches
npm run build                            ->  PASS
```

What the new tests cover:
- **Models vs. migrations.** Head matches the ORM exactly (`compare_metadata` returns no diff).
- **Legacy upgrade.** A `create_all` DB with data upgrades with its data kept.
- **Idempotency.** Running migrate twice is safe.
- **Backup round trip.** It goes through a JSON file, then restore and verify.
- **Safety checks.** Restore refuses a non-empty target, and verify detects a deleted row.

## Known gaps and dependencies

- **Production backup, test restore and expiry confirmation: pending.** This needs
  someone with Render dashboard access (the repository owner). The exact runbook is in
  `docs/database.md`. This report must be updated with the date, the provider's stated
  expiry and the `db_verify` output.
- **Postgres not run locally.** Postgres behaviour is verified only in CI (no local Postgres).
- **Deployment rollback** is documented, not exercised: it needs dashboard access.
- **One owner per workstream.** This is a single-developer branch stack (`ws0-baseline` → `ws1-auth` → …).
  The team assigns owners.
