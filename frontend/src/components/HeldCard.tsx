"use client";

import Link from "next/link";
import { useId, useState } from "react";
import type { BlockOut, SeatOut } from "@/api/types";
import { formatClock, timerProgress, timerTone } from "@/lib/holdTimer";
import { allInPaise, formatInr } from "@/lib/money";
import { levelLabel } from "@/lib/blocks";
import { seatLabel } from "@/lib/selection";
import { PHONE_QUERY, useMediaQuery } from "@/lib/useMediaQuery";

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
  const phone = useMediaQuery(PHONE_QUERY);
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  const tone = timerTone(remainingMs);
  const total = seats.reduce((sum, s) => sum + allInPaise(s), 0);

  if (phone) {
    // Under 768 px the card is a bottom sheet: timer and Pay always in reach.
    const payLink = payHref ? (
      <Link
        href={payHref}
        className="flex h-11 flex-1 items-center justify-center rounded-xl bg-accent px-4 text-[15px] font-bold text-bg no-underline"
      >
        Pay {formatInr(total)}
      </Link>
    ) : null;
    return (
      <>
        <div aria-hidden="true" data-testid="sheet-spacer" className="h-28" />
        <section
          aria-label="Held for you"
          data-variant="sheet"
          className="fixed inset-x-0 bottom-0 z-40 flex max-h-[80vh] flex-col gap-3 overflow-y-auto rounded-t-[20px] border border-b-0 border-accent/50 bg-surface-3 px-4 pb-4 pt-3 shadow-[0_-8px_24px_rgba(0,0,0,.45)]"
        >
          <div className="flex items-center gap-3">
            <div
              data-testid="hold-timer"
              data-tone={tone}
              role="timer"
              aria-label={`${formatClock(remainingMs)} left to pay`}
              className={`font-heading text-[28px] font-bold leading-none ${TONE[tone].text}`}
            >
              {formatClock(remainingMs)}
            </div>
            <span className="text-[13px] text-muted">
              {seats.length} {seats.length === 1 ? "seat" : "seats"} held
            </span>
            {payLink}
            <button
              type="button"
              aria-expanded={open}
              aria-controls={detailsId}
              onClick={() => setOpen((o) => !o)}
              className="ml-auto inline-flex h-11 cursor-pointer items-center rounded-xl border border-line-strong bg-transparent px-3 text-[13px] font-semibold text-text"
            >
              {open ? "Hide details" : "Show details"}
            </button>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
            <div className={`h-full rounded-full ${TONE[tone].bar}`} style={{ width: `${timerProgress(remainingMs) * 100}%` }} />
          </div>
          {open && (
            <div id={detailsId} className="flex flex-col gap-3">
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
              <button
                type="button"
                onClick={onRelease}
                disabled={releasing}
                className="inline-flex h-11 cursor-pointer items-center justify-center rounded-xl border border-line-strong bg-transparent text-sm font-semibold text-text disabled:opacity-60"
              >
                {releasing ? "Releasing…" : "Release seats"}
              </button>
            </div>
          )}
        </section>
      </>
    );
  }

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
