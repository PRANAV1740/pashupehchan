/**
 * WS6 acceptance tests for the offline queue (IndexedDB via fake-indexeddb).
 */
import "fake-indexeddb/auto";
import { IDBFactory } from "fake-indexeddb";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api";
import { _resetConnection, anyProfile, clearUser, getAnimals, listQueue, saveAnimals, saveProfile } from "./db";
import { discardItem, MAX_AUTO_ATTEMPTS, queueEvent, retryItem, syncNow } from "./sync";

let n = 0;
function payload(animal = "a1") {
  n += 1;
  return { animal_id: animal, type: "illness", occurred_on: "2026-11-29", client_id: `cid${n}xxxxxxxx` };
}

/** A fake server that, like the real one, stores each client_id once. */
function fakeServer() {
  const stored = new Map<string, unknown>();
  const send = vi.fn(async (p: { client_id: string }) => {
    if (!stored.has(p.client_id)) stored.set(p.client_id, p);
    return stored.get(p.client_id);
  });
  return { stored, send };
}

beforeEach(() => {
  _resetConnection();
  globalThis.indexedDB = new IDBFactory(); // a brand-new, empty device
});

describe("offline queue", () => {
  it("an event saved offline survives an app restart", async () => {
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "Gauri", payload: payload() });
    _resetConnection(); // close + reopen the database, as after a restart
    const q = await listQueue("u1");
    expect(q).toHaveLength(1);
    expect(q[0]).toMatchObject({ status: "pending", animal_name: "Gauri" });
    expect(q[0].payload.source).toBe("offline");
  });

  it("reconnection syncs each event exactly once, even with concurrent sync calls", async () => {
    const { stored, send } = fakeServer();
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "B", payload: payload() });
    const [r1, r2] = await Promise.all([syncNow("u1", send), syncNow("u1", send)]);
    expect(r1).toEqual(r2); // one shared run
    expect(send).toHaveBeenCalledTimes(2);
    await syncNow("u1", send); // nothing left to send
    expect(send).toHaveBeenCalledTimes(2);
    expect(stored.size).toBe(2);
    expect((await listQueue("u1")).every((i) => i.status === "synced")).toBe(true);
  });

  it("a lost response is retried and still stored once (server idempotency)", async () => {
    const { stored, send } = fakeServer();
    let first = true;
    const flaky = vi.fn(async (p: { client_id: string }) => {
      await send(p); // the server DID store it…
      if (first) {
        first = false;
        throw new TypeError("network error"); // …but the reply never arrived
      }
      return stored.get(p.client_id);
    });
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    await syncNow("u1", flaky);
    expect((await listQueue("u1"))[0].status).toBe("pending"); // NOT labelled synced
    await syncNow("u1", flaky, { force: true });
    expect((await listQueue("u1"))[0].status).toBe("synced");
    expect(stored.size).toBe(1);
  });

  it("queued items are never labelled synced on failure; transient errors back off", async () => {
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    const down = vi.fn(async () => {
      throw new ApiError(503, "unavailable");
    });
    await syncNow("u1", down);
    const [item] = await listQueue("u1");
    expect(item.status).toBe("pending");
    expect(item.attempts).toBe(1);
    expect(item.next_attempt_at).toBeGreaterThan(Date.now());
    await syncNow("u1", down); // not due yet: not re-sent
    expect(down).toHaveBeenCalledTimes(1);
  });

  it("gives up after bounded retries and the failure is visible and recoverable", async () => {
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    const down = vi.fn(async () => {
      throw new TypeError("offline");
    });
    for (let i = 0; i < MAX_AUTO_ATTEMPTS; i++) await syncNow("u1", down, { force: true });
    let [item] = await listQueue("u1");
    expect(item.status).toBe("failed");
    expect(item.last_error).toBe("network");

    const { send } = fakeServer();
    await syncNow("u1", send); // failed items are not retried automatically…
    expect(send).not.toHaveBeenCalled();
    await retryItem(item.client_id); // …but the farmer can retry
    await syncNow("u1", send);
    [item] = await listQueue("u1");
    expect(item.status).toBe("synced");
  });

  it("a permanent server rejection fails immediately with its reason and can be discarded", async () => {
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    const reject = vi.fn(async () => {
      throw new ApiError(422, "vaccine_not_applicable");
    });
    await syncNow("u1", reject);
    const [item] = await listQueue("u1");
    expect(item).toMatchObject({ status: "failed", last_error: "vaccine_not_applicable" });
    await discardItem(item.client_id);
    expect(await listQueue("u1")).toHaveLength(0);
  });

  it("an expired session pauses sync without losing or failing anything", async () => {
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "A", payload: payload() });
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "B", payload: payload() });
    const expired = vi.fn(async () => {
      throw new ApiError(401, "session_expired");
    });
    const out = await syncNow("u1", expired);
    expect(out.paused).toBe("auth");
    expect(expired).toHaveBeenCalledTimes(1); // stops at the first 401
    expect((await listQueue("u1")).map((i) => i.status)).toEqual(["pending", "pending"]);
  });

  it("another user cannot see this user's queue or cache; sign-out wipes it", async () => {
    await saveProfile({ user_id: "u1", name: "A", is_demo: false, households: [] });
    await saveAnimals("u1", "h1", [{ id: "a1", name: "Gauri", species: "cattle" }]);
    await queueEvent({ userId: "u1", householdId: "h1", animalName: "Gauri", payload: payload() });

    expect(await listQueue("u2")).toEqual([]);
    expect(await getAnimals("u2", "h1")).toEqual([]);

    await clearUser("u1");
    expect(await listQueue("u1")).toEqual([]);
    expect(await getAnimals("u1", "h1")).toEqual([]);
    expect(await anyProfile()).toBeUndefined();
  });

  it("only minimal animal fields are cached", async () => {
    await saveAnimals("u1", "h1", [
      { id: "a1", name: "Gauri", species: "cattle", ear_tag_number: "X", approx_age_months: 40 } as never,
    ]);
    expect(await getAnimals("u1", "h1")).toEqual([{ id: "a1", name: "Gauri", species: "cattle" }]);
  });
});
