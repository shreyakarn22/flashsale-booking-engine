// Hold countdown. The server's expires_at is the truth; the local clock is
// only used for the time that has passed since we last heard from the server.
export const HOLD_TOTAL_MS = 5 * 60 * 1000;
const WARN_MS = 2 * 60 * 1000;
const DANGER_MS = 60 * 1000;

export type TimerTone = "normal" | "warning" | "danger";

/**
 * serverTime - localTime, from the response's Date header. 0 if absent or bad.
 * The header only has whole seconds, so it is treated as the END of that
 * second: the countdown may run up to 1 s short, never long.
 */
export function serverOffsetMs(dateHeader: string | null | undefined, localNowMs: number): number {
  if (!dateHeader) return 0;
  const server = Date.parse(dateHeader);
  return Number.isNaN(server) ? 0 : server + 999 - localNowMs;
}

export function remainingMs(expiresAtMs: number, localNowMs: number, offsetMs: number): number {
  return Math.max(0, expiresAtMs - (localNowMs + offsetMs));
}

/** Amber under 2:00, red under 1:00. Exactly 1:00 is still amber. */
export function timerTone(ms: number): TimerTone {
  if (ms < DANGER_MS) return "danger";
  if (ms < WARN_MS) return "warning";
  return "normal";
}

/** M:SS, rounding the seconds up so 0:00 only shows when it has really ended. */
export function formatClock(ms: number): string {
  const total = Math.ceil(Math.max(0, ms) / 1000);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function timerProgress(ms: number, totalMs = HOLD_TOTAL_MS): number {
  return Math.min(1, Math.max(0, ms / totalMs));
}

/** Parses a server timestamp as UTC even when it has no zone suffix. */
export function parseServerTime(iso: string): number {
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(iso);
  return Date.parse(hasZone ? iso : `${iso}Z`);
}
