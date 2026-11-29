# External reviews and dependencies

These need people outside the development team. Their status is recorded honestly; **none
has been completed**. No endorsement, partnership or user-validation claim may be made until
the matching row says "completed", with evidence.

| Dependency | Needed for | Owner (outside dev) | Status | Evidence / next step |
| --- | --- | --- | --- | --- |
| Veterinary review of triage rules (`backend/app/triage/rules_v1.json`) | Field use of the urgency rules and clarifying questions | A qualified veterinarian | **Pending, not obtained** | Review each symptom's severity, the escalations and the follow-up days; record the reviewer, date and changes, and set `vet_review: approved` |
| Veterinary review of the vaccination schedule (`backend/app/reminders/engine.py`) | Reminder intervals, first-dose lead times, species rules | A qualified veterinarian | **Pending, not obtained** | Same; then set `VET_REVIEW_STATUS = "approved"` |
| Native-speaker review of UI translations (8 languages) | "Available in 9 languages" beyond a first pass | Native speakers | **Pending, not obtained** | Review `frontend/src/i18n/`; the completeness test guards coverage |
| Native-speaker voice testing on devices | Any claim that voice works in a language | Native speakers + an Android phone | **Pending, not obtained** | Follow `docs/voice-test-phrases.md`; update `docs/voice-capability-matrix.md` |
| Owner consent for real-animal nose images | Any identification accuracy figure | Animal owners | **Pending, not obtained** | Follow `docs/noseprint-data-protocol.md` |
| Render dashboard access | Production DB backup/restore, expiry check, deploys | Repository owner | **Pending** | Runbooks in `docs/database.md` and `docs/deployment.md` |
| Farmer / co-op discovery, pricing, partnerships | Business model and market validation | Business/product owner | **Out of scope for development** | Not owned by this plan |
