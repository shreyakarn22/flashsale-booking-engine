"use client";

import { useEffect, useRef, useState } from "react";
import { parseServerTime, remainingMs } from "./holdTimer";

/**
 * Time left of the user's turn, from the server's `admitted_until` (corrected
 * by the server/local clock offset, as for holds). Null when there is no
 * deadline. `onEnded` runs once when it reaches zero.
 */
export function useTurnCountdown(admittedUntil: string | null | undefined, offsetMs: number, onEnded: () => void) {
  const untilMs = admittedUntil ? parseServerTime(admittedUntil) : null;
  const [now, setNow] = useState(() => Date.now());
  const endedRef = useRef(onEnded);
  useEffect(() => {
    endedRef.current = onEnded;
  });

  useEffect(() => {
    if (untilMs === null || Number.isNaN(untilMs)) return;
    let fired = false;
    const tick = () => {
      const t = Date.now();
      setNow(t);
      if (!fired && remainingMs(untilMs, t, offsetMs) <= 0) {
        fired = true;
        endedRef.current();
      }
    };
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  }, [untilMs, offsetMs]);

  if (untilMs === null || Number.isNaN(untilMs)) return null;
  return remainingMs(untilMs, now, offsetMs);
}
