# WS2: Health-event and reminder correctness

| | |
| --- | --- |
| Branch | `ws2-events` (stacked on `ws1-auth`) |
| Status | Done. All acceptance tests pass; browser walk-through done |

## Behaviour implemented

**Strict event schema** (`EventCreate`, `extra="forbid"`):
- `type` must be one of `vaccination | deworming | illness | breeding | note | triage`.
  `triage` is kept until WS5 moves triage into cases.
- `vaccine` must be one of `fmd | hs | bq`. It is a top-level field, allowed only on vaccinations.
- Rejected with 422:
  - unknown types or vaccine keys;
  - the legacy `type: "fmd"` form;
  - `payload.vaccine` smuggling;
  - future dates;
  - dates more than 3 years ago.

**Vaccine-specific reminders** (`backend/app/reminders/engine.py`):
- A vaccination with **no vaccine** ("Not sure") is saved as a record and **changes no reminder**.
  This fixes the P0 bug.
- An FMD, HS or BQ vaccination completes **only** that vaccine's reminder, and schedules
  the next one from the **event date**.
- Deworming completes only `deworm`.
- Species rules come from the server: BQ on a buffalo returns `422 vaccine_not_applicable`.
- The schedule reports `vet_review_status: pending` through `GET /reminder-rules`. It is
  the default schedule and has **not** been reviewed by a veterinarian.

**Transactions:**
- The event, its reminder changes and the audit row commit together. Any exception
  rolls everything back.
- Animal creation and schedule seeding share one transaction.
- `GET /households/{id}/reminders` is now a pure read. It used to seed and commit lazily.

**Idempotency:**
- `client_id` is a client-generated id with a unique constraint.
- A retry returns the original event with `Idempotent-Replay: true` and changes nothing.
- A concurrent duplicate that loses the insert race also gets the original back.
- Reusing an id for a different event returns `409`.
- Manual "done" on an already-completed reminder is a safe no-op.

**Traceability:**
- Reminders record `completed_on`, `completed_by_event_id` or `completed_by_user_id`,
  `completion_source` (event or manual), and `source_event_id` (which event created them).
- `EventOut.reminder_changes` lists what each event completed and created.
- Manual completion takes `done_on` and is audited (`reminder.complete_manual`).

**Frontend** (`VoiceLogScreen`):
- After "Vaccination", the farmer must choose the vaccine. The choices are filtered by
  species, plus **"Not sure — save as a general note"**.
- A **check-before-saving** step shows the animal, the event, the vaccine and the exact
  date. When the vaccine is "Not sure", it states that no reminder will change.
- One `client_id` per form makes retries idempotent.
- A deworming event type was added.
- **Passbook:** vaccinations show the vaccine, plus "✓ Completed: FMD vaccine · next due 2027-05-29".
- **Reminder rows:** show "Saving…" until the server confirms, and never mark done early.
  Failures show a toast.

## API and database changes

- **Migration `0003_events`:**
  - adds `events.client_id` (unique) and `events.created_by_user_id`;
  - adds `reminders.source_event_id`, `completed_at`, `completed_on`, `completed_by_event_id`,
    `completed_by_user_id` and `completion_source`;
  - all constraints are named, so SQLite batch mode works.
- **Data migration:**
  - legacy event types `fmd`, `hs` and `bq` become `vaccination` with `payload.vaccine`;
  - `deworm` becomes `deworming`;
  - animals missing schedule items are backfilled. This replaces the old lazy seeding on GET.
- **API changes:**
  - `POST /events` adds `vaccine` and `client_id`, and returns `reminder_changes`;
  - `GET /animals/{id}/events` returns `vaccine` and `reminder_changes`;
  - `GET /households/{id}/reminders?include_done=true` was added;
  - `POST /reminders/{id}/done` accepts `{done_on}`;
  - `GET /reminder-rules` was added.

## Tests

`python -m pytest -q`: **54 passed**. The new suite is `tests/test_events_reminders.py`,
plus a migration data test.

| Acceptance criterion | Test |
| --- | --- |
| A generic vaccination doesn't alter FMD/HS/BQ reminders | `test_generic_vaccination_changes_no_reminder` |
| FMD/HS/BQ events update only their own reminder, dated from the event | `test_named_vaccine_updates_only_its_reminder[fmd/hs/bq]`, `test_deworming_event_updates_deworm_only` |
| Inapplicable or unknown vaccines are blocked | `test_inapplicable_and_unknown_vaccines_are_rejected` |
| Duplicate requests create no duplicate events or reminders | `test_duplicate_submission_is_idempotent`, manual-done retry in `test_manual_completion_is_audited_dated_and_retry_safe` |
| A failed transaction leaves no misleading partial state | `test_failed_transaction_leaves_no_partial_state` (injected crash *after* reminders changed: nothing persists) |
| The farmer can see which event changed a reminder | traceability assertions in `test_named_vaccine_updates_only_its_reminder` |
| Legacy data is normalised and schedules are backfilled | `test_0003_normalises_legacy_events_and_backfills_schedules` |

`npm run build`: PASS.

## Browser walk-through (demo farmer, DEMO Gauri)

1. **Before:** FMD overdue (2026-11-17), deworming due 12-13, HS 12-29, BQ 2027-01-13.
2. Log → Vaccination → **Not sure** → check screen ("will not change any vaccine reminder")
   → save. Every reminder is unchanged, and FMD is **still overdue**.
3. Log → Vaccination → **FMD** → save. **Only** FMD moves, to 2027-05-29. The passbook shows
   "Vaccination · FMD vaccine — ✓ Completed: FMD vaccine · next due 2027-05-29".

## Known gaps and dependencies

- **Vet review (external dependency):** the schedule's intervals, first-dose lead times
  and species applicability still need a veterinarian.
- **Duplicated species list:** the frontend vaccine list per species mirrors the server.
  The server is authoritative and rejects mismatches.
- **No reminder overrides:** a manual *override* of a due date (moving it, as opposed to
  completing it) is not implemented. Only completion is.
- **Voice parsing unchanged here:** the parser still pre-selects only the event type.
  Extracting the vaccine name from speech, with confirmation, is WS4.
