/**
 * Session token storage.
 *
 * The token is an opaque, revocable server-side session handle (the server keeps
 * only its hash and an expiry). It is kept in localStorage so a farmer stays
 * signed in on their own phone; signing out revokes it on the server and clears
 * it here. No PIN, OTP or personal record is ever stored by this module.
 */
const KEY = "pashu_session_v1";
const HH_KEY = "pashu_household_v1";

export function getToken(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  try {
    localStorage.setItem(KEY, token);
  } catch {
    /* storage unavailable: session lasts for this tab only */
  }
}

export function clearToken(): void {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(HH_KEY);
  } catch {
    /* ignore */
  }
}

/** Remember which household was last open (an id only, per signed-in user). */
export function getSavedHousehold(userId: string): string | null {
  try {
    const raw = localStorage.getItem(HH_KEY);
    if (!raw) return null;
    const v = JSON.parse(raw) as { u: string; h: string };
    return v.u === userId ? v.h : null;
  } catch {
    return null;
  }
}

export function saveHousehold(userId: string, householdId: string): void {
  try {
    localStorage.setItem(HH_KEY, JSON.stringify({ u: userId, h: householdId }));
  } catch {
    /* ignore */
  }
}
