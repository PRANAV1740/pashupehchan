# Demo script (judges): one connected journey

Everything below runs on the **labelled demo data**. Use the *Judge demo* tab: the sign-in
code is shown on screen, and no SMS is sent.

## Reset before each demo

```bash
cd backend
python scripts/seed_demo.py --reset      # deletes and re-creates DEMO records only
```

The seed creates:
- **Organisation:** "DEMO Shree Krishna Dairy Co-op" (code `DEMOCOOP`).
- **Farmers:** Lakshmi, who shares with the co-op, and Harpal, who does not.
- **Co-op staff:** an admin, a field worker and a vet.
- **Lakshmi's animals:** DEMO Gauri (FMD overdue) and DEMO Kali (one **example red case**,
  already sent to the co-op and assigned to the vet).
- **Harpal's animal:** DEMO Rani.

## The journey (about 10 minutes)

| # | Step | Who / where | What to point out |
| --- | --- | --- | --- |
| 1 | Sign in | Judge demo → *DEMO Lakshmi* → shown code | Purple **DEMO MODE** banner; only her own household |
| 2 | Enrol an animal (5 nose photos) | Add a new animal | Photo tips and progress; unclear photos explained; duplicate check |
| 3 | Identify from a new nose photo | Identify | "Similarity score (not a probability)"; **always asks to confirm** |
| 4 | Safe rejection | Identify with a blurry or dark photo | Plain-language reason and retake tips; never creates an animal |
| 5–8 | Log by voice: "Gauri ko aaj FMD ka teeka laga" (Hindi UI) | Gauri → Log by voice | Editable transcript; extracted *vaccination · FMD · today*; check screen; passbook shows "✓ Completed: FMD vaccine · next due …" |
| 9 | Correct reminder only | Gauri's reminders | Only FMD moved; HS/BQ/deworming unchanged. Try "teeka laga" with *Not sure*: nothing moves |
| 10–12 | Report a concern | Kali → Report a problem → *Eating less*, type "loose dung, no bleeding" | Suggestions vs. confirmed facts; "no bleeding" detected; the agent stops to confirm identity, reads permitted records, asks 2 questions; deterministic **amber/red** with reasons and *vet review pending* |
| 13 | Approve or decline sharing | Case screen | Nothing leaves the household until "Yes, send it" |
| 14–15 | Truthful routing + failure recovery | Tick *Demo: make the first sending attempt fail* before sending | "Could not send (attempt 1 of 3)" → *Try again* → in the co-op queue, assigned; SMS shown as **simulated** |
| 16 | Follow-up and outcome | Field worker or farmer → outcome *Better* | Case closed; timeline shows every 👤 / 🔎 / 🤖 / ⚙️ / 🤝 step |
| 17 | Co-op sees only consented data | Sign out → Judge demo → *DEMO Co-op admin* → dashboard | 1 household (Harpal excluded); work list shows the example red case; export is admin-only and audited |
| 18 | Offline capture | Production build only: open once, stop the network, *Continue offline*, log an event, reconnect | ⏳ waiting → ✅ sent, stored exactly once |

**Agentic workflow checklist** (what to show, not just a chat): goal intake (report) →
next step (agent stops for confirmation) → tool calls (timeline 🤖) → retrieved context
(records read) → clarification (questions) → human approval (share) → state persistence
(reload the page mid-case) → failure recovery (failure drill + retry) → audit history
(timeline + audit log).

## If something goes wrong live

- **Cold start:** free-tier backend; open the app a minute early. The keep-warm workflow pings it.
- **No camera:** use *Gallery* for nose photos.
- **Speech not available** in the browser or language: type into the transcript box, or tap.
- **Backup:** a recorded demo video. **Not yet recorded** (see `docs/limitations.md`).
