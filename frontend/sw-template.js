/* PashuPehchan service worker (generated at build time from sw-template.js).
 *
 * - App shell is precached per build version; a NEW version installs in the
 *   background and waits until the user taps "Reload" (no silent swaps, and no
 *   stale build forever: navigation is network-first).
 * - Only same-origin GETs are handled. API calls (another origin) and all writes
 *   always go to the network; health data is never put in this cache.
 */
const VERSION = "__VERSION__";
const CACHE = `pashu-shell-${VERSION}`;
const PRECACHE = __PRECACHE__;
// Servers may send "Vary: Origin" and module scripts are requested with an Origin
// header, so cache lookups must ignore Vary or precached assets never match.
const MATCH = { ignoreVary: true };

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("pashu-shell-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // API and other origins: network only

  if (req.mode === "navigate") {
    // Network-first so an online user always gets the latest page; offline -> cached shell.
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("/index.html", copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match("/index.html", MATCH))
    );
    return;
  }

  if (url.pathname.startsWith("/assets/")) {
    // Hashed, immutable build assets: cache-first.
    event.respondWith(caches.match(req, MATCH).then((hit) => hit || fetch(req)));
    return;
  }

  event.respondWith(fetch(req).catch(() => caches.match(req, MATCH)));
});
