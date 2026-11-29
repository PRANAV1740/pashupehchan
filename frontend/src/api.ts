import { clearToken, getToken } from "./auth/session";
import { shrinkAllForUpload, shrinkForUpload } from "./imageUpload";
import type {
  Animal,
  AppEvent,
  Consent,
  DemoAccount,
  DemoOtp,
  EnrolResult,
  HealthCase,
  Household,
  HouseholdAccess,
  IdentifyResult,
  MatchCandidate,
  Me,
  OrgPublic,
  OrgSummary,
  Reminder,
  RosterRow,
  Scope,
  SessionInfo,
  VaccineKey,
  Worklist,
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
    public code: string,
    /** The server's raw `detail` (may be a structured object, e.g. possible_duplicate). */
    public detail?: unknown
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
    let detail: unknown;
    try {
      const body = await res.json();
      detail = body.detail;
      code =
        typeof detail === "string"
          ? detail
          : detail && typeof detail === "object" && "code" in detail
            ? String((detail as { code: unknown }).code)
            : JSON.stringify(detail);
    } catch {
      /* not JSON */
    }
    if (res.status === 401 && token) {
      clearToken();
      onUnauthorized?.();
    }
    throw new ApiError(res.status, code, detail);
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

  /** On an animal's first enrolment the server refuses look-alikes (409 possible_duplicate)
   *  unless the family confirmed it is a different animal (`confirmNew`). */
  // Photos are shrunk to ≤1024 px first (see imageUpload.ts): keeps every request
  // under serverless body limits and is faster on slow networks.
  async enrol(animalId: string, shots: Blob[], confirmNew = false): Promise<EnrolResult> {
    const form = new FormData();
    (await shrinkAllForUpload(shots)).forEach((b, i) => form.append("files", b, `shot-${i}.jpg`));
    if (confirmNew) form.append("confirm_new", "true");
    return request(`/animals/${animalId}/enrol`, { method: "POST", body: form });
  },

  async duplicateCheck(householdId: string, shots: Blob[]): Promise<{ candidates: MatchCandidate[]; threshold: number }> {
    const form = new FormData();
    (await shrinkAllForUpload(shots)).forEach((b, i) => form.append("files", b, `shot-${i}.jpg`));
    return request(`/households/${householdId}/duplicate-check`, { method: "POST", body: form });
  },

  async identify(householdId: string, shot: Blob): Promise<IdentifyResult> {
    const form = new FormData();
    form.append("file", await shrinkForUpload(shot), "probe.jpg");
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

  // ------------------------------------------------------------ cases
  suggestSymptoms(text: string): Promise<{ suggested: string[]; negated: string[] }> {
    return request("/cases/extract", json({ text }));
  },
  createCase(input: {
    animal_id: string;
    idempotency_key: string;
    identity_method: "nose_match" | "nose_review" | "manual_select";
    identity_similarity?: number | null;
    identity_confirmed?: boolean;
    symptoms: string[];
    text?: string | null;
    simulate_routing_failure?: boolean;
  }): Promise<HealthCase> {
    return request("/cases", json(input));
  },
  getCase(id: string): Promise<HealthCase> {
    return request(`/cases/${id}`);
  },
  animalCases(animalId: string): Promise<HealthCase[]> {
    return request(`/animals/${animalId}/cases`);
  },
  confirmIdentity(id: string, confirmed: boolean, version: number): Promise<HealthCase> {
    return request(`/cases/${id}/confirm-identity`, json({ confirmed, expected_version: version }));
  },
  answerCase(id: string, answers: Record<string, string>, version: number): Promise<HealthCase> {
    return request(`/cases/${id}/answers`, json({ answers, expected_version: version }));
  },
  shareCase(id: string, approve: boolean, orgId: string | null, version: number): Promise<HealthCase> {
    return request(`/cases/${id}/share`, json({ approve, org_id: orgId, expected_version: version }));
  },
  retryRouting(id: string): Promise<HealthCase> {
    return request(`/cases/${id}/retry-routing`, { method: "POST" });
  },
  resumeCase(id: string): Promise<HealthCase> {
    return request(`/cases/${id}/resume`, { method: "POST" });
  },
  setCaseStatus(id: string, to: "in_progress" | "follow_up_due", version: number): Promise<HealthCase> {
    return request(`/cases/${id}/status`, json({ to, expected_version: version }));
  },
  caseOutcome(id: string, outcome: string, note: string | null, version: number): Promise<HealthCase> {
    return request(`/cases/${id}/outcome`, json({ outcome, note, expected_version: version }));
  },
  cancelCase(id: string): Promise<HealthCase> {
    return request(`/cases/${id}/cancel`, { method: "POST" });
  },
  orgCases(orgId: string): Promise<HealthCase[]> {
    return request(`/orgs/${orgId}/cases`);
  },

  // ---------------------------------------------------- organisations (WS7)
  getHousehold(id: string): Promise<HouseholdAccess> {
    return request(`/households/${id}`);
  },
  orgSummary(orgId: string, village?: string): Promise<OrgSummary> {
    return request(`/orgs/${orgId}/summary${village ? `?village=${encodeURIComponent(village)}` : ""}`);
  },
  orgRoster(orgId: string, village?: string): Promise<RosterRow[]> {
    return request(`/orgs/${orgId}/roster${village ? `?village=${encodeURIComponent(village)}` : ""}`);
  },
  orgWorklist(orgId: string, village?: string): Promise<Worklist> {
    return request(`/orgs/${orgId}/worklist${village ? `?village=${encodeURIComponent(village)}` : ""}`);
  },
  orgMembers(orgId: string): Promise<{ user_id: string; name: string; phone: string; role: string }[]> {
    return request(`/orgs/${orgId}/members`);
  },
  assignStaff(orgId: string, householdId: string, userId: string): Promise<unknown> {
    return request(`/orgs/${orgId}/assignments`, json({ household_id: householdId, user_id: userId }));
  },
  /** Admin-only CSV of permitted fields; the server records every export. */
  async exportCsv(orgId: string, kind: "animals" | "overdue" | "cases"): Promise<{ blob: Blob; filename: string }> {
    const token = getToken();
    const res = await fetch(`${BASE}/orgs/${orgId}/export.csv?kind=${kind}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, res.status === 403 ? "forbidden" : res.statusText);
    const cd = res.headers.get("Content-Disposition") ?? "";
    const filename = /filename="([^"]+)"/.exec(cd)?.[1] ?? `pashupehchan-${kind}.csv`;
    return { blob: await res.blob(), filename };
  },
};
