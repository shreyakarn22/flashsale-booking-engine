"use client";

import Link from "next/link";
import { useState } from "react";
import { useQueueStats, useShow } from "@/api/hooks";
import type { BlockOut, ShowDetailOut } from "@/api/types";
import { blockAllIn, levelLabel, priceBands } from "@/lib/blocks";
import { formatInr } from "@/lib/money";
import { statusView } from "@/lib/status";
import { formatMatchWhen } from "@/lib/time";
import { blockShape, getVenueLayout } from "@/venues/ipl-bowl";
import { StadiumMap } from "./StadiumMap";
import { QueryError, Skeleton } from "./states";
import { TeamBadge } from "./TeamBadge";

// The API does not send layout_key yet; every seeded venue uses this layout.
const LAYOUT_KEY = "ipl-bowl";
const count = new Intl.NumberFormat("en-IN");

export function MatchPage({ id, now }: { id: number; now?: Date }) {
  const show = useShow(id);
  const waitingRoomOn = show.data ? show.data.waiting_count !== null : false;
  const stats = useQueueStats(id, waitingRoomOn);

  if (show.isPending) return <MatchSkeleton />;
  if (show.error || !show.data) {
    return (
      <div className="mx-auto max-w-[1240px] px-6 py-16">
        <QueryError error={show.error} onRetry={() => show.refetch()} />
      </div>
    );
  }
  return (
    <MatchView
      show={show.data}
      waiting={stats.data?.waiting_count ?? show.data.waiting_count}
      admitPerSecond={stats.data?.admit_per_second ?? null}
      now={now ?? new Date()}
    />
  );
}

export function MatchSkeleton() {
  return (
    <div role="status" aria-label="Loading match" className="mx-auto flex max-w-[1240px] flex-col gap-6 px-6 py-8">
      <Skeleton className="h-32" />
      <div className="flex flex-wrap gap-6">
        <Skeleton className="h-[520px] flex-[999_1_620px]" />
        <Skeleton className="h-[320px] flex-[1_1_340px]" />
      </div>
    </div>
  );
}

function MatchView(props: { show: ShowDetailOut; waiting: number | null; admitPerSecond: number | null; now: Date }) {
  const { show, waiting, admitPerSecond, now } = props;
  const [priceFilter, setPriceFilter] = useState<number | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  const layout = getVenueLayout(LAYOUT_KEY);
  const bands = priceBands(show.blocks);
  const hoveredBlock = show.blocks.find((b) => b.block_code === hovered) ?? null;
  const v = statusView(show, now);
  const feePercent = show.booking_fee_bps / 100;
  const straightStands = layout
    ? [...new Set(show.blocks.filter((b) => blockShape(layout, b.block_code)?.straight).map((b) => b.stand_name))]
    : [];

  return (
    <>
      <section className="border-b border-line bg-header">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-end justify-between gap-6 px-6 pb-8 pt-7">
          <div className="flex flex-col gap-3">
            <div className="flex items-center gap-3">
              <TeamBadge code={show.home_team} size={52} />
              <span className="font-semibold text-muted">vs</span>
              <TeamBadge code={show.away_team} size={52} />
            </div>
            <h1 className="font-heading text-[44px] font-bold leading-[1.05] tracking-tight">{show.name}</h1>
            <span className="text-[15px] text-muted">
              {show.venue_name}, {show.city} · {formatMatchWhen(show.starts_at)}
            </span>
          </div>
          {show.waiting_count !== null && (
            <span className="inline-flex h-8 items-center gap-2 rounded-full bg-accent-soft px-3 text-[13px] font-semibold text-accent-soft-text">
              <span className="pulse h-2 w-2 rounded-full bg-accent-soft-text" />
              High demand · waiting room is on
            </span>
          )}
        </div>
      </section>

      <main className="mx-auto flex max-w-[1240px] flex-wrap items-start gap-6 px-6 pb-14 pt-7">
        <section className="flex min-w-0 flex-[999_1_620px] flex-col gap-3.5 rounded-[20px] border border-line bg-surface-1 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-heading text-xl font-semibold">Stands and prices</h2>
            <span className="text-[13px] text-muted">All-in, including booking fee</span>
          </div>
          <div role="group" aria-label="Filter by price" className="flex flex-wrap gap-2">
            <PriceChip label="All prices" on={priceFilter === null} onClick={() => setPriceFilter(null)} />
            {bands.map((b) => (
              <PriceChip key={b.paise} label={formatInr(b.paise)} color={b.color} on={priceFilter === b.paise} onClick={() => setPriceFilter(b.paise)} />
            ))}
          </div>
          {layout && (
            <StadiumMap
              layout={layout}
              blocks={show.blocks}
              venueName={show.venue_name}
              priceFilter={priceFilter}
              hovered={hovered}
              onHover={setHovered}
            />
          )}
          <InfoStrip block={hoveredBlock} straight={hoveredBlock && layout ? !!blockShape(layout, hoveredBlock.block_code)?.straight : false} />
          <span className="text-[13px] leading-normal text-muted">
            {straightStands.length > 0 && `Best views are straight behind the bowler’s arm (${straightStands.join(" and ")}). `}
            Upper levels see the whole field; lower levels are closer to the action.
          </span>
        </section>

        <aside className="flex min-w-[300px] flex-[1_1_340px] flex-col gap-4">
          <div className="flex flex-col gap-4 rounded-[20px] border border-line-strong bg-surface-2 p-6">
            {show.waiting_count !== null ? (
              <>
                <span className="text-[13px] text-muted">Waiting room</span>
                <div className="flex items-baseline gap-2">
                  <span className="font-heading text-4xl font-bold">{count.format(waiting ?? 0)}</span>
                  <span className="text-muted">fans in line</span>
                </div>
                <span className="text-sm leading-normal text-muted">
                  {admitPerSecond !== null && `We let ${admitPerSecond} fans in every second. `}
                  Your place is fixed the moment you join: refreshing or opening more tabs won’t move you forward or back.
                </span>
              </>
            ) : (
              <>
                <span className="text-[13px] text-muted">Tickets</span>
                <span className="font-heading text-3xl font-bold">{v.label}</span>
                <span className="text-sm leading-normal text-muted">There is no waiting room for this match.</span>
              </>
            )}
            <Cta action={v.action} label={v.ctaLabel} showId={show.id} />
            <span className="text-center text-[13px] text-muted">
              {show.seats_left} of {show.seats_total} seats left
            </span>
          </div>
          <div className="flex flex-col gap-3 rounded-[20px] border border-line bg-surface-1 p-6">
            <h2 className="font-heading text-lg font-semibold">Before you book</h2>
            <ul className="flex list-disc flex-col gap-2 pl-[18px] text-sm leading-normal text-[#C5CAD3]">
              <li>Up to 6 tickets per person, seated together if available.</li>
              <li>Seats are held for 5 minutes while you pay.</li>
              <li>Prices shown include the {feePercent}% booking fee.</li>
              <li>Tickets are non-refundable. Your QR ticket appears in My bookings.</li>
            </ul>
          </div>
        </aside>
      </main>
    </>
  );
}

