"use client";

import type { SeatOut } from "@/api/types";
import { allInPaise, formatInr } from "@/lib/money";
import { MAX_SEATS, seatLabel } from "@/lib/selection";

interface SelectionCardProps {
  seats: SeatOut[]; // picked, not yet held
  onRemove: (id: number) => void;
  onHold: () => void;
  holding: boolean;
  disabledReason: string | null; // e.g. rate limited
}

export function SelectionCard({ seats, onRemove, onHold, holding, disabledReason }: SelectionCardProps) {
  const total = seats.reduce((sum, s) => sum + allInPaise(s), 0);
  const ready = seats.length > 0 && !holding && !disabledReason;
  return (
    <section aria-label="Your seats" className="flex flex-col gap-3.5 rounded-[20px] border border-line bg-surface-1 p-5">
      <h2 className="font-heading text-lg font-semibold">Your seats</h2>
      {seats.length === 0 ? (
        <p className="text-sm text-muted">Tap seats on the map to pick them. You can pick 1 to 6.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {seats.map((s) => (
            <span key={s.id} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-accent-soft pl-3 pr-1 text-[13px] font-semibold text-accent-soft-text">
              {seatLabel(s)} <span className="text-muted">{formatInr(allInPaise(s))}</span>
              <button
                type="button"
                aria-label={`Remove ${seatLabel(s)}`}
                onClick={() => onRemove(s.id)}
                className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-full text-muted hover:text-text"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="flex items-baseline justify-between text-sm text-muted">
        <span>
          {seats.length} seat{seats.length === 1 ? "" : "s"} · up to {MAX_SEATS}
        </span>
        <span className="font-heading text-lg font-bold text-text">{formatInr(total)}</span>
      </div>
      <button
        type="button"
        onClick={onHold}
        disabled={!ready}
        className={`flex h-[52px] items-center justify-center gap-2 rounded-xl border-0 text-[15px] font-bold ${
          ready ? "cursor-pointer bg-accent text-bg hover:brightness-110" : "cursor-not-allowed bg-line-strong text-muted"
        }`}
      >
        {holding ? "Holding seats…" : `Hold ${seats.length || ""} seat${seats.length === 1 ? "" : "s"} for 5 min`.replace("  ", " ")}
      </button>
      {disabledReason && <span className="text-[13px] text-muted">{disabledReason}</span>}
    </section>
  );
}
