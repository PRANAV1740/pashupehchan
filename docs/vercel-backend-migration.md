# Moving the PashuPehchan backend from Render to Vercel + Neon

> **To the AI assistant reading this:** you are helping **Pranav**, the owner of the
> `PRANAV1740/pashupehchan` repository and of its Vercel and Render accounts, move the
> backend API from Render to Vercel and its database from Render Postgres to Neon.
> The code changes are already in the repository (branch `vercel-backend`, opened as a
> pull request by a contributor). What remains needs Pranav's accounts, so **you guide,
> he clicks**. Work through the steps below **one at a time**:
> - explain *why* each step matters, using the reasons given here;
> - tell him exactly what to click or run;
> - ask him to confirm the result before moving on.
>
> Read the whole file once before starting.

## Rules for the assistant

1. **Secrets never go in the chat or in git.** Database URLs contain passwords. Ask
   Pranav to paste them only into the Vercel/Neon dashboards or his own terminal, and
   to share command *output* with you, not the URLs. If he pastes one by mistake, tell
   him to rotate it (Neon: *Roles → Reset password*).
2. **Backups contain personal data** (phone numbers, households). Keep the files outside
   the repo (`backups/` is git-ignored) and delete them once the move is verified.
3. **Don't delete anything on Render** until the new setup has run for at least a week,
   and until the date check in step 9.
4. **Stop and diagnose** if any verification step fails. Don't skip ahead. The old
   Render setup keeps working the whole time, so there is no rush.
5. Do not claim the move worked until the step 7 checks pass.

## Why this move (explain this to Pranav first)

**The problem he is seeing:** the live app often says it is **offline**.
- The website on Vercel is fine. The **backend on Render's free tier goes to sleep** after
  about 15 minutes without traffic, and waking it takes **30–60 seconds**.
- Until it wakes, the app can't reach it and correctly reports "offline". In a judges'
  demo that looks like the app is broken.

**What Vercel changes:** Vercel runs the same FastAPI code as a serverless function.
- A cold start takes about **1–3 seconds** instead of 30–60.
- Nothing needs keeping warm, and the GitHub "keep-warm" workflow becomes unnecessary.
- Frontend and backend live in one dashboard.

**Why the database has to move anyway:** the free Render Postgres database **expires on
20 Dec 2026** (`docs/database.md`).
- **Neon** is a free Postgres that is built for serverless use and plugs into Vercel.
- It has a connection *pooler*, which serverless functions need because each instance
  opens its own connections.

**Why it's safe to try:**
- The code works on both hosts. On Render nothing changes, because serverless mode only
  switches on when Vercel sets `VERCEL=1`.
- The old setup stays live until the frontend is pointed at the new backend, and pointing
  it back is a one-variable change.

## What the pull request changed, and why

| Change | File(s) | Why it was needed |
| --- | --- | --- |
| Vercel entry point | `backend/api/index.py` | Vercel runs Python files in `api/` as functions and serves the ASGI `app` they export. This file just exposes the existing FastAPI app. |
| Routing config | `backend/vercel.json` | Rewrites every URL to that one function, so FastAPI keeps routing `/health`, `/auth/...` and the rest exactly as before. `maxDuration: 60` gives enrolment (5 photos) enough time. |
| Python version, upload filter | `backend/.python-version`, `backend/.vercelignore` | Pins Python 3.12, which the code and tests use. Leaves tests, eval data and local DBs out of the deployment. |
| Serverless mode | `backend/app/config.py` (`serverless`, `images_on_disk`) | Detected from `VERCEL=1`. Vercel's filesystem is read-only, so nose photos are never written to disk; only the fingerprint vectors are stored, in the database, which was already the production setting. |
| Connection handling | `backend/app/db.py` (`engine_options`) | A serverless instance can be frozen between requests, so it must not hold its own pool (`NullPool`). Neon's pooler does the pooling. Poolers in transaction mode break psycopg's prepared statements, so those are turned off. Without a real `DATABASE_URL`, startup fails with a clear message instead of silently using SQLite. |
| Safe migrations at startup | `backend/app/migrate.py`, `backend/app/db.py` | Several cold starts can happen at once. A Postgres advisory lock makes them migrate one at a time. When the schema is already current, the check is a single quick query, so cold starts stay fast. |
| Smaller photo uploads | `frontend/src/imageUpload.ts`, `frontend/src/api.ts` | **Vercel accepts at most 4.5 MB per request**, and enrolment sends 5 photos together. Phone gallery photos are often 3–5 MB each. The browser now shrinks each photo to at most 1024 px. The server only ever uses a 256×256 copy, so matching is unaffected, and uploads get faster on slow networks. Tested: an 8.8 MB photo became about 300 KB. |
| Tests and docs | `backend/tests/test_serverless.py`, `frontend/src/imageUpload.test.ts`, `docs/deployment.md`, this file | Cover all of the above. CI runs them on SQLite and Postgres. |

