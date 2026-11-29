# WS4: Nine-language voice event capture

| | |
| --- | --- |
| Branch | `ws4-voice` (stacked on `ws3-noseprint`) |
| Status | Done for the code and the automated evidence. **Device and native-speaker testing are pending** (external) |

## Behaviour implemented

- **Structured extraction** (`frontend/src/voice/extract.ts` with `lexicon.ts`). It returns:
  - the event type and any candidates;
  - a named vaccine;
  - the date: today, yesterday, day before, N days ago, or **ambiguous**;
  - negated mentions and uncertainty;
  - the clarifications still needed.
- **Negation never becomes an event.**
  - The scope stops at clause boundaries in all 9 languages, so "no fever, but…" and
    "not eating and limping" are handled correctly.
  - Words that *contain* a negation ("not eating", "खा नहीं") are symptoms, not denials.
- **Ambiguity asks; it never guesses.**
  - Hindi/Punjabi "कल / ਕੱਲ੍ਹ" means both yesterday and tomorrow. With a past-tense
    marker it resolves to yesterday; otherwise the app asks.
  - Several different events → "tap the one to save".
  - A vaccination with no named vaccine → "which vaccine?".
  - An unsure tone ("शायद", "maybe") → "please check".
- **Code-switching:** English and romanised-Hindi words are always checked too, for
  example "आज FMD का टीका लगा" or "aaj teeka laga".
- **The speech adapter is replaceable** (`voice/speechAdapter.ts`). Web Speech is the
  current implementation. It handles language tags, errors and abort, and **keeps no raw
  audio**.
- **Honest capability labelling.**
  - `voice/capability.ts` and `docs/voice-capability-matrix.md` hold separate statuses for
    UI, speech input, transcription, extraction and end-to-end.
  - In every language without device evidence (currently all 9), the app shows *"Voice in
    this language is not yet tested on phones — check what was understood, or just tap the
    buttons."*
- **VoiceLogScreen:**
  - the mic is optional, and the transcript is **editable**; editing re-runs extraction;
  - extracted fields pre-fill the type/vaccine/date controls, and vaccine chips are marked
    "heard";
  - clarification cards appear when needed;
  - any past date can be chosen (no future dates, up to 3 years back);
  - the existing **check-before-save** step and idempotent `client_id` remain;
  - **icon/tap logging always works, without speech.**
- **Translation completeness is now enforced.** `src/i18n/completeness.test.ts` fails if
  any UI key is missing in any of the 9 languages, or if its placeholders differ.
- The old keyword parser `voiceParse.ts` is removed; `extract.ts` replaces it.

## Tests

`npm test` (vitest, added to CI): **42 passed.**
- `src/voice/extract.test.ts` has **33 phrase fixtures** across all 9 languages:
  - negation in each language;
  - named vaccines (FMD/HS);
  - today, yesterday, N-days-ago and ambiguous "kal";
  - uncertainty, multiple events and code-switching;
  - no false positives inside other words.
- `src/i18n/completeness.test.ts`: all 8 non-English languages have every key, and the
  placeholders match.

`npm run build`: PASS. Backend: no change, 77 passed.

## Acceptance criteria

| Criterion | Evidence |
| --- | --- |
| UI available in all nine languages | `completeness.test.ts` (no missing keys) |
| Speech capability labelled by actual evidence | the matrix plus the in-app "not yet tested" note; every speech cell is **untested** |
| Failed speech doesn't block manual logging | tap controls are independent of speech; "not supported" and "mic blocked" states keep them |
| Negated or uncertain statements aren't silently saved | negation fixtures in all 9 languages; uncertain → notice on edit and check screens |
| Users can correct the transcript and fields | editable transcript plus editable type/vaccine/date before the check step |
| Saved events link to the right animal and date | per-animal screen; `occurred_on` from the chosen date; WS2 server checks (no future dates) |

## Browser walk-through (Hindi UI, demo farmer, DEMO Gauri)

I typed «कल गलघोटू का टीका, बुखार नहीं है» into the transcript box, which is the same path
speech text takes.
- The app showed the "not yet tested in this language" note.
- It said *"You said 'no' to: illness — it will not be saved"*.
- It asked *"Did you mean yesterday (बीता कल)? Only things that already happened can be saved"*.
- Vaccination was pre-selected, with HS marked as "heard".

## Dependencies and known gaps

- **Native speakers** must review and extend the word lists using
  `docs/voice-test-phrases.md`. The lists are a small first pass.
- **Device testing** of Web Speech in each language on a representative Android phone is
  still **untested**.
- **Matching is by substring:** some very short negation words (for example Bengali "না")
  could over-match. The fixtures cover common cases, and the check screen is the backstop.
- Symptom extraction for **health cases** (WS5) uses the server-side suggestion lexicon,
  which is smaller (English and Hindi). Unifying the two is a follow-up.
