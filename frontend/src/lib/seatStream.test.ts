import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SeatStreamHandlers } from "@/api/interfaces";
import type { SeatMapOut } from "@/api/types";
import { backoffMs, seatStatusText, startSeatStream, type StreamStatus } from "./seatStream";

const MAP: SeatMapOut = { holds_known: true, seats: [] };

/** A fake connection source: tests decide when each connection opens or fails. */
function setup() {
  const conns: Array<SeatStreamHandlers & { closed: boolean }> = [];
  const statuses: StreamStatus[] = [];
  const onSnapshot = vi.fn();
  const onSeats = vi.fn();
  const stop = startSeatStream({
    connect: (h) => {
      const c = Object.assign({ closed: false }, h);
      conns.push(c);
      return () => {
        c.closed = true;
      };
    },
    onSnapshot,
    onSeats,
    onStatus: (s) => statuses.push(s),
  });
  const last = () => conns[conns.length - 1];
  return { conns, statuses, onSnapshot, onSeats, stop, last };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("backoffMs", () => {
  it("doubles from 1 s and stops at 8 s", () => {
    expect([1, 2, 3, 4, 5, 9].map(backoffMs)).toEqual([1000, 2000, 4000, 8000, 8000, 8000]);
  });
});

describe("startSeatStream", () => {
  it("starts as connecting and is Live only once the connection is open", () => {
    const t = setup();
    expect(t.statuses).toEqual(["connecting"]);
    t.last().onOpen();
    expect(t.statuses).toEqual(["connecting", "live"]);
  });

  it("passes the snapshot, then the deltas, in order", () => {
    const t = setup();
    t.last().onOpen();
    t.last().onSnapshot(MAP);
    t.last().onSeats({ type: "seats", show_id: 1, status: "held", seat_ids: [1] });
    expect(t.onSnapshot).toHaveBeenCalledWith(MAP);
    expect(t.onSeats).toHaveBeenCalledTimes(1);
  });

  it("an error closes the connection, says reconnecting, and retries after 1 s", () => {
    const t = setup();
    t.last().onOpen();
    t.last().onError();
    expect(t.conns[0].closed).toBe(true);
    expect(t.statuses.at(-1)).toBe("reconnecting");
    vi.advanceTimersByTime(999);
    expect(t.conns).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(t.conns).toHaveLength(2);
  });

  it("backs off 1 s, 2 s, then 4 s while connects keep failing", () => {
    const t = setup();
    t.last().onError();
    vi.advanceTimersByTime(1000);
    t.last().onError();
    vi.advanceTimersByTime(1999);
    expect(t.conns).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(t.conns).toHaveLength(3);
    t.last().onError();
    vi.advanceTimersByTime(3999);
    expect(t.conns).toHaveLength(3);
    vi.advanceTimersByTime(1);
    expect(t.conns).toHaveLength(4);
  });

  it("after 3 failed connects in a row it falls back to polling, and keeps trying SSE", () => {
    const t = setup();
    for (let i = 0; i < 3; i++) {
      t.last().onError();
      vi.advanceTimersByTime(8000);
    }
    expect(t.statuses).toContain("polling");
    expect(t.statuses.at(-1)).toBe("polling");
    expect(t.conns.length).toBeGreaterThanOrEqual(4); // still trying
  });

  it("two failures are still reconnecting, not polling", () => {
    const t = setup();
    t.last().onError();
    vi.advanceTimersByTime(1000);
    t.last().onError();
    expect(t.statuses.at(-1)).toBe("reconnecting");
  });

  it("a connect that works after the fallback goes back to Live", () => {
    const t = setup();
    for (let i = 0; i < 3; i++) {
      t.last().onError();
      vi.advanceTimersByTime(8000);
    }
    t.last().onOpen();
    expect(t.statuses.at(-1)).toBe("live");
  });

  it("an open resets the failure count: the next error is back to 1 s", () => {
    const t = setup();
    t.last().onError();
    vi.advanceTimersByTime(1000);
    t.last().onError();
    vi.advanceTimersByTime(2000);
    t.last().onOpen();
    t.last().onError();
    const n = t.conns.length;
    vi.advanceTimersByTime(1000);
    expect(t.conns).toHaveLength(n + 1);
  });

  it("stop closes the connection, cancels a pending retry and ignores late events", () => {
    const t = setup();
    t.last().onError();
    t.stop();
    vi.advanceTimersByTime(60000);
    expect(t.conns).toHaveLength(1);
    const before = t.statuses.length;
    t.conns[0].onOpen();
    t.conns[0].onSnapshot(MAP);
    expect(t.onSnapshot).not.toHaveBeenCalled();
    expect(t.statuses).toHaveLength(before);
  });

  it("stop while connected closes it", () => {
    const t = setup();
    t.last().onOpen();
    t.stop();
    expect(t.conns[0].closed).toBe(true);
  });

  it("an error from a connection that was already replaced is ignored", () => {
    const t = setup();
    t.last().onError();
    vi.advanceTimersByTime(1000);
    t.conns[0].onError(); // late error from the old one
    vi.advanceTimersByTime(8000);
    expect(t.conns).toHaveLength(2);
  });
});

describe("seatStatusText", () => {
  it("says Live only when the stream is open", () => {
    expect(seatStatusText("live", false)).toBe("Live");
    for (const s of ["connecting", "reconnecting", "polling"] as const) {
      expect(seatStatusText(s, false)).not.toMatch(/live/i);
    }
  });
  it("tells the truth about the polling fallback", () => {
    expect(seatStatusText("polling", false)).toBe("Updating every 3 s");
    expect(seatStatusText("reconnecting", false)).toBe("Reconnecting. Updating every 3 s");
    expect(seatStatusText("connecting", false)).toBe("Connecting. Updating every 3 s");
  });
  it("a failing seat map is never called Live or Updating", () => {
    expect(seatStatusText("polling", true)).toBe("Seat map not updating");
    expect(seatStatusText("reconnecting", true)).toBe("Seat map not updating");
  });
  it("a live stream wins over an old fetch error", () => {
    expect(seatStatusText("live", true)).toBe("Live");
  });
});
