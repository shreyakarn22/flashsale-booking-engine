"use client";

import Link from "next/link";
import { useBooking } from "@/api/hooks";
import type { BookingOut } from "@/api/types";
import { errorKind } from "@/api/client";
import { levelLabel } from "@/lib/blocks";
import { formatInr } from "@/lib/money";
import { formatMatchWhen } from "@/lib/time";
import { bookingIcs, orderSeatLabel, sortOrderSeats } from "@/lib/ticket";
import { QrCode } from "./QrCode";
import { ServerError, Skeleton } from "./states";
import { TeamBadge } from "./TeamBadge";

function downloadIcs(b: BookingOut) {
  const blob = new Blob([bookingIcs(b, new Date().toISOString())], { type: "text/calendar;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "flashsale-ticket.ics";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function TicketScreen({ id }: { id: string }) {
  const q = useBooking(id);

  if (q.isPending) {
    return <Skeleton className="mx-auto mt-10 h-[520px] max-w-[760px]" />;
  }
  if (q.error || !q.data) {
    if (errorKind(q.error) === "not_found") {
      return (
        <div className="mx-auto mt-10 flex max-w-md flex-col items-center gap-3 rounded-2xl border border-line-strong bg-surface-1 p-8 text-center">
          <h2 className="font-heading text-xl font-semibold">Booking not found</h2>
          <p className="text-sm text-muted">We couldn&apos;t find that booking. Check the link, or go back to the matches.</p>
          <Link href="/" className="mt-2 inline-flex h-11 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-bg no-underline">
            Back to matches
          </Link>
        </div>
      );
    }
    return <div className="mt-10"><ServerError onRetry={() => q.refetch()} /></div>;
  }

  const b = q.data;
  const seats = sortOrderSeats(b.seats);
  const blocks = [...new Set(seats.map((s) => s.block_code))];
  const first = seats[0];
  const blockName = first?.stand_name
    ? `${first.stand_name}${first.level ? ` · ${levelLabel({ level: first.level } as never)}` : ""}`
    : (first?.block_code ?? "");
  const where = [b.match.venue_name, b.match.city].filter(Boolean).join(", ");

  return (
    <main className="mx-auto flex max-w-[760px] flex-col items-center gap-6 px-6 py-10">
      <div className="pop flex size-16 items-center justify-center rounded-full bg-success-bg text-success" aria-hidden="true">
        <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 13l4 4L19 7" />
        </svg>
      </div>
      <div className="flex flex-col items-center gap-1.5 text-center">
        <h1 className="font-heading text-3xl font-bold">You&apos;re going!</h1>
        <p className="text-muted">Booking confirmed. Show this QR code at the gate.</p>
      </div>

      <section aria-label="Ticket" className="flex w-full flex-wrap gap-6 rounded-[20px] border border-line bg-surface-1 p-6">
        <div className="flex min-w-[240px] flex-[1_1_300px] flex-col gap-4">
          <div className="flex items-center gap-2">
            <TeamBadge code={b.match.home_team} size={44} />
            <TeamBadge code={b.match.away_team} size={44} />
          </div>
          <div>
            <h2 className="font-heading text-xl font-bold">{b.match.name}</h2>
            <p className="text-sm text-muted">{formatMatchWhen(b.match.starts_at)}</p>
            <p className="text-sm text-muted">{where}</p>
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-[13px] text-muted">{blocks.length > 1 ? "Blocks" : "Block"}</span>
            <span className="font-semibold">{blocks.length > 1 ? blocks.join(", ") : blockName}</span>
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-[13px] text-muted">Seats</span>
            <ul aria-label="Your seats" className="m-0 flex list-none flex-col gap-1 p-0 font-semibold">
              {seats.map((s) => (
                <li key={s.seat_id}>
                  {blocks.length > 1 && s.block_code ? `${s.block_code} · ` : ""}
                  {orderSeatLabel(s)}
                </li>
              ))}
            </ul>
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-[13px] text-muted">Paid</span>
            <span className="font-heading text-2xl font-bold">{b.total_paise === null ? "—" : formatInr(b.total_paise)}</span>
          </div>
          <div className="flex flex-col gap-1.5">
            <span className="text-[13px] text-muted">Booking ID</span>
            <span className="break-all font-mono text-[13px]">{b.id}</span>
          </div>
        </div>
        <div className="flex flex-[0_0_auto] flex-col items-center gap-3">
          <QrCode payload={b.qr_payload} />
        </div>
      </section>

      <div className="flex flex-wrap justify-center gap-3">
        <button
          type="button"
          onClick={() => downloadIcs(b)}
          className="inline-flex h-12 cursor-pointer items-center rounded-xl border border-line-strong bg-surface-2 px-5 text-sm font-semibold text-text"
        >
          Add to calendar
        </button>
        <Link href="/" className="inline-flex h-12 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-bg no-underline">
          Back to matches
        </Link>
      </div>
    </main>
  );
}