## Before starting: what Pranav needs

- Access to the Vercel account that hosts `pashupehchan-psi.vercel.app`, and to Render.
- A computer with **Python 3.12** and **git**, the repository cloned, and the backend
  dependencies installed:
  ```bash
  cd backend
  python -m venv .venv
  # Windows: .\.venv\Scripts\Activate.ps1 | macOS/Linux: source .venv/bin/activate
  pip install -r requirements-dev.txt
  ```
- About **45 minutes** at a quiet time, when no farmer is using the app. Anything saved to
  the old backend after the backup in step 3 would not be copied.

## Step 1: Review and merge the pull request

- Check that CI is green on the PR (backend on SQLite and Postgres, frontend, API contract).
- Merge it.
- **Why it's safe:** Render redeploys the merged code, but nothing changes there, because
  serverless mode is off without `VERCEL=1`. The frontend gets the photo shrinking, which
  helps on any host.
- **Verify:** after Render redeploys, `https://pashupehchan-api.onrender.com/health`
  returns `{"status":"ok", ...}`. The first request may take up to a minute while Render
  wakes up.

## Step 2: Create the Neon database

1. In Vercel, open **Storage** → **Create Database** → **Neon** (Marketplace). Using this
   integration also sets up database branches for preview deployments.
2. **Region:** pick the one closest to the users, **AWS Asia Pacific (Singapore)**
   (`aws-ap-southeast-1`). Note it down; the backend function will use the matching region.
3. Open the database in Neon and find its **two connection strings**:
   - **Pooled**: the host contains `-pooler`. This is for the running app (step 5).
   - **Direct**: no `-pooler`. Use this for the one-off restore (step 4).
- **Why two:** the app makes many short connections, so it goes through the pooler. The
  restore is one long session, so it goes direct.
- **Verify:** the Neon dashboard shows the database with no tables yet.

## Step 3: Back up the Render database

