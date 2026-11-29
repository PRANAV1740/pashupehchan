# Database: migrations, backup, restore, continuity

## Migrations (Alembic)

- Migration files: `backend/migrations/versions/`. The baseline `0001_baseline` is the
  schema that `create_all` produced at commit `804c596`.
- Apply: `cd backend && python -m app.migrate` (also runs at startup unless
  `PASHU_AUTO_MIGRATE=false`).
- Check: `python -m app.migrate --check` exits 1 if the DB is behind.
- **Legacy databases** (created by `create_all`, so no `alembic_version` table) are
  *stamped* at the baseline and then upgraded. Their existing rows are kept.
- `tests/test_migrations.py` checks two things: migrations at head match the ORM models
  exactly, and a legacy DB upgrades without losing data.
- New schema change: edit `app/models.py`, then from `backend/` run
  `alembic revision --autogenerate -m "..."`, review the file, and run the tests.

## Backup → restore → verify (portable, works on SQLite and Postgres)

```bash
cd backend
# 1. Back up production (URL comes from the Render dashboard; never commit it)
python scripts/db_backup.py --url "<DATABASE_URL from Render>" --out backups/prod-YYYYMMDD.json
# 2. Restore into a separate, empty test database (a SQLite file is fine)
python scripts/db_restore.py --in backups/prod-YYYYMMDD.json --url sqlite:///backups/restore-test.db
# 3. Verify counts, content hashes and FK integrity (restore runs this too)
python scripts/db_verify.py --url sqlite:///backups/restore-test.db --backup backups/prod-YYYYMMDD.json
```

`db_verify` exits 0 only when every table matches the backup's row count and content
hash, with no orphaned foreign keys. The `backups/` folder is git-ignored. **Backups
contain personal data**: store them encrypted or delete them after use.

Also take a native Postgres dump, which covers sequences and server-side details:

```bash
pg_dump --format=custom --no-owner --dbname "<DATABASE_URL>" --file backups/prod-YYYYMMDD.dump
pg_restore --no-owner --dbname "<NEW_DATABASE_URL>" backups/prod-YYYYMMDD.dump
```

## Continuity: the hosted Postgres expiry (P0)

The 29 Nov 2026 status report says the free Render Postgres **expires on 20 Dec 2026**.
This hasn't been verified yet. It needs someone with access to the Render account:

1. In the Render dashboard → the database → check the stated expiry or deletion date.
2. Take both backups above. Then prove the restore with `db_restore.py` into a test DB.
3. Before the expiry, create the replacement database (a paid Render instance, or
   another Postgres host). Restore into it, verify it, then switch the backend's
   `DATABASE_URL` and redeploy.
4. Record the date, the provider's stated expiry, and the verification output in
   `docs/reports/ws0-baseline.md`.

**Status: pending.** It needs Render account access, which belongs to the repository
owner, not this workstream.
