"use client";

import type { SeatOut, ShowDetailOut } from "@/api/types";
import { blockAllIn, blockFill, levelLabel, priceBands, SOLD_OUT_COLOR } from "@/lib/blocks";
import { dimReason } from "@/lib/bestView";
import { formatInr } from "@/lib/money";
import { blockShape, getVenueLayout } from "@/venues/ipl-bowl";
import { MapUnavailable } from "./states";
import { StadiumMap } from "./StadiumMap";


interface StadiumStepProps {
  show: ShowDetailOut;
  seats: SeatOut[] | undefined;
  together: number;
  onTogether: (n: number) => void;
  budget: number | null;
  onBudget: (paise: number | null) => void;
  hovered: string | null;
  onHover: (code: string | null) => void;
  onOpen: (code: string) => void;
  onFindBest: () => void;
  aside: React.ReactNode; // the Held for you card, when there is one
}

const chip = (on: boolean) =>
  `inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-xl border px-3.5 text-[15px] font-semibold ${
    on ? "border-accent bg-accent text-bg" : "border-line-strong bg-surface-2 text-text"
  }`;

export function StadiumStep(p: StadiumStepProps) {
  const { show, seats, together, budget } = p;
  const layout = getVenueLayout(show.layout_key);
  const bands = priceBands(show.blocks);
  const hoveredBlock = show.blocks.find((b) => b.block_code === p.hovered) ?? null;
  const list = show.blocks
    .filter((b) => b.seats_left > 0)
    .sort((a, b) => (b.best_view_score ?? 0) - (a.best_view_score ?? 0));
  const reasonOf = (code: string) => {
    const b = show.blocks.find((x) => x.block_code === code);
    return b ? dimReason(b, seats, together, budget) : null;
  };

  return (
    <main className="mx-auto flex max-w-[1240px] flex-wrap items-start gap-6 px-6 pb-14 pt-7">
      <section className="flex min-w-0 flex-[999_1_620px] flex-col gap-3.5 rounded-[20px] border border-line bg-surface-1 p-5">
        <h1 className="font-heading text-xl font-semibold">Pick a block</h1>
        {!layout && <MapUnavailable />}
        {layout && (
          <StadiumMap
            layout={layout}
            blocks={show.blocks}
            venueName={show.venue_name}
            mode="interactive"
            hovered={p.hovered}
            onHover={p.onHover}
            onOpen={p.onOpen}
            isDimmedBlock={(b) => reasonOf(b.block_code) !== null}
          />
        )}
        <div data-testid="info-strip" aria-live="polite" className="flex min-h-[52px] flex-wrap items-center gap-4 rounded-[14px] border border-line-strong bg-surface-2 px-4 py-3">
          <div className="flex flex-[1_1_200px] flex-col gap-0.5">
            <span className="text-sm font-bold">
              {hoveredBlock ? `${hoveredBlock.stand_name} · ${levelLabel(hoveredBlock)}` : "Hover or focus a block"}
            </span>
            <span className="text-xs text-muted">
              {!hoveredBlock
                ? "Click a block to see its seats."
                : hoveredBlock.seats_left === 0
                  ? "Sold out"
                  : layout && blockShape(layout, hoveredBlock.block_code)?.straight
                    ? "Straight behind the bowler’s arm"
                    : "Angled view of the pitch"}
            </span>
          </div>
          {hoveredBlock && hoveredBlock.seats_left > 0 && (
            <>
              <span className="text-[13px] text-muted">{hoveredBlock.seats_left} left</span>
              {hoveredBlock.best_view_score !== null && (
                <span className="text-[13px] font-semibold text-warning">View {hoveredBlock.best_view_score}/100</span>
              )}
              <span className="font-heading text-xl font-bold">{formatInr(blockAllIn(hoveredBlock))}</span>
            </>
          )}
        </div>
        <ul aria-label="Price legend" className="flex flex-wrap gap-x-4 gap-y-2 text-[13px] text-muted">
          {bands.map((b) => (
            <li key={b.paise} className="inline-flex items-center gap-2">
              <span aria-hidden="true" className="h-2.5 w-2.5 rounded-[3px]" style={{ background: b.color }} />
              {formatInr(b.paise)}
            </li>
          ))}
          <li className="inline-flex items-center gap-2">
            <span aria-hidden="true" className="h-2.5 w-2.5 rounded-[3px]" style={{ background: SOLD_OUT_COLOR }} />
            Sold out
          </li>
        </ul>
      </section>

      <aside className="flex min-w-[300px] flex-[1_1_340px] flex-col gap-4">
        {p.aside}
        <section className="flex flex-col gap-3.5 rounded-[20px] border border-line bg-surface-1 p-5">
          <h2 className="font-heading text-lg font-semibold">How many sitting together?</h2>
          <div role="group" aria-label="Seats together" className="grid grid-cols-6 gap-2">
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <button key={n} type="button" aria-pressed={together === n} onClick={() => p.onTogether(n)} className={chip(together === n)}>
                {n}
              </button>
            ))}
          </div>
          <span className="text-[13px] leading-normal text-muted">
            Used for Best view and to dim blocks without that many seats side by side. You can still pick any 1–6 seats.
          </span>
          <h3 className="text-sm font-semibold">Budget per ticket (all-in)</h3>
          <div role="group" aria-label="Budget per ticket" className="flex flex-wrap gap-2">
            <button type="button" aria-pressed={budget === null} onClick={() => p.onBudget(null)} className={chip(budget === null)}>
              Any
            </button>
            {bands.map((b) => (
              <button key={b.paise} type="button" aria-pressed={budget === b.paise} onClick={() => p.onBudget(b.paise)} className={chip(budget === b.paise)}>
                Up to {formatInr(b.paise)}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={p.onFindBest}
            disabled={!seats}
            className="mt-1 flex h-[52px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-accent text-[15px] font-bold text-bg hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60"
          >
            Find the best view for {together}
          </button>
          <span className="text-[13px] leading-normal text-muted">
            The view score (0–100) is worked out by the server from height and how central the seat is.
          </span>
        </section>
        <section className="flex flex-col gap-2 rounded-[20px] border border-line bg-surface-1 p-5">
          <h2 className="font-heading text-lg font-semibold">Blocks, best view first</h2>
          <ul aria-label="Blocks, best view first" className="flex flex-col gap-1.5">
            {list.map((b) => {
              const reason = reasonOf(b.block_code);
              return (
                <li key={b.block_code}>
                  <button
                    type="button"
                    onClick={() => p.onOpen(b.block_code)}
                    onMouseEnter={() => p.onHover(b.block_code)}
                    onMouseLeave={() => p.onHover(null)}
                    className={`flex min-h-12 w-full cursor-pointer items-center gap-3 rounded-xl border border-line-strong bg-surface-2 px-3 py-2 text-left text-text ${reason ? "opacity-50" : ""}`}
                  >
                    <span aria-hidden="true" className="h-3.5 w-3.5 shrink-0 rounded-[4px]" style={{ background: blockFill(b, bands) }} />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="truncate text-sm font-semibold">
                        {b.stand_name} · {levelLabel(b)}
                      </span>
                      <span className="text-xs text-muted">
                        {reason === "no_n_together"
                          ? `No ${together} together`
                          : reason === "over_budget"
                            ? "Over budget"
                            : `${b.seats_left} left`}
                      </span>
                    </span>
                    {b.best_view_score !== null && <span className="text-[13px] font-semibold text-warning">★ {b.best_view_score}</span>}
                    <span className="font-heading text-[15px] font-bold">{formatInr(blockAllIn(b))}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      </aside>
    </main>
  );
}
