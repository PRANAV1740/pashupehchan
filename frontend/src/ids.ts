/** A random client-side id (UUID v4, hex without dashes) for idempotent writes. */
export function newClientId(): string {
  try {
    return crypto.randomUUID().replace(/-/g, "");
  } catch {
    const b = new Uint8Array(16);
    crypto.getRandomValues(b);
    return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
  }
}
