# Deployment and configuration

Values only appear here by **name**. Secret values live in the Render / Vercel
dashboards and must never be committed.

## Backend (Render, Python web service)

| Setting | Value |
| --- | --- |
| Build command | `pip install -r backend/requirements.txt` |
| Start command | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |

With the default `PASHU_AUTO_MIGRATE=true`, pending migrations are applied at startup.
To migrate as a separate step instead, set `PASHU_AUTO_MIGRATE=false` and use:
`cd backend && python -m app.migrate && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
With auto-migrate off, the server refuses to start against an out-of-date schema.

### Environment variables

| Name | Purpose | Secret? |
| --- | --- | --- |
| `DATABASE_URL` | Postgres connection string (Render-style; wins over `PASHU_DATABASE_URL`) | **yes** |
| `PASHU_DATABASE_URL` | Alternative DB URL; SQLite default for local dev | yes if Postgres |
| `PASHU_CORS_ORIGINS` | Comma-separated allowed origins (set to the Vercel URL) | no |
| `PASHU_STORE_IMAGES` | `false` in production: keep only fingerprint vectors, no image files | no |
| `PASHU_AUTO_MIGRATE` | Apply migrations on startup (default `true`) | no |
| `PASHU_MEDIA_DIR` | Where images are written when `PASHU_STORE_IMAGES=true` | no |
| `PASHU_MATCH_ACCEPT_THRESHOLD`, `PASHU_MATCH_REVIEW_THRESHOLD`, `PASHU_QUALITY_*` | Identity thresholds (see `app/config.py`) | no |

Later workstreams add more settings; each is documented in `app/config.py` and in
its workstream report.

## Frontend (Vercel, Vite)

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Output directory | `dist` |
| `VITE_API_URL` | Backend base URL (not secret) |

## Keep-warm

`.github/workflows/keep-warm.yml` pings `/health` every 10 minutes so the free-tier
backend doesn't sleep before a demo.

## Rollback

Both platforms deploy from git commits, so rolling back means redeploying a known-good commit:

1. Find the commit. The pre-workstream baseline is `804c596` on `main`.
2. **Render:** service → *Deploys* → pick that deploy → *Rollback* (or *Manual Deploy* → that commit).
   **Vercel:** project → *Deployments* → that deployment → *Promote to Production*.
3. **Database:** code rollbacks do *not* undo schema migrations. Before deploying a
   release that adds migrations, take a backup (`docs/database.md`). To roll back across
   a migration, restore that backup into a fresh database and point `DATABASE_URL` at it,
   or run `alembic downgrade <revision>` from `backend/` when the downgrade is non-destructive.
