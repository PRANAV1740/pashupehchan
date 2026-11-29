import { clearToken, getToken } from "./auth/session";
import type {
  Animal,
  AppEvent,
  Consent,
  DemoAccount,
  DemoOtp,
  EnrolResult,
  Household,
  HouseholdAccess,
  IdentifyResult,
  Me,
  OrgPublic,
  Reminder,
  Scope,
  SessionInfo,
  VaccineKey,
} from "./types";

// Production: set VITE_API_URL to the deployed backend. Falls back to localhost for dev.
const BASE =
  (import.meta.env.VITE_API_URL as string | undefined) ??
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  "http://localhost:8000";

/** An HTTP error with the server's machine-readable `detail` code. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string
  ) {
    super(`${status}: ${code}`);
  }
}

let onUnauthorized: (() => void) | null = null;
/** Called once when a signed-in request comes back 401 (expired/revoked session). */
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

async function request<T>(path: string, init: RequestInit = {}, opts: { auth?: boolean } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = opts.auth === false ? null : getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let code = res.statusText;
    try {
      const body = await res.json();
      code = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    if (res.status === 401 && token) {
      clearToken();
      onUnauthorized?.();
    }
    throw new ApiError(res.status, code);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  base: BASE,

  async health(timeoutMs = 10000): Promise<{ status: string; embedder: string }> {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      return await request("/health", { signal: ctrl.signal }, { auth: false });
    } finally {
      clearTimeout(timer);
    }
  },

  // ------------------------------------------------------------ auth
  register(input: { name: string; phone: string; pin: string; household_name?: string; village?: string }): Promise<SessionInfo> {
    return request("/auth/register", json(input), { auth: false });
  },
  login(phone: string, pin: string): Promise<SessionInfo> {
    return request("/auth/login", json({ phone, pin }), { auth: false });
  },
  logout(): Promise<void> {
    return request("/auth/logout", { method: "POST" });
  },
  demoAccounts(): Promise<DemoAccount[]> {
    return request("/auth/demo/accounts", {}, { auth: false });
  },
  demoRequestOtp(phone: string): Promise<DemoOtp> {
    return request("/auth/demo/request-otp", json({ phone }), { auth: false });
  },
  demoVerify(phone: string, otp: string): Promise<SessionInfo> {
    return request("/auth/demo/verify", json({ phone, otp }), { auth: false });
  },
  me(): Promise<Me> {
    return request("/me");
  },

  // ------------------------------------------------------ households
  listHouseholds(): Promise<HouseholdAccess[]> {
    return request("/households");
  },
  createHousehold(name: string, village?: string): Promise<Household> {
    return request("/households", json({ name, village: village || null }));
  },
  listAnimals(householdId: string): Promise<Animal[]> {
    return request(`/households/${householdId}/animals`);
  },

  // --------------------------------------------------------- consent
  lookupOrg(code: string): Promise<OrgPublic> {
    return request(`/orgs/lookup?code=${encodeURIComponent(code)}`);
  },
  listConsents(householdId: string): Promise<Consent[]> {
    return request(`/households/${householdId}/consents`);
  },
  grantConsent(householdId: string, orgCode: string, scopes: Scope[], expiresInDays: number): Promise<Consent> {
    return request(`/households/${householdId}/consents`, json({ org_code: orgCode, scopes, expires_in_days: expiresInDays }));
  },
  revokeConsent(consentId: string): Promise<Consent> {
    return request(`/consents/${consentId}/revoke`, { method: "POST" });
  },

  // --------------------------------------------------------- animals
  createAnimal(input: {
    household_id: string;
    name: string;
    species: string;
    approx_age_months?: number | null;
    ear_tag_number?: string | null;
  }): Promise<Animal> {
    return request("/animals", json(input));
  },

  enrol(animalId: string, shots: Blob[]): Promise<EnrolResult> {
    const form = new FormData();
    shots.forEach((b, i) => form.append("files", b, `shot-${i}.jpg`));
    return request(`/animals/${animalId}/enrol`, { method: "POST", body: form });
  },

  identify(householdId: string, shot: Blob): Promise<IdentifyResult> {
    const form = new FormData();
    form.append("file", shot, "probe.jpg");
    return request(`/households/${householdId}/identify`, { method: "POST", body: form });
  },

  // ---------------------------------------------------------- events
  listEvents(animalId: string): Promise<AppEvent[]> {
    return request(`/animals/${animalId}/events`);
  },

  /** `client_id` makes retries idempotent: the server stores the event once. */
  createEvent(input: {
    animal_id: string;
    type: string;
    vaccine?: VaccineKey | null;
    note_text?: string | null;
    source?: string;
    occurred_on?: string | null;
    payload?: Record<string, unknown> | null;
    client_id?: string;
  }): Promise<AppEvent> {
    return request("/events", json(input));
  },

  // ------------------------------------------------------- reminders
  listReminders(householdId: string): Promise<Reminder[]> {
    return request(`/households/${householdId}/reminders`);
  },

  markReminderDone(reminderId: string, doneOn?: string): Promise<Reminder> {
    return request(`/reminders/${reminderId}/done`, json(doneOn ? { done_on: doneOn } : {}));
  },
};
