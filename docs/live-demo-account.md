# Add the judge demo account to the live database

This guide puts the labelled **DEMO** accounts into the live Neon database behind the
Vercel backend, so the Judge demo tab works on the live site. It only creates demo records.
Real farmers' data is never touched.

**Keep your database connection string private.** It contains the password. Put it only
into your own terminal, and never paste it into a chat, a commit or a file.

## What gets created

- **Accounts (no PIN, signed in with the simulated code shown in the app):**
  - `DEMO Lakshmi Devi (farmer)`: phone `+910000000001`
  - `DEMO Harpal Singh (farmer, not shared)`: phone `+910000000002`
  - `DEMO Co-op admin`: phone `+910000000003`
  - `DEMO Field worker`: phone `+910000000004`
  - `DEMO Veterinarian`: phone `+910000000005`
- **Organisation:** `DEMO Shree Krishna Dairy Co-op`, join code `DEMOCOOP`
- **Households and animals:** Lakshmi's (DEMO Gauri, DEMO Kali) and Harpal's (DEMO Rani)
- **Case:** one example case for Kali, already sent to the co-op and assigned to the vet

Demo sessions can only reach demo data. The phone numbers use the unused `+91 00000 0000x`
range, so they can't be mistaken for real farmers.

## Before you start

1. Have the **pooled** Neon connection string ready. Use the one whose host contains
   `-pooler`. You can copy it from the Neon console, or from the Vercel project's
   environment variables (`DATABASE_URL`).
2. Make sure you have a working copy of the repository with the backend's Python environment
   set up (see the README, *Run locally*).

## Step 1: Seed the live database

Run this in PowerShell, replacing the placeholder with your pooled connection string:

```powershell
cd G:\pashupehchan\backend
$env:DATABASE_URL = "<your Neon pooled connection string>"
.\.venv\Scripts\python.exe scripts\seed_demo.py
```

- The first run prints `demo data ready. co-op code: DEMOCOOP; demo phones: ...`.
- If it prints `demo data already present`, the accounts already exist. Go to Step 3.
- The schema is created or migrated automatically when the script connects.
- **Don't add `--reset` unless you want to recreate the demo records.** It deletes and
  recreates only the `DEMO` rows, but it does still write to the live database.

Clear the variable afterwards so the string doesn't stay in your session:

```powershell
Remove-Item Env:DATABASE_URL
```

## Step 2: Turn the Judge demo on in Vercel

In the Vercel dashboard, open the **backend** project → **Settings → Environment
Variables**. Check that `PASHU_DEMO_LOGIN_ENABLED` is `true` for Production. If you change
it, redeploy the backend so it takes effect.

## Step 3: Check it works

Open the live app and go to the **Judge demo** tab. Then check each of these:

1. The list shows the five `DEMO` accounts.
2. Sign in as **DEMO Lakshmi Devi (farmer)**. The purple **DEMO MODE** banner shows, and
   only her household is visible.
3. Sign in as **DEMO Co-op admin**. The dashboard shows one household (Harpal's is excluded),
   and the work list shows the example red case assigned to the vet.
4. Sign in as **DEMO Harpal Singh**. Only his household is visible.

You can also check the API directly. The response should list the five accounts:

```powershell
Invoke-RestMethod https://pashupehchan-api.onrender.com/auth/demo/accounts
```

Replace the host with your live Vercel backend URL if it differs from the one in the README.

## If something goes wrong

- **`demo_login_disabled` (404):** Step 2 isn't set, or the backend hasn't been redeployed.
- **Connection or authentication errors:** the connection string is wrong, or it isn't the
  pooled one. Copy it again from Neon. Don't paste it into a chat.
- **The accounts are missing after the seed:** check you ran the script against the live
  database, not the local one. The script prints nothing about which database it uses, so
  confirm `DATABASE_URL` was set in that same PowerShell window.

## Removing the demo account later

Run the same command with `--reset` only to recreate it. To remove it completely, delete the
`DEMO` rows (users, households, the organisation) from the database. Don't delete real data.
Ask before doing this, because it changes the live site.