function Cta({ action, label, showId }: { action: string; label: string; showId: number }) {
  const base = "flex h-[52px] items-center justify-center rounded-[14px] text-base font-bold";
  if (action === "join") {
    return <Link href={`/matches/${showId}/queue`} className={`${base} bg-accent text-bg no-underline hover:brightness-110`}>{label}</Link>;
  }
  if (action === "book") {
    return <Link href={`/matches/${showId}/book`} className={`${base} bg-accent text-bg no-underline hover:brightness-110`}>{label}</Link>;
  }
  return <button type="button" disabled className={`${base} bg-surface-3 text-muted`}>{label}</button>;
}

function PriceChip(p: { label: string; color?: string; on: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={p.on}
      onClick={p.onClick}
      className={`inline-flex h-11 cursor-pointer items-center gap-2 rounded-full border px-3.5 text-sm font-semibold text-text ${
        p.on ? "border-accent bg-accent-soft" : "border-line-strong bg-surface-1"
      }`}
    >
      {p.color && <span aria-hidden="true" className="h-2.5 w-2.5 rounded-[3px]" style={{ background: p.color }} />}
      {p.label}
    </button>
  );
}

function InfoStrip({ block, straight }: { block: BlockOut | null; straight: boolean }) {
  const sold = block?.seats_left === 0;
  return (
    <div data-testid="info-strip" aria-live="polite" className="flex min-h-[52px] flex-wrap items-center gap-4 rounded-[14px] border border-line-strong bg-surface-2 px-4 py-3">
      <div className="flex flex-[1_1_200px] flex-col gap-0.5">
        <span className="text-sm font-bold">
          {block ? `${block.stand_name} · ${levelLabel(block)}` : "Hover a block"}
        </span>
        <span className="text-xs text-muted">
          {!block ? "See its price and view score." : sold ? "Sold out" : straight ? "Straight behind the bowler’s arm" : "Angled view of the pitch"}
        </span>
      </div>
      {block && !sold && (
        <>
          {block.best_view_score !== null && (
            <span className="text-[13px] font-semibold text-warning">View {block.best_view_score}/100</span>
          )}
          <span className="font-heading text-xl font-bold">{formatInr(blockAllIn(block))}</span>
        </>
      )}
    </div>
  );
}
