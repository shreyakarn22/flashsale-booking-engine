import type { SeatStreamHandlers } from "@/api/interfaces";
import type { SeatChange, SeatMapOut } from "@/api/types";

/**
 * What the status text may say:
 *  - connecting / reconnecting: no stream right now, the map is polled;
 *  - live: the stream is open (the only state that may say "Live");
 *  - polling: SSE failed 3 times in a row, polling every 3 s, still retrying.
 */
export type StreamStatus = "connecting" | "live" | "reconnecting" | "polling";

export const POLL_AFTER_FAILURES = 3;
const BASE_MS = 1000;
const MAX_MS = 8000;

/** Wait before connect attempt after `failures` failures in a row: 1, 2, 4, 8, 8... s. */
export function backoffMs(failures: number): number {
  return Math.min(MAX_MS, BASE_MS * 2 ** Math.max(0, failures - 1));
}

/** The status line under the seat layout. "Live" only while the stream is open. */
export function seatStatusText(status: StreamStatus, mapFailing: boolean): string {
  if (status === "live") return "Live";
  if (mapFailing) return "Seat map not updating";
  if (status === "connecting") return "Connecting. Updating every 3 s";
  if (status === "reconnecting") return "Reconnecting. Updating every 3 s";
  return "Updating every 3 s";
}

export interface SeatStreamOptions {
  connect: (handlers: SeatStreamHandlers) => () => void;
  onSnapshot: (map: SeatMapOut) => void;
  onSeats: (change: SeatChange) => void;
  onStatus: (status: StreamStatus) => void;
}

/**
 * Keeps one seat stream alive: reconnects with backoff and says honestly what
 * state it is in. Returns `stop`, which closes the connection and cancels any
 * retry; events from a connection that is no longer the current one are ignored.
 */
export function startSeatStream(o: SeatStreamOptions): () => void {
  let stopped = false;
  let failures = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let close: (() => void) | null = null;
  let generation = 0;
  let status: StreamStatus | null = null;

  const setStatus = (s: StreamStatus) => {
    if (s === status) return;
    status = s;
    o.onStatus(s);
  };

  function open() {
    timer = null;
    const mine = ++generation;
    const current = () => !stopped && mine === generation;
    close = o.connect({
      onOpen: () => {
        if (!current()) return;
        failures = 0;
        setStatus("live");
      },
      onSnapshot: (m) => {
        if (current()) o.onSnapshot(m);
      },
      onSeats: (c) => {
        if (current()) o.onSeats(c);
      },
      onError: () => {
        if (!current()) return;
        close?.();
        close = null;
        failures += 1;
        setStatus(failures >= POLL_AFTER_FAILURES ? "polling" : "reconnecting");
        timer = setTimeout(open, backoffMs(failures));
      },
    });
  }

  setStatus("connecting");
  open();

  return () => {
    stopped = true;
    if (timer) clearTimeout(timer);
    close?.();
    close = null;
  };
}
