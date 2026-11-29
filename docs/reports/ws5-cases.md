# WS5: Agentic livestock health-case workflow

| | |
| --- | --- |
| Branch | `ws5-cases` (stacked on `ws2-events`) |
| Agent type | **Rules only, no LLM** (your decision). The deterministic planner is the only path, so it is also the "no model available" fallback |
| Status | Done. All acceptance tests pass; browser walk-through done with both farmer and field-worker roles |

## What was built

**Persistent case + timeline** (`cases`, `case_events`, migration `0004_cases`):
- A case keeps three kinds of information separate:
  - **farmer-reported facts:** confirmed symptoms, the farmer's own words, their answers;
  - **extracted fields:** symptom *suggestions* from the farmer's words, never used until they confirm;
  - **a generated summary:** a template built only from record fields, each line citing its source.
- It also stores:
  - identity method and confirmation;
  - triage level, rule version and reasons;
  - the sharing decision (by whom, when, and to which org);
  - assignee, delivery status, external-notice status and attempts;
  - follow-up and outcome;
  - an idempotency key and an optimistic-lock version.
- Every step is appended to `case_events`: state changes, tool calls (with input and output),
  questions and answers, approvals, delivery attempts and errors.

**State machine** (`app/cases/state.py`):
- Main path: `reported → awaiting_confirmation → context_retrieved → awaiting_clarification → triaged → awaiting_approval → assigned → in_progress → follow_up_due → resolved`.
- Other states: `routing_failed`, `not_shared` and `cancelled`.
- Each transition lists the roles allowed to make it (`agent`, `member` or `staff`).
- Any other transition gets **409**, and arbitrary status strings are rejected.

**Agent** (`app/agent/`):
- **`tools.py`** holds 9 narrow tools: `lookup_animal`, `get_event_history`, `get_reminders`,
  `ask_clarification`, `evaluate_triage`, `prepare_case_summary`, `check_consent`,
  `request_assignment` and `create_follow_up`.
  - **Every tool re-checks the acting user's permission itself**, using the same
    `authorize_household` as the API.
- **`planner.py`** is a pure, deterministic policy: from (state + stored facts) to the next
  step. It **stops whenever a person must act**: confirm identity, answer, approve or decline
  sharing, retry routing, record the outcome.
- **`runner.py`:**
  - executes steps and **commits after every step**, so a case resumes after a reload or restart;
  - records failures on the timeline and in `last_error`;
  - `/cases/{id}/resume` re-runs from the stored state without repeating completed steps;
  - retries are bounded at 3 delivery attempts;
  - there is a step limit.

**Triage stays outside the agent** (`app/triage/rules_v1.json`):
- Version `triage-v1`, `vet_review: pending`.
- Red/amber/green comes from the worst sign, plus explicit escalations; for example,
  "not drinking" escalates to red.
- The agent can only call `evaluate_triage`; no API or tool can set a level.
- **When a red flag is reported, no clarifying questions are asked first** (answers could only
  raise urgency), so urgent help is never delayed.
- A **byte-identical copy** at `frontend/src/triage/rules_v1.json` lets the app show the
  "call 1962 now" block **immediately**, even offline. A test enforces the parity.

**Consent and approval:**
- `check_consent` lists only organisations with active consent that includes `cases`.
- Nothing is routed until the family taps **"Yes, send it"**.
- Declining keeps the case private: the organisation cannot read it, and it appears in no
  queue or dashboard.
- Staff only ever see cases shared with *their* organisation.

**Truthful routing** (`app/cases/routing.py`):
- **In-app queue: a real action.** The case appears in the organisation's queue and is
  assigned to the vet or field worker already assigned to that household. The vet is
  preferred for red cases, the field worker otherwise.
- **SMS/phone: simulated.** `external_notice = "simulated"`, and the UI says *"simulated in
  this prototype — not actually sent"*. Nothing is ever reported as sent.
- **Failure drill** (demo sessions only): the first attempt fails. The UI shows `routing_failed`,
  "attempt 1 of 3" and *Try again*. The retry succeeds without creating a duplicate case.

**Frontend:**
- **`CaseReportScreen`** (replaces `TriageScreen`):
  - symptom chips, plus optional free text with "Suggest signs from my words". Suggestions
    show separately, need a tap to add, and "no …" is detected as negation;
  - an urgent block for red flags *before* sending;
  - an idempotent submit.
- **`CaseScreen`:**
  - status, and how the animal was identified;
  - the step that needs you now (confirm, answers, sharing approval, retry, outcome);
  - the triage result with its reasons and rule version;
  - delivery status, assignee and the simulated-SMS label;
  - follow-up, and the generated summary (labelled "not a diagnosis");
  - the **full timeline, labelled by source:** 👤 farmer, 🔎 suggested, 🤖 agent tool, ⚙️ status, 🤝 sharing.
