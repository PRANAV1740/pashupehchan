# WS7: Cooperative/MSME product functionality

| | |
| --- | --- |
| Branch | `ws7-coop` (stacked on `ws6-offline`) |
| Scope | Technical product workstream only. Pricing, customer discovery and sales are out of scope (owned by the business/product owner) |
| Status | Done. Tests pass; browser walk-through done as the demo co-op admin |

## Behaviour implemented

This builds on WS1's organisations, membership roles, consent, assignments and audit.

**Organisation-scoped queries only.** The old global `/coop/summary` was retired in WS1. Every
organisation view filters to:
- the caller's organisation;
- households with **active consent** for it;
- each household's **consented scopes**: animals, reminders or cases (see the table below);
- for **field workers and vets, only their assigned households**.

| Data | Shown only if the household consented to |
| --- | --- |
| Animal counts | `animals` |
| Vaccination coverage and overdue items | `reminders` |
| Open cases and urgent alerts | `cases`, *and* the family approved sharing that specific case (WS5) |

**Endpoints:**
- `GET /orgs/{id}/summary?village=` (extended): totals for households, animals, coverage,
  overdue items, **open cases**, **overdue follow-ups** and urgent cases, plus a per-village table.
- `GET /orgs/{id}/roster?village=` (new): consented households with their scopes, consent
  expiry, animal count (only with `animals` scope) and assigned staff. Audited.
- `GET /orgs/{id}/worklist?village=` (new): overdue vaccinations and deworming (from the real
  reminder records), open shared cases, and overdue follow-ups. Audited.
- `GET /orgs/{id}/export.csv?kind=animals|overdue|cases` (new):
  - **admin-only**;
  - **only the listed fields**, with no phone numbers, ear tags, notes or images;
  - every export is audited with its row count;
  - demo exports carry `DEMO` in the filename.

**Dashboard UI** (`OrgDashboard`):
- Tabs: **Overview** (stat tiles and village table), **Work list** (open cases → tap opens
  the shared case; overdue vaccinations with days overdue; late follow-ups flagged),
  **Households** (roster; admins can assign a field worker or vet), and **Export** (admin only).
- A village filter appears when there is more than one village.
- A demo banner shows for demo organisations.

**Navigation:**
- An "{org} dashboard" button appears on Home for anyone in an organisation.
- An "Open dashboard" entry appears in the account sheet.
- Staff with no household of their own land on the dashboard.
- Shared cases open in the normal case screen, with the staff's permissions.

**Small fixes found during testing:**
- Org staff no longer see "Sick animal — get help", because creating a case is for household
  members only, which the server always enforced.
- The village filter now also applies to case counts.

## Tests

`python -m pytest -q`: **83 passed.** The new suite is `tests/test_org_dashboard.py`, with 6 tests.

| Acceptance criterion | Test |
| --- | --- |
| An authorised org user completes a meaningful operational task | worklist (overdue vaccination and overdue follow-up surface the right animal and case), assignment from the roster, export |
| Unconsented households and other organisations' records stay inaccessible | `test_counts_reconcile…` (C never shared, so it is absent), `test_other_org_and_unconsented_data_stay_invisible`, scope-limited household B (animals only, so its overdue reminder is hidden) |
| Dashboard counts reconcile with the underlying permitted records | `test_counts_reconcile_with_permitted_records` (summary = roster sum = worklist length) |
| Export permissions and audit trail work | `test_export_is_admin_only_permitted_fields_and_audited` (field worker gets 403; CSV columns fixed; no phone or "+91"; 2 audit rows by the admin) |
| Field workers see only assigned households | `test_field_worker_sees_only_assigned_households` |
| Village filtering | `test_village_filter` |
| Demo data is clearly labelled | demo banner on the dashboard plus `DEMO` export filenames; the WS1 demo isolation tests |

Frontend: `npm test`, 51 passed (translation completeness covers all new strings); `npm run build` passes.

## Browser walk-through (demo co-op admin)

1. Home shows the consented household as *view only*, plus a **"DEMO Shree Krishna Dairy
   Co-op dashboard"** button. "Get help" is hidden.
2. **Overview:** demo banner; 1 household sharing (Harpal, who didn't share, is excluded),
   3 animals, 100% coverage, and 0 overdue items, open cases and follow-ups; village table.
3. **Households:** "DEMO Lakshmi's household · DEMO Rampur". Shared: animals, health cases,
   health records, vaccination reminders. Assigned: the DEMO field worker and the DEMO vet.
   An assign selector is offered.
4. **Export:** an explanation and three buttons. The content was checked through the API
   rather than downloading a file: header plus the 3 Lakshmi animals, permitted columns only.

## Known gaps

- **No staff management UI:** creating organisations and adding staff by phone exist as APIs
  (WS1); the dashboard UI covers assignment only. Demo organisations are seeded.
- **No unassign button:** ending an assignment exists as an API (`/assignments/{id}/end`) but
  has no UI button yet.
- **Coverage is "no overdue items":** "Coverage" means animals with no overdue schedule item.
  It is not a verified vaccination rate, so the vet-reviewed schedule caveat (WS2) applies.
