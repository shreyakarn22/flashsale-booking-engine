// The live hold survives a page refresh: token, seats and the server's expiry
// are kept in sessionStorage, per show. The server stays the source of truth;
// an expired hold is dropped as soon as the clock says so.
export interface StoredHold {
  token: string;
  seatIds: number[];
  expiresAtMs: number; // from the server's expires_at
  offsetMs: number; // server clock minus local clock when the hold was made
  createdAtMs?: number; // local time the hold was made (older saved holds lack it)
}

const key = (showId: number) => `flashsale.hold.${showId}`;

function store(): Storage | null {
  return typeof window === "undefined" ? null : window.sessionStorage;
}

export function saveHold(showId: number, hold: StoredHold, s: Storage | null = store()): void {
  s?.setItem(key(showId), JSON.stringify(hold));
}

export function loadHold(
  showId: number,
  localNowMs: number,
  s: Storage | null = store(),
): StoredHold | null {
  const raw = s?.getItem(key(showId));
  if (!raw) return null;
  try {
    const h = JSON.parse(raw) as StoredHold;
    const ok =
      typeof h.token === "string" &&
      Array.isArray(h.seatIds) &&
      typeof h.expiresAtMs === "number" &&
      typeof h.offsetMs === "number";
    if (!ok || h.expiresAtMs <= localNowMs + h.offsetMs) {
      clearHold(showId, s);
      return null;
    }
    return h;
  } catch {
    clearHold(showId, s);
    return null;
  }
}

export function clearHold(showId: number, s: Storage | null = store()): void {
  s?.removeItem(key(showId));
}
