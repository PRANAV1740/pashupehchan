# Voice capability matrix (evidence-based)

A cell changes only with evidence. The code mirror is `frontend/src/voice/capability.ts`, and
the app shows "voice not yet tested in this language" until **speech input** and
**end-to-end** have device evidence.

**Status levels:**
- **untested:** no evidence.
- **unit-tested:** automated fixtures pass in CI (`npm test`).
- **device-tested:** someone spoke into a real phone and recorded the result.
- **native-reviewed:** a native speaker reviewed the wording or phrases.

| Language | UI strings | Speech input (browser/phone) | Transcription quality | Event extraction | End-to-end (speak → check → saved) |
| --- | --- | --- | --- | --- | --- |
| English | unit-tested (complete) | untested | untested | unit-tested | untested |
| Hindi | unit-tested (complete) · native review **pending** | untested | untested | unit-tested (incl. "kal" ambiguity, code-switching) | untested |
| Marathi | unit-tested · review pending | untested | untested | unit-tested | untested |
| Gujarati | unit-tested · review pending | untested | untested | unit-tested | untested |
| Punjabi | unit-tested · review pending | untested | untested | unit-tested (incl. "kallh" ambiguity) | untested |
| Bengali | unit-tested · review pending | untested | untested | unit-tested | untested |
| Tamil | unit-tested · review pending | untested | untested | unit-tested | untested |
| Telugu | unit-tested · review pending | untested | untested | unit-tested | untested |
| Kannada | unit-tested · review pending | untested | untested | unit-tested | untested |

**What each "unit-tested" means:**
- **UI strings:** `src/i18n/completeness.test.ts` checks that every English key exists in
  all 9 languages, with matching placeholders.
- **Event extraction:** `src/voice/extract.test.ts` has 33 fixtures. They cover negation,
  named vaccines, dates (today, yesterday, day before, N days ago, ambiguous), uncertainty,
  multiple events and code-switching. The fixtures were written without native review, so
  they test the *logic*, not real-world phrasing.

**What is NOT claimed:**
- Web Speech support in any Indian language on any particular phone. A BCP-47 tag
  (`hi-IN`, `kn-IN`, …) is only a request.
- Robustness to dialects, background noise or overlapping speakers.

**Safeguards that hold whatever the speech quality:**
- Tap-only logging always works.
- The transcript is shown and editable.
- Extracted fields are shown with clarification prompts.
- Nothing is saved without the check screen.

## How to move a cell forward

1. A native speaker reads the phrases in `docs/voice-test-phrases.md` into a mid-range
   Android phone, in Chrome, in a quiet place and a noisy place.
2. Record for each phrase: the transcript returned, whether the check screen showed the
   right event/vaccine/date, and whether the event saved correctly.
3. Update the table and `capability.ts` with the device, date and pass rate. Add any
   corrected phrasings to `src/voice/lexicon.ts` and as fixtures.