- **Animal screen:** lists the animal's cases.
- **Resuming:** the case id is kept in `#case=…`, so a reload resumes the case.
- **Org case queue:** `GET /orgs/{id}/cases` is permission-filtered, with admins seeing all
  shared cases and staff only their assigned ones. The dashboard UI comes in WS7.
- The co-op dashboard's alerts now come from open red/amber cases the family shared with
  that organisation, not from raw triage events.
- All new strings are in 9 languages (first pass).

## API

`POST /cases/extract`, `POST /cases`, `GET /cases/{id}`, `GET /animals/{id}/cases`,
`POST /cases/{id}/confirm-identity`, `.../answers`, `.../share`, `.../retry-routing`,
`.../resume`, `.../status`, `.../outcome`, `.../cancel`, and `GET /orgs/{id}/cases`.
Mutations accept `expected_version` and return 409 `stale_version` on a conflict.

## Tests

`python -m pytest -q`: **67 passed.** The new suite is `tests/test_cases.py`, with 14 tests.

| Acceptance item | Test |
| --- | --- |
| Identify/select → report → confirm → permitted history → clarification → deterministic triage → approve → assign → outcome | `test_full_journey_with_approval_assignment_and_outcome` |
| Approve **or decline** sharing; nothing leaves without approval | same test (org gets 403 before approval), `test_declined_sharing_keeps_case_private`, `test_without_consent_no_approval_is_requested` |
| Truthful success/failure; retry without duplication | `test_failed_routing_then_retry_without_duplicates` (double-tapped retry → 1 case, 2 attempts), `test_failure_drill_is_demo_only` |
| Survives reload; recovers from failure | `test_full_journey…` (reload returns the same state/version), `test_agent_error_is_visible_and_resumable` (an injected tool error is visible, then `resume` completes without repeating steps) |
| Idempotent case creation | `test_create_is_idempotent` |
| Permission checks inside **every** tool | `test_every_tool_checks_permission_itself` (all 9 tools refuse a stranger) |
| Invalid transitions / no triage override | `test_wrong_animal_cancels_and_invalid_transitions_are_refused` |
| Org and household isolation | `test_other_households_and_orgs_cannot_reach_a_case` |
| Rules are deterministic; the frontend copy equals the backend | `test_triage_engine_is_deterministic_and_rule_based`, `test_frontend_and_backend_triage_rules_are_identical` |
| Negation in suggestions ("no bleeding", "खून नहीं") | `test_symptom_suggestions_respect_negation` |

## Browser walk-through

Demo farmer, then demo field worker, on DEMO Kali:

1. Tap *Eating less* and type "she has loose dung and less milk, no bleeding". The app
   suggests *Loose dung* and *Less milk*, and notes "You said no to: Bleeding".
2. Turn on the demo failure drill and send. The agent looks up the animal and **stops**:
   "Is this DEMO Kali?" → Yes.
3. The agent reads the health records and reminders and asks 2 questions. **Reload the
   page:** the case resumes at the same questions. Answer "More than 2 days" and "Less".
4. **Amber**, "See a paravet today". Why: eating less · signs for more than 2 days. The rules
   are labelled *not yet reviewed by a veterinarian*. A call-1962 button is shown.
5. "Send this case to DEMO Shree Krishna Dairy Co-op?" → Yes. **"Could not send the case
   (attempt 1 of 3)"** → *Try sending again*. The case is in the co-op's queue and assigned
   to the DEMO field worker. *SMS / phone alert: simulated — not actually sent.* A follow-up
   is set for tomorrow.
6. The timeline shows every 👤 / 🔎 / 🤖 / ⚙️ / 🤝 step in order, including the failed attempt and the retry.
7. **As the DEMO field worker:** the same case opens (shared and assigned) → *Being handled* →
   outcome *Better* → **Closed: Better**.

## Known gaps and dependencies

- **Vet sign-off needed:** the triage rules and clarifying questions (`vet_review: pending`)
  must be reviewed by a veterinarian.
- **No real SMS / phone / 1962 integration:** it is labelled simulated by design. The helpline
  button uses the phone's own `tel:` dialler.
- **Small suggestion vocabulary:** the free-text suggestion lexicon covers English and some
  Hindi only. It never feeds triage directly, and the farmer confirms every suggestion.
  Broader language work is in WS4.
- **Summary language:** the summary is generated in English (it is for the vet). The UI
  around it is localised.
- **Org queue UI:** the case queue has an API but no dashboard UI until WS7.
