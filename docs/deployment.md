# Deployment and configuration

Values only appear here by **name**. Secret values live in the Render / Vercel
dashboards and must never be committed.

## Backend on Vercel (recommended) + Neon Postgres

Why: Render's free tier puts the backend to sleep after about 15 idle minutes, so the
first visitor waits 30–60 s and the app reports "offline" meanwhile. A Vercel function
cold-starts in about 1–3 s. The free Render Postgres also expires (20 Dec 2026), so the
database has to move either way; Neon is free and connects to Vercel in a few clicks.
The step-by-step move, including copying the data, is in
[`vercel-backend-migration.md`](vercel-backend-migration.md).

| Setting | Value |
| --- | --- |
| Project | A **second** Vercel project from the same repo (the frontend stays a separate project) |
| Root directory | `backend` |
| Framework preset | Other (Vercel reads `backend/vercel.json`, `api/index.py`, `requirements.txt`, `.python-version`) |
| Build / output commands | leave empty |

How it works:
- `backend/api/index.py` exports the FastAPI `app`; `backend/vercel.json` rewrites every
  path to it, so all routes keep their URLs (`/health`, `/auth/...`).
- Vercel sets `VERCEL=1`, which switches on **serverless mode** (`PASHU_SERVERLESS`):
  - no local connection pool and no psycopg prepared statements (Neon's pooler does
    the pooling);
  - images are never written to disk;
  - startup refuses to run without a real `DATABASE_URL`.
- Migrations still run automatically at startup. Concurrent cold starts are serialised by
  a Postgres advisory lock, and when the schema is already at head the check is a single
  query.
- Request bodies are limited to 4.5 MB on Vercel, so the app shrinks each nose photo to
  ≤1024 px before uploading (`frontend/src/imageUpload.ts`). The server only uses a
  256×256 copy anyway.

Use Neon's **pooled** connection string (host contains `-pooler`) as `DATABASE_URL`.
With Neon's Vercel integration, preview deployments get their own database branch, so a
preview never migrates the production data.

## Backend on Render (current, Python web service)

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
| `PASHU_SERVERLESS` | Serverless mode; defaults to on when Vercel's `VERCEL` variable is set | no |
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
Render backend doesn't sleep before a demo. Once the backend runs on Vercel it is not
needed: disable the workflow (or change its URL) after the switch.

## Rollback

Both platforms deploy from git commits, so rolling back means redeploying a known-good commit:

1. Find the commit. The pre-workstream baseline is `804c596` on `main`.
2. **Render:** service → *Deploys* → pick that deploy → *Rollback* (or *Manual Deploy* → that commit).
   **Vercel:** project → *Deployments* → that deployment → *Promote to Production*.
3. **Database:** code rollbacks do *not* undo schema migrations. Before deploying a
   release that adds migrations, take a backup (`docs/database.md`). To roll back across
   a migration, restore that backup into a fresh database and point `DATABASE_URL` at it,
   or run `alembic downgrade <revision>` from `backend/` when the downgrade is non-destructive.
