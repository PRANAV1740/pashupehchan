# WS1: Authentication, household ownership and consent

| | |
| --- | --- |
| Branch | `ws1-auth` (stacked on `ws0-baseline`) |
| Status | Done. All WS1 acceptance tests pass; browser walk-through done |

## Behaviour implemented

**Sign-in has two clearly separated sections:**
- **Real: phone + PIN.**
  - Indian mobile numbers are normalised to `+91…`.
  - PINs are 4–6 digits. Trivial PINs such as 1234 or 0000 are refused.
  - PINs are hashed with stdlib PBKDF2-SHA256 at 310k iterations, with a per-user salt.
  - 5 wrong PINs lock the account for 15 minutes. Failures and locks are audited.
- **Judge demo: simulated OTP.**
  - The tab lists the seeded demo accounts. The server returns a one-time code in the
    response, labelled `simulated: true`; no SMS exists.
  - The code is single-use, expires after 5 minutes and allows 5 attempts.
  - It can be switched off with `PASHU_DEMO_LOGIN_ENABLED=false`.
  - A purple **DEMO MODE** banner stays on screen for the whole session.

**Sessions:**
- Opaque 256-bit bearer tokens. Only the SHA-256 hash is stored.
- Real sessions last 30 days; demo sessions last 12 hours.
- Sessions are revocable: logout revokes one session only.

**Roles:**
- Household: `owner` and `member`.
- Organisation: `admin`, `field_worker` and `vet`.

**Access rules** live in one module, `backend/app/auth/access.py`:
- **Household members:** full access to their household.
- **Org staff:** access only under an active, unexpired, unrevoked **consent** for their
  organisation, and only within the consented scopes (`animals`, `events`, `reminders`, `cases`).
  - **Admins** see all of their org's consented households.
  - **Field workers and vets** see only households they are **assigned** to. They may
    write `events` and `cases` when those scopes are consented.
- **Demo isolation:** demo sessions only reach `is_demo` records, and real sessions never
  reach them. Demo data cannot be shared with a real organisation.
- **Status codes:** 401 = not signed in or session expired; 403 = signed in but not
  allowed; 404 = the record does not exist.

**Consent:**
- The owner shares by entering the co-op's code. The co-op's name is shown before
  anything is shared.
- The owner chooses the scopes and a duration (30/90/180/365 days), and can revoke at any time.
- Revoking blocks access immediately and ends that organisation's staff assignments for
  the household.
- A new grant supersedes the previous one.

**Removed exposures:**
- `GET /households` no longer lists every household.
- The public `/coop` page and `/coop/summary` now return **410**.
- The unauthenticated `/media` image mount is gone.
- The co-op summary is now `GET /orgs/{id}/summary`, scoped by consent and assignment.

**Audit log** (`audit_log` table):
- Records register, login, failed login, logout, demo login, household/animal creation,
  enrolment, events and reminder completion.
- Records consent grant/supersede/revoke, org creation, member changes, assignments and
  summary reads.
- Records every read or write of family data by **org staff**.
- `audit()` refuses to store PIN, OTP or token fields.

**Frontend:**
- `SignInScreen` has *Sign in*, *New account* and *Judge demo* tabs.
- `App.tsx` no longer picks `households[0]`. The session is bound to the user's own
  household, or the last one they opened if they still have access.
- The account sheet switches only between authorised households, shows roles and org
  codes, and offers sign out.
- `ConsentScreen` handles granting, reviewing and revoking access.
- An expired session returns to sign-in with a notice. A 403 shows "You don't have
  access" with no record data.
- **Org staff:**
  - the app labels the household as shared by the family;
  - the enrol button is hidden;
  - reminder "done" buttons are hidden without `reminders` write access;
  - voice logging is shown only with `events` write access.
- All new strings are in 9 languages. The non-English ones are a first pass, pending native review.

**Demo dataset** (`scripts/seed_demo.py --reset`; `app/demo_seed.py`):
- A demo co-op with code `DEMOCOOP`, plus a demo admin, field worker and vet.
- Lakshmi, who shares with the co-op and is assigned to the field worker and vet.
- Harpal, who does not share.
- Three animals, with one FMD vaccination overdue.
- Every name is prefixed "DEMO" and every phone number is a non-existent `+91 00000 0000x`.
  A reset deletes demo rows only.

## API and database changes

- **Migration `0002_auth`** adds:
  - the tables `users`, `auth_sessions`, `demo_otps`, `household_members`, `organisations`,
    `org_members`, `assignments`, `consents` and `audit_log`;
  - the column `households.is_demo` (default false).
