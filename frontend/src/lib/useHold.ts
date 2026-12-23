"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useApis } from "@/api/context";
import type { SeatOut } from "@/api/types";
import { clearHold, loadHold, saveHold, type StoredHold } from "./holdStore";
import { parseServerTime, remainingMs, serverOffsetMs } from "./holdTimer";
import { clearIdempotencyKey, getIdempotencyKey } from "./identity";
import { isHoldLost } from "./lostHold";

/**
 * The user's live hold for one show: create, release, and a countdown built
 * from the server's expiry (plus the server/local clock offset).
 * `onExpired` runs once when the countdown reaches zero.
 */
export interface HoldWatch {
  /** The latest seat map, and when it was fetched (local ms). */
  seats: Pick<SeatOut, "id" | "status">[] | undefined;
  holdsKnown: boolean;
  updatedAtMs: number;
  /** A payment is processing or done: do not treat booked seats as lost. */
  paymentInFlight: boolean;
}

export function useHold(showId: number, onExpired: () => void, watch?: HoldWatch) {
  const { holds } = useApis();
  const [hold, setHold] = useState<StoredHold | null>(() => loadHold(showId, Date.now()));
  const [now, setNow] = useState(() => Date.now());
  const [mountedAt] = useState(() => Date.now());
  const expiredRef = useRef(onExpired);
  useEffect(() => {
    expiredRef.current = onExpired;
  });

  useEffect(() => {
    if (!hold) return;
    const tick = () => {
      const t = Date.now();
      setNow(t);
      if (remainingMs(hold.expiresAtMs, t, hold.offsetMs) <= 0) {
        clearHold(showId);
        setHold(null);
        expiredRef.current();
      }
    };
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  }, [hold, showId]);

  // A second way to notice a lost hold: my seats no longer show as held in
  // the seat map. It ends the hold the same way the countdown does.
  const lostCheck = watch
    ? isHoldLost({
        heldSeatIds: hold?.seatIds ?? [],
        seats: watch.seats ?? [],
        holdsKnown: watch.holdsKnown,
        mapUpdatedAtMs: watch.updatedAtMs,
        holdCreatedAtMs: hold?.createdAtMs ?? mountedAt,
        paymentInFlight: watch.paymentInFlight,
      })
    : false;
  useEffect(() => {
    if (!lostCheck) return;
    clearHold(showId);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setHold(null);
    expiredRef.current();
  }, [lostCheck, showId]);

  const create = useCallback(
    async (seatIds: number[], userId: string): Promise<StoredHold> => {
      // The key belongs to this exact set of seats, so a retry of the same
      // request reuses it and a different request gets a new one.
      const action = `hold-${showId}-${[...seatIds].sort((a, b) => a - b).join(",")}`;
      const key = getIdempotencyKey(action);
      const { hold: created, serverDate } = await holds.create({
        showId,
        seatIds,
        userId,
        idempotencyKey: key,
      });
      clearIdempotencyKey(action);
      const stored: StoredHold = {
        token: created.token,
        seatIds: created.seat_ids,
        expiresAtMs: parseServerTime(created.expires_at),
        offsetMs: serverOffsetMs(serverDate, Date.now()),
        createdAtMs: Date.now(),
      };
      saveHold(showId, stored);
      setNow(Date.now());
      setHold(stored);
      return stored;
    },
    [holds, showId],
  );

  const release = useCallback(async () => {
    if (!hold) return;
    await holds.release(hold.token);
    clearHold(showId);
    setHold(null);
  }, [holds, hold, showId]);

  /** The hold is gone (lost or paid): forget it without calling the server. */
  const drop = useCallback(() => {
    clearHold(showId);
    setHold(null);
  }, [showId]);

  const remaining = hold ? remainingMs(hold.expiresAtMs, now, hold.offsetMs) : null;
  return { hold, remaining, create, release, drop };
}
