// Per-browser identity and idempotency keys (spec section 3).
const USER_KEY = "flashsale.user_id";
const KEY_PREFIX = "flashsale.idem.";
const ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789";

function randomChars(n: number): string {
  const bytes = crypto.getRandomValues(new Uint8Array(n));
  return Array.from(bytes, (b) => ALPHABET[b % ALPHABET.length]).join("");
}

function browserStorage(kind: "localStorage" | "sessionStorage"): Storage | null {
  return typeof window === "undefined" ? null : window[kind];
}

/** `u-` plus 8 random characters, kept in localStorage. */
export function getUserId(
  storage: Storage | null = browserStorage("localStorage"),
): string {
  const saved = storage?.getItem(USER_KEY);
  if (saved && /^u-[a-z0-9]{8}$/.test(saved)) return saved;
  const id = `u-${randomChars(8)}`;
  storage?.setItem(USER_KEY, id);
  return id;
}

export const newIdempotencyKey = (): string => crypto.randomUUID();

/** The same action reuses its key until it is cleared (success or abandon). */
export function getIdempotencyKey(
  action: string,
  storage: Storage | null = browserStorage("sessionStorage"),
): string {
  const name = KEY_PREFIX + action;
  const saved = storage?.getItem(name);
  if (saved) return saved;
  const key = newIdempotencyKey();
  storage?.setItem(name, key);
  return key;
}

export function clearIdempotencyKey(
  action: string,
  storage: Storage | null = browserStorage("sessionStorage"),
): void {
  storage?.removeItem(KEY_PREFIX + action);
}
