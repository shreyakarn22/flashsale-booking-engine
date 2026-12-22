"use client";

import Link from "next/link";
import type { BlockOut, SeatOut } from "@/api/types";
import { formatClock, timerProgress, timerTone } from "@/lib/holdTimer";
import { allInPaise, formatInr } from "@/lib/money";
import { levelLabel } from "@/lib/blocks";
import { seatLabel } from "@/lib/selection";

const TONE = {
  normal: { text: "text-accent", bar: "bg-accent" },
  warning: { text: "text-warning", bar: "bg-warning" },
  danger: { text: "text-danger", bar: "bg-danger" },
} as const;

interface HeldCardProps {
  seats: SeatOut[]; // my held seats
  block: BlockOut | null;
  remainingMs: number;
  payHref?: string; // omit on the pay step
  onRelease: () => void;
  releasing: boolean;
}

export function HeldCard({ seats, block, remainingMs, payHref, onRelease, releasing }: HeldCardProps) {
  const tone = timerTone(remainingMs);
  const total = seats.reduce((sum, s) => sum + allInPaise(s), 0);
  return (
    <section
      aria-label="Held for you"
      className="flex flex-col gap-3.5 rounded-[20px] border border-accent/50 bg-surface-2 p-5"
    >
      <span className="text-[13px] text-muted">Held for you</span>
      <div
        data-testid="hold-timer"
        data-tone={tone}
        role="timer"
        aria-label={`${formatClock(remainingMs)} left to pay`}
        className={`font-heading text-[44px] font-bold leading-none ${TONE[tone].text}`}
      >
        {formatClock(remainingMs)}
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
        <div
          className={`h-full rounded-full ${TONE[tone].bar}`}
          style={{ width: `${timerProgress(remainingMs) * 100}%` }}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        {seats.map((s) => (
          <span
            key={s.id}
            className="inline-flex h-9 items-center gap-2 rounded-full bg-accent-soft px-3 text-[13px] font-semibold text-accent-soft-text"
          >
            {seatLabel(s)} <span className="text-muted">{formatInr(allInPaise(s))}</span>
          </span>
        ))}
      </div>
      <div className="flex items-baseline justify-between text-sm text-muted">
        <span>
          {block ? `${block.stand_name} · ${levelLabel(block)} · ` : ""}
          {seats.length} of 6 seats
        </span>
        <span className="font-heading text-lg font-bold text-text">{formatInr(total)}</span>
      </div>
      {payHref && (
        <Link
          href={payHref}
          className="flex h-[52px] items-center justify-center rounded-xl bg-accent text-[15px] font-bold text-bg no-underline hover:brightness-110"
        >
          Pay {formatInr(total)}
        </Link>
      )}
      <button
        type="button"
        onClick={onRelease}
        disabled={releasing}
        className="inline-flex h-11 cursor-pointer items-center justify-center rounded-xl border border-line-strong bg-transparent text-sm font-semibold text-text disabled:opacity-60"
      >
        {releasing ? "Releasing…" : "Release seats"}
      </button>
    </section>
  );
}
