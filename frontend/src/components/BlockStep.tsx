"use client";

import type { BlockOut, SeatOut, ShowDetailOut } from "@/api/types";
import { blockAllIn, levelLabel } from "@/lib/blocks";
import { formatInr } from "@/lib/money";
import { bestViewCut, isBestView, type SeatUiState } from "@/lib/seatState";
import { blockShape, getVenueLayout } from "@/venues/ipl-bowl";
import { SeatLayout, SeatLegend } from "./SeatLayout";
import { Skeleton } from "./states";
import { StadiumMap } from "./StadiumMap";

interface BlockStepProps {
  show: ShowDetailOut;
  block: BlockOut;
  blockSeats: SeatOut[];
  together: number;
  selected: ReadonlySet<number>;
  held: ReadonlySet<number>;
  holdActive: boolean;
  showBest: boolean;
  onShowBest: (on: boolean) => void;
  hoverSeat: SeatOut | null;
  onHoverSeat: (s: SeatOut | null) => void;
  onSeatClick: (s: SeatOut, state: SeatUiState) => void;
  onBestHere: () => void;
  onBack: () => void;
  statusText: string;
  /** True only while the stream is open: shows the green dot. */
  statusLive?: boolean;
  /** The seat map has not arrived yet. */
  seatsLoading?: boolean;
  aside: React.ReactNode; // selection card or Held for you card
  banners: React.ReactNode;
}

export function BlockStep(p: BlockStepProps) {
  const layout = getVenueLayout(p.show.layout_key);
  const straight = layout ? !!blockShape(layout, p.block.block_code)?.straight : false;
  const cut = bestViewCut(p.blockSeats);
  const hs = p.hoverSeat;
  const info = hs
    ? `Row ${hs.row_label} · Seat ${hs.seat_number} · View ${hs.view_score ?? "n/a"}/100` +
      (hs.restricted_view
        ? " · Restricted: the sight screen partly blocks the pitch"
        : isBestView(hs, cut)
          ? " · ★ Best view in this block"
          : "")
    : "Hover a seat to see its view score. ★ marks the top 15% of views in this block: good height and near the middle of the row.";

  return (
    <main className="mx-auto flex max-w-[1240px] flex-wrap items-start gap-6 px-6 pb-14 pt-7">
      <section className="flex min-w-0 flex-[999_1_620px] flex-col gap-3.5 rounded-[20px] border border-line bg-surface-1 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={p.onBack}
            className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-xl border border-line-strong bg-surface-2 px-3 text-sm font-semibold text-text"
          >
            ← All blocks
          </button>
          <div className="flex flex-1 flex-col">
            <h1 className="font-heading text-xl font-semibold">
              {p.block.stand_name} · {levelLabel(p.block)}
            </h1>
            <span className="text-[13px] text-muted">
              {formatInr(blockAllIn(p.block))} all-in · {p.block.seats_left} seats left ·{" "}
              {straight ? "straight behind the bowler’s arm" : "angled view"}
            </span>
          </div>
          <button
            type="button"
            onClick={p.onBestHere}
            disabled={p.holdActive}
            className="inline-flex min-h-11 cursor-pointer items-center rounded-xl bg-accent px-4 text-sm font-bold text-bg hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Best view for {p.together} here
          </button>
        </div>
        {p.banners}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SeatLegend />
          <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 text-[13px] text-muted">
            <input
              type="checkbox"
              role="switch"
              checked={p.showBest}
              onChange={(e) => p.onShowBest(e.target.checked)}
              className="h-4 w-4 accent-[#A99BFF]"
            />
            Highlight best views
          </label>
        </div>
        {p.seatsLoading ? (
          <div role="status" aria-label="Loading seats">
            <Skeleton className="h-[392px]" />
          </div>
        ) : (
        <SeatLayout
          seats={p.blockSeats}
          straight={straight}
          selected={p.selected}
          held={p.held}
          holdActive={p.holdActive}
          showBest={p.showBest}
          onSeatClick={p.onSeatClick}
          onHoverSeat={p.onHoverSeat}
        />
        )}
        <div data-testid="seat-info" aria-live="polite" className="min-h-[52px] rounded-[14px] border border-line-strong bg-surface-2 px-4 py-3 text-sm text-muted">
          {info}
        </div>
        <span className={`flex items-center gap-1.5 text-xs ${p.statusLive ? "text-success" : "text-faint"}`} role="status">
          {p.statusLive && <span aria-hidden className="pulse inline-block size-2 rounded-full bg-success" />}
          {p.statusText}
        </span>
      </section>

      <aside className="flex min-w-[300px] flex-[1_1_340px] flex-col gap-4">
        <section className="flex flex-col gap-3 rounded-[20px] border border-line bg-surface-1 p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-heading text-lg font-semibold">Where you are</h2>
            <span className="text-[13px] font-semibold text-warning">
              {p.block.best_view_score !== null ? `View ${p.block.best_view_score}/100` : ""}
            </span>
          </div>
          {layout && (
            <div className="mx-auto w-full max-w-[260px]">
              <StadiumMap layout={layout} blocks={p.show.blocks} venueName={p.show.venue_name} mode="mini" highlight={p.block.block_code} />
            </div>
          )}
          <button
            type="button"
            onClick={p.onBack}
            className="inline-flex h-11 cursor-pointer items-center justify-center rounded-xl border border-line-strong bg-transparent text-sm font-semibold text-text"
          >
            Change block
          </button>
        </section>
        {p.aside}
      </aside>
    </main>
  );
}