Get the **External Database URL** from Render (the database's *Connect* menu). In
Pranav's terminal, inside `backend/` with the venv active:

```bash
python scripts/db_backup.py --url "<Render External Database URL>" --out backups/prod-YYYYMMDD.json
```

- **Why:** this portable JSON copy is what gets moved to Neon. It is also the safety net
  if anything goes wrong.
- **Verify:** the command prints a row count for each table, and the file exists. Ask
  Pranav for the printed counts (not the file itself) and keep them for step 4.

## Step 4: Restore into Neon and verify

```bash
python scripts/db_restore.py --in backups/prod-YYYYMMDD.json --url "<Neon DIRECT connection string>"
python scripts/db_verify.py --url "<Neon DIRECT connection string>" --backup backups/prod-YYYYMMDD.json
```

- **Why:** `db_restore` first builds the schema in Neon at the backup's migration
  revision, then copies every row. `db_verify` proves the copy is exact: the same row count
  and content hash for every table, and no rows pointing at missing parents.
- **Order matters:** do this **before** the Vercel backend first connects to Neon. The
  restore refuses to write into a database that already contains rows.
- **Verify:** `db_verify` exits with code 0 and reports every table as matching.
  - If it fails, don't continue. In the Neon console, delete the database's tables (or
    create a fresh branch) and run step 4 again.

## Step 5: Create the backend project on Vercel

1. In Vercel, click **Add New… → Project** and import `PRANAV1740/pashupehchan` **again**.
   This makes a second project; the frontend project stays as it is.
   - **Project name:** e.g. `pashupehchan-api`
   - **Root Directory:** `backend`
   - **Framework Preset:** *Other*. Leave the build and output settings empty.
2. **Environment variables** (Production, and Preview where noted):

   | Name | Value | Notes |
   | --- | --- | --- |
   | `DATABASE_URL` | Neon **pooled** connection string | Secret. With the Neon integration it may be set automatically: check that it is the pooled one (host contains `-pooler`) |
   | `PASHU_CORS_ORIGINS` | `https://pashupehchan-psi.vercel.app` | Only the real frontend may call the API |
   | `PASHU_STORE_IMAGES` | `false` | No photo files, only vectors (serverless mode enforces this too) |
   | `PASHU_DEMO_LOGIN_ENABLED` | the same value as on Render | Keeps the judge-demo tab working |
   | Any other `PASHU_*` set on Render | the same values | Copy them across so behaviour stays identical |

   Don't set `VERCEL` or `PASHU_SERVERLESS`: Vercel sets `VERCEL=1` itself.
3. **Function region:** *Settings → Functions → Function Region* → **Singapore (sin1)**,
   to sit next to the Neon database from step 2.
   - **Why:** every request makes several database round trips, so keeping the function
     and the database in the same region keeps the app fast.
4. **Deploy.**
- **Verify:**
  - `https://<new-backend>.vercel.app/health` returns `{"status":"ok","embedder":"classical-grad-v1"}`.
  - `https://<new-backend>.vercel.app/docs` opens the API docs.
  - **Schema check:** in Pranav's terminal, with `DATABASE_URL` set to the Neon pooled URL
    for that one command, `python -m app.migrate --check` prints the same `current` and
    `head` revisions and exits 0.
  - **If `/health` fails:** open the deployment's **Logs** in Vercel.
    - "Serverless deploys need a real Postgres database" means `DATABASE_URL` is missing.
    - A connection error means the URL is wrong or not the pooled one.

## Step 6: Point the frontend at the new backend

1. In the **frontend** Vercel project, go to *Settings → Environment Variables* and set
   `VITE_API_URL` to `https://<new-backend>.vercel.app`.
2. **Redeploy the frontend** (*Deployments → ⋯ → Redeploy*).
- **Why redeploy:** Vite bakes `VITE_API_URL` into the JavaScript at build time, so
  changing the variable alone does nothing.
- **After the redeploy:** phones that already have the app installed show the in-app
  "update available" prompt, which loads the new version.

## Step 7: Check the live app (don't skip)

On a phone or browser, at `https://pashupehchan-psi.vercel.app`:

1. **Cold start:** wait 20+ minutes untouched, then open the app. It should show
   **online** within a few seconds, not "offline".
2. **Judge demo:** sign in as *DEMO Lakshmi*. Her animals and reminders appear, which
   confirms the restored data is being served.
3. **Real account:** an existing user (or Pranav's own account) signs in with phone + PIN
   and sees their own household.
4. **Photo upload:**
   - Identify an animal with a **gallery** photo straight from the phone camera (several MB).
   - It must return a result or a clear photo-quality message, never a network error.
   - Optionally enrol a test animal with 5 photos.
5. **Write path:** log an event (e.g. a deworming), refresh, and check it is still there.
6. **Co-op view:** sign in as *DEMO Co-op admin* and check that the dashboard and work list
   load.

If any of these fail, use the rollback below while you investigate.

## Step 8: Tidy up

- **Keep-warm workflow:** disable `.github/workflows/keep-warm.yml` (*GitHub → Actions →
  Keep backend warm → ⋯ → Disable workflow*). It pings Render, which is no longer used.
- **README:** update the **API** link to the new backend URL.
- **Backups:** delete the backup JSON from step 3 once step 7 passes, or store it
  encrypted outside the repo.

## Step 9: Retire Render (after about a week)

- Once the new setup has run cleanly for about a week, suspend and then delete the Render
  web service and database.
- **This must happen before 20 Dec 2026, when the Render database expires anyway.** If the
  move isn't finished by then, follow `docs/database.md` urgently.

## Rollback

- **Before step 6:** nothing has switched, so just stop. Render is still live.
- **After step 6:**
  1. Set the frontend's `VITE_API_URL` back to `https://pashupehchan-api.onrender.com` and
     redeploy the frontend. This works only while Render still exists (step 9 not done).
  2. Anything saved through the new backend after the switch is only in Neon. If you roll
     back, copy it back with the same scripts: back up Neon, then restore into an empty
     database. Ask the contributor for help if that is needed.

## Questions Pranav might ask (answers for the assistant)

- **"Will cold starts be zero now?"** No. A Vercel function still cold-starts after idle
  time, but in about 1–3 s instead of 30–60 s. The app's status turns online almost at once.
- **"Is it free?"**
  - Vercel's Hobby plan and Neon's free tier cover a prototype of this size.
  - Neon's free tier pauses compute when idle and resumes in under a second.
  - Hobby functions can run for up to 60 s, which is what `vercel.json` uses.
- **"Do the nose-photo results change because photos are shrunk?"** No. The quality check
  and the matcher both resize every photo to 256×256 before using it, so a 1024 px upload
  carries all the detail they use.
- **"What about preview deployments touching production data?"** With the Neon
  integration, each preview gets its own database branch, so a preview's migrations and
  test data never touch production.
- **"Why not just pay for Render?"** That also fixes the sleeping, but the database still
  has to move before 20 Dec. Vercel + Neon fixes both on free tiers and keeps hosting in
  one place.
