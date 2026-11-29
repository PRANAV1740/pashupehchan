/**
 * Offline event queue + synchronisation.
 *
 * Exactly-once: every queued event carries a client_id; the server stores an
 * event once per client_id and returns the original on a retry (WS2), so a
 * retry after a lost response can never duplicate it.
 *
 * Status is truthful: an item is marked "synced" only after the server answered
 * with the stored event. Transient failures (no network, 5xx, 429) are retried
 * with bounded exponential backoff; permanent ones (4xx) become "failed" with
 * the reason and wait for the farmer to retry or discard. A 401 (session
 * expired) pauses syncing without touching the queue.
 */
import { ApiError } from "../api";
import { deleteItem, enqueue, getItem, listQueue, putItem, type QueuedEvent } from "./db";

export const MAX_AUTO_ATTEMPTS = 6;
const BASE_DELAY_MS = 5_000;
const MAX_DELAY_MS = 10 * 60_000;

export type SendFn = (payload: QueuedEvent["payload"]) => Promise<unknown>;
export type SyncOutcome = { synced: number; failed: number; pending: number; paused: "auth" | null };

function backoff(attempts: number): number {
  return Math.min(BASE_DELAY_MS * 2 ** Math.max(attempts - 1, 0), MAX_DELAY_MS);
}

function isTransient(e: unknown): boolean {
  if (!(e instanceof ApiError)) return true; // fetch threw: offline / DNS / CORS / timeout
  return e.status === 0 || e.status === 429 || e.status >= 500;
}

export async function queueEvent(args: {
  userId: string;
  householdId: string;
  animalName: string;
  payload: QueuedEvent["payload"];
}): Promise<QueuedEvent> {
  const item: QueuedEvent = {
    client_id: args.payload.client_id,
    user_id: args.userId,
    household_id: args.householdId,
    animal_id: args.payload.animal_id,
    animal_name: args.animalName,
    payload: { ...args.payload, source: "offline" },
    status: "pending",
    attempts: 0,
    last_error: null,
    next_attempt_at: 0,
    created_at: Date.now(),
    synced_at: null,
  };
  await enqueue(item);
  return item;
}

let running: Promise<SyncOutcome> | null = null;

/** Sync the user's due items. Concurrent calls share one run (no double sends). */
export function syncNow(userId: string, send: SendFn, opts: { force?: boolean } = {}): Promise<SyncOutcome> {
  if (!running) {
    running = runSync(userId, send, opts.force ?? false).finally(() => {
      running = null;
    });
  }
  return running;
}

async function runSync(userId: string, send: SendFn, force: boolean): Promise<SyncOutcome> {
  const out: SyncOutcome = { synced: 0, failed: 0, pending: 0, paused: null };
  const now = Date.now();
  for (const item of await listQueue(userId)) {
    if (item.status === "synced") continue;
    if (item.status === "failed" && !force) {
      out.failed++;
      continue;
    }
    if (!force && item.next_attempt_at > now) {
      out.pending++;
      continue;
    }
    await putItem({ ...item, status: "syncing" });
    try {
      await send(item.payload);
      await putItem({ ...item, status: "synced", attempts: item.attempts + 1, last_error: null, synced_at: Date.now() });
      out.synced++;
    } catch (e) {
      const attempts = item.attempts + 1;
      if (e instanceof ApiError && e.status === 401) {
        await putItem({ ...item, status: "pending", last_error: "session_expired" });
        out.pending++;
        out.paused = "auth";
        break; // nothing else will succeed until the same user signs in again
      }
      if (isTransient(e) && attempts < MAX_AUTO_ATTEMPTS) {
        await putItem({
          ...item,
          status: "pending",
          attempts,
          last_error: e instanceof ApiError ? e.code : "network",
          next_attempt_at: Date.now() + backoff(attempts),
        });
        out.pending++;
      } else {
        await putItem({ ...item, status: "failed", attempts, last_error: e instanceof ApiError ? e.code : "network" });
        out.failed++;
      }
    }
  }
  return out;
}

/** Farmer taps "retry" on a failed item: make it due now. */
export async function retryItem(clientId: string): Promise<void> {
  const item = await getItem(clientId);
  if (item && item.status === "failed") await putItem({ ...item, status: "pending", next_attempt_at: 0 });
}

/** Farmer discards a failed item (it was never stored on the server). */
export async function discardItem(clientId: string): Promise<void> {
  const item = await getItem(clientId);
  if (item && item.status !== "synced" && item.status !== "syncing") await deleteItem(clientId);
}

/** Tidy up: drop synced items older than a day. */
export async function pruneSynced(userId: string, olderThanMs = 24 * 3600_000): Promise<void> {
  const cutoff = Date.now() - olderThanMs;
  for (const item of await listQueue(userId)) {
    if (item.status === "synced" && (item.synced_at ?? 0) < cutoff) await deleteItem(item.client_id);
  }
}