- **New endpoints:**
  - `/auth/register`, `/auth/login` and `/auth/logout`;
  - `/auth/demo/accounts`, `/auth/demo/request-otp` and `/auth/demo/verify`;
  - `/me`;
  - `/orgs/lookup`;
  - `/households/{id}/consents` (GET and POST) and `/consents/{id}/revoke`;
  - `/orgs` (POST), `/orgs/{id}`, `/orgs/{id}/members`, `/orgs/{id}/households`,
    `/orgs/{id}/assignments` (plus `/end`) and `/orgs/{id}/summary`.
- **Changed:** every household, animal, identify, event and reminder route now requires
  a bearer token and an access check.
- **Migration note:** existing production households have **no owner** after this migration,
  so they are inaccessible. They are not auto-claimed. An operator who has verified the
  family attaches an owner with `scripts/assign_owner.py --household-id … --phone … --operator …`,
  and the action is audited.
- Deploy `PASHU_CORS_ORIGINS` set to the Vercel origin. Bearer tokens work with `*`, but
  locking it down is recommended.

## Tests

`cd backend && python -m pytest -q`: **41 passed.** The new suites are
`tests/test_auth.py`, `tests/test_access_control.py` and `tests/test_demo_seed.py`.

| Acceptance criterion | Test |
| --- | --- |
| Anonymous users cannot list households or reach animal records | `test_anonymous_gets_401` (9 routes), `test_anonymous_cannot_create_or_upload` |
| Household A can't reach B's animals, noseprints, events or reminders by changing IDs | `test_household_a_cannot_reach_household_b_by_changing_ids` (12 routes, including identify, enrol and reminder completion) |
| Field workers and vets see only assigned or shared records | `test_field_worker_sees_only_assigned_households`, `test_assignment_requires_consent` |
| A co-op sees nothing before valid consent | `test_coop_sees_nothing_before_consent_and_loses_access_on_revoke` |
| Revoking consent blocks later access | same test, plus `test_consent_scope_is_enforced` |
| One org cannot reach another org's records | `test_one_org_cannot_access_another_orgs_records` |
| Sensitive access and sharing are auditable | `test_sensitive_actions_are_audited` |
| Existing authorised farmer journeys still work | `test_api_e2e.py`, `test_reminders.py` (now signed in) |
| Demo and real worlds are isolated | `test_demo_and_real_worlds_are_isolated`, `test_seeded_roles` |
| PIN policy, lockout, single-use demo OTP, session revocation | `test_auth.py` |
| Pre-auth households are not reachable | `test_legacy_household_without_owner_is_inaccessible` |

`npm run build`: PASS.

## Browser walk-through

Local `uvicorn` + `vite`, phone-sized viewport:

1. First run shows the language picker, then the sign-in tabs.
2. **New account** with PIN `1234` is refused with "This PIN is too easy to guess."
   A valid PIN creates the account and opens the user's own empty household.
3. Account sheet → **Share records with a co-op** → code `DEMOCOOP` → "No co-op found
   with this code." A real household cannot see a demo organisation.
4. **Sign out**, then the Judge demo tab:
   - the simulated-sign-in notice and the 5 demo accounts are listed;
   - picking "DEMO Field worker" shows the simulated code;
   - entering the code opens the app with the purple DEMO banner.
5. The demo field worker sees only *DEMO Lakshmi's household* (shared and assigned), not
   Harpal's (not shared). The note shows the household is shared by the family via the
   co-op, and there is no enrol button.

Screenshots were viewed in the browser pane. Image files are not saved in the repo.

## Known gaps and dependencies

- **No SMS provider:** the real path is PIN-based. OTP exists only as the labelled simulation.
- **Phone enumeration:** registration returns `409 phone_taken`, which reveals that a number
  is registered. This is acceptable for the prototype; a production flow should verify the
  phone by OTP first.
- **No PIN reset:** there is no "forgot PIN" flow. Recovery needs an operator, as with
  `assign_owner.py`.
- **No household member invites:** adding a second household member (e.g. a family member's
  phone) is supported by the model, but has no UI or endpoint yet.
- **Org admin UI arrives in WS7.** The organisation dashboard UI (org admin creating orgs,
  adding staff and assigning households) is WS7. The APIs exist and are tested now.
- **Token storage:** the token is in `localStorage`, which is readable by any script on
  the origin (XSS risk). An httpOnly cookie was not used because the frontend and API are
  on different sites. This is documented as a prototype trade-off.
