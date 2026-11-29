/**
 * Minimal on-device storage for the bounded offline mode (IndexedDB, no library).
 *
 * Stores ONLY:
 *   - a lightweight profile of the signed-in user (id, name, households + their
 *     access) so the app can open offline;
 *   - the minimum animal fields (id, name, species) per user+household;
 *   - the queue of events captured while offline.
 * Never stored here: the session token, PINs/OTPs, nose photos, reminders or other
 * households' data. Everything for a user is wiped on sign-out (`clearUser`).
 */
import type { HouseholdAccess, VaccineKey } from "../types";

export type QueueStatus = "pending" | "syncing" | "synced" | "failed";

export interface QueuedEvent {
  client_id: string;
  user_id: string;
  household_id: string;
  animal_id: string;
  animal_name: string;
  payload: {
    animal_id: string;
    type: string;
    vaccine?: VaccineKey | null;
    note_text?: string | null;
    source?: string;
    occurred_on?: string | null;
    payload?: Record<string, unknown> | null;
    client_id: string;
  };
  status: QueueStatus;
  attempts: number;
  last_error: string | null;
  next_attempt_at: number;
  created_at: number;
  synced_at: number | null;
}

export interface CachedAnimal {
  id: string;
  name: string;
  species: string;
}

export interface CachedProfile {
  user_id: string;
  name: string;
  is_demo: boolean;
  households: Pick<HouseholdAccess, "id" | "name" | "access_via" | "role" | "org_name" | "scopes" | "write_scopes" | "is_demo">[];
}

const DB_NAME = "pashu-offline";
const DB_VERSION = 1;

let dbPromise: Promise<IDBDatabase> | null = null;

export function openDb(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("profile")) db.createObjectStore("profile", { keyPath: "user_id" });
      if (!db.objectStoreNames.contains("animals")) db.createObjectStore("animals", { keyPath: "key" });
      if (!db.objectStoreNames.contains("queue")) {
        const q = db.createObjectStore("queue", { keyPath: "client_id" });
        q.createIndex("by_user", "user_id");
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}

/** For tests: forget the cached connection (simulates an app restart). */
export function _resetConnection(): void {
  dbPromise?.then((db) => db.close()).catch(() => {});
  dbPromise = null;
}

async function tx<T>(store: string, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const t = db.transaction(store, mode);
    const s = t.objectStore(store);
    const req = fn(s);
    let result: T | undefined;
    if (req) req.onsuccess = () => (result = req.result);
    t.oncomplete = () => resolve(result);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error);
  });
}

// ------------------------------------------------------------------ profile

export async function saveProfile(p: CachedProfile): Promise<void> {
  await tx("profile", "readwrite", (s) => s.put(p));
}

export async function getProfile(userId: string): Promise<CachedProfile | undefined> {
  return tx<CachedProfile>("profile", "readonly", (s) => s.get(userId));
}

export async function anyProfile(): Promise<CachedProfile | undefined> {
  const all = await tx<CachedProfile[]>("profile", "readonly", (s) => s.getAll());
  return all?.[0];
}

// ------------------------------------------------------------------ animals

export async function saveAnimals(userId: string, householdId: string, animals: CachedAnimal[]): Promise<void> {
  const minimal = animals.map(({ id, name, species }) => ({ id, name, species }));
  await tx("animals", "readwrite", (s) => s.put({ key: `${userId}|${householdId}`, user_id: userId, animals: minimal }));
}

export async function getAnimals(userId: string, householdId: string): Promise<CachedAnimal[]> {
  const row = await tx<{ animals: CachedAnimal[] }>("animals", "readonly", (s) => s.get(`${userId}|${householdId}`));
  return row?.animals ?? [];
}

// -------------------------------------------------------------------- queue

export async function enqueue(item: QueuedEvent): Promise<void> {
  await tx("queue", "readwrite", (s) => s.put(item));
}

export async function putItem(item: QueuedEvent): Promise<void> {
  await tx("queue", "readwrite", (s) => s.put(item));
}

export async function getItem(clientId: string): Promise<QueuedEvent | undefined> {
  return tx<QueuedEvent>("queue", "readonly", (s) => s.get(clientId));
}

export async function deleteItem(clientId: string): Promise<void> {
  await tx("queue", "readwrite", (s) => s.delete(clientId));
}

export async function listQueue(userId: string): Promise<QueuedEvent[]> {
  const rows = await tx<QueuedEvent[]>("queue", "readonly", (s) => s.index("by_user").getAll(userId));
  return (rows ?? []).sort((a, b) => a.created_at - b.created_at);
}

// ----------------------------------------------------------------- clearing

/** Remove everything stored for one user (sign-out / device hand-over). */
export async function clearUser(userId: string): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const t = db.transaction(["profile", "animals", "queue"], "readwrite");
    t.objectStore("profile").delete(userId);
    const animals = t.objectStore("animals");
    animals.openCursor().onsuccess = (e) => {
      const cur = (e.target as IDBRequest<IDBCursorWithValue | null>).result;
      if (!cur) return;
      if ((cur.value as { user_id: string }).user_id === userId) cur.delete();
      cur.continue();
    };
    const q = t.objectStore("queue").index("by_user");
    q.openCursor(IDBKeyRange.only(userId)).onsuccess = (e) => {
      const cur = (e.target as IDBRequest<IDBCursorWithValue | null>).result;
      if (!cur) return;
      cur.delete();
      cur.continue();
    };
    t.oncomplete = () => resolve();
    t.onerror = () => reject(t.error);
  });
}

/** When a DIFFERENT user signs in, drop other users' cached profiles and animals
 *  (their unsynced queued events are kept, invisible, until they sign in again). */
export async function forgetOtherUsersCache(currentUserId: string): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const t = db.transaction(["profile", "animals"], "readwrite");
    for (const name of ["profile", "animals"] as const) {
      t.objectStore(name).openCursor().onsuccess = (e) => {
        const cur = (e.target as IDBRequest<IDBCursorWithValue | null>).result;
        if (!cur) return;
        if ((cur.value as { user_id: string }).user_id !== currentUserId) cur.delete();
        cur.continue();
      };
    }
    t.oncomplete = () => resolve();
    t.onerror = () => reject(t.error);
  });
}
