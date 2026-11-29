# WS6: Bounded offline capture and synchronisation

| | |
| --- | --- |
| Branch | `ws6-offline` (stacked on `ws4-voice`) |
| Status | Done. Unit tests pass, and the flow was verified with the **production build**, with both servers stopped |

## The supported offline boundary (and nothing more)

- **What works offline:**
  - the app shell opens offline **after it has been loaded once** (service worker);
  - a minimal cached list of the signed-in user's own animals (id, name, species only);
  - recording a health event into a local queue;
  - the queue shows a truthful status: **waiting → sending → sent ✓ / not sent**;
  - queued events sync when the connection returns.
- **Not available offline**, and the app says so: identify, enrolment, health cases, current
  reminders and co-op views.

## What was built

**Service worker** (`frontend/sw-template.js`, emitted as `sw.js` by a small Vite plugin):
- **Versioning:** the precache is versioned by a hash of the build's assets *and* the worker
  code. Old caches are deleted on activation.
- **Fetch strategy:**
  - navigation is network-first, with the cached shell as fallback, so an online user never
    stays on a stale build;
  - hashed assets are cache-first;
  - API calls (another origin) and all writes are never cached.
- **Updates:** a new version installs in the background, and the app shows *"A new version
  of the app is ready — Reload"*. In development, any old worker is removed.

**Local storage** (`frontend/src/offline/db.ts`, IndexedDB, no new runtime dependency):
- **Stored:** a minimal profile, minimal animals, and the event queue.
- **Never stored:** tokens, PINs or OTPs, photos, reminders, or other households' data.
- Sign-out wipes that user's data after a warning if anything is unsent. When a different
  user signs in, other users' cached profiles and animals are dropped. Their unsent queue
  is kept invisible until they sign in again.

**Sync** (`frontend/src/offline/sync.ts`):
- **Idempotency:** every queued event carries the `client_id` from WS2, and the server
  stores it once, so **a retry after a lost response cannot duplicate it**.
- **Truthful labels:** an item is marked **"sent"** only after the server returns the stored event.
- **Transient failures** (no network, 5xx, 429) get bounded exponential backoff, from 5 s to
  10 min, for 6 automatic attempts. After that the item is **"not sent"**, with *Try again*
  and *Delete*.
- **Permanent failures** (4xx) fail immediately with the server's reason, for example
  `vaccine_not_applicable`.
- **An expired session (401)** pauses sync without failing anything, and resumes when the
  *same* user signs in.
- **Concurrent calls share one run**, so nothing is sent twice.
- **Triggers:** app start, the browser `online` event, every 30 s, and *Send now*.

**Capture:**
- `VoiceLogScreen` queues when offline, when `navigator.onLine` is false, or on a
  network/5xx error, using the **same** `client_id`.
- 4xx errors are still shown, because they are not network problems.

**UI:**
- "Continue offline" appears when the server is unreachable and a cached profile exists.
- `OfflineHome` shows the limits notice, the cached animals, the queue and "Try to reconnect".
- `SyncStatus` sits on the home screen online.
- The update banner appears when a new version is ready.
- All new strings are in 9 languages.

**Conflict handling:** events are append-only and reminders are computed by the server, so
there are no edit conflicts. An event recorded on two devices with different client ids
becomes two events, by design.

**API:** the `Idempotent-Replay` header is now exposed to the browser through CORS.

## Tests

`npm test`: **51 passed.** The offline suite, `src/offline/sync.test.ts`, has 9 tests and uses
`fake-indexeddb`.

| Acceptance criterion | Test |
| --- | --- |
| An event can be saved offline | `queueEvent`, used by all tests |
| Pending events survive an app restart | `an event saved offline survives an app restart` (connection closed and reopened) |
| Reconnection syncs each event exactly once | `syncs each event exactly once, even with concurrent sync calls`, `a lost response is retried and still stored once` |
| Failed sync is visible and recoverable | `gives up after bounded retries…` (failed → retry → sent), `a permanent server rejection fails immediately…` (reason shown, discard) |
| Queued events are never labelled synced | `never labelled synced on failure`, the lost-response test (stays "pending") |
| Expired session | `an expired session pauses sync without losing or failing anything` |
| A later user can't see the previous user's records | `another user cannot see this user's queue or cache; sign-out wipes it` |
| Data minimisation | `only minimal animal fields are cached` |

Backend: `pytest`, 77 passed (unchanged). `npm run build`: PASS, and it emits a versioned `sw.js`.

## Browser verification

Production build (`vite preview` on :4173) with the local API:

1. **Signed in once:** the service worker is active and controlling the page, the
   `pashu-shell-<version>` cache exists, and IndexedDB holds only `[DEMO Gauri, DEMO Kali, DEMO Laxmi]`.
2. **Both the frontend server and the API stopped, then reload:**
   - the **app shell loaded from the cache**, showing "Waking up the server…" and *Continue offline*;
   - *Continue offline* opens the offline home, with the limits notice and the 3 cached animals.
3. **Offline logging:** DEMO Kali → Illness → check → save. "Saved on this phone — will be
   sent when online". The queue shows **⏳ waiting to send**.
4. **Reload while still offline:** the queued item is still there.
5. **Servers started again:** the app reconnects and syncs. The item shows **✅ sent**.
   Querying the server shows **1** offline event. Re-sending the same `client_id` deliberately
   leaves it at **1**.

**Bugs found and fixed during this verification:**
- The cached JS/CSS didn't match offline, because the server sends `Vary: Origin`. All cache
  lookups now use `ignoreVary`.
- The reconnect loop overrode offline mode. It now stops when offline is chosen.
- The cache name ignored service-worker code changes. The version now hashes the worker too.
- The update flow (old worker → "Reload" → new worker, old cache deleted) was exercised twice.

## Known gaps

- **Browser storage risk:** IndexedDB is not encrypted beyond the browser's own storage. Data
  is minimised, and wiped on sign-out.
- **Real airplane mode not tested:** it was not tested on a physical Android phone. It was
  simulated by stopping both servers. An entry-level-device test is pending (WS8).
- **Shared phones:** if a session expires on a shared phone and another user signs in, the
  first user's unsent queue stays on the device, invisibly, until they sign in. This
  trade-off avoids losing unsent records.
