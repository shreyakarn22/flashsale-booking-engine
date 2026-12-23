"use client";

import Link from "next/link";
import { useState } from "react";
import { useShows } from "@/api/hooks";
import type { ShowOut } from "@/api/types";
import { citiesOf, countText, dateOptions, filterShows } from "@/lib/filters";
import { formatInr } from "@/lib/money";
import { statusView, type Tone } from "@/lib/status";
import { formatMatchWhen } from "@/lib/time";
import { QueryError, Skeleton } from "./states";
import { TeamBadge } from "./TeamBadge";

const TONE: Record<Tone, string> = {
  accent: "bg-accent-soft text-accent-soft-text",
  warning: "bg-warning-bg text-warning",
  success: "bg-success-bg text-success",
  neutral: "bg-surface-2 text-muted",
};

const chip = (on: boolean) =>
  `inline-flex h-11 shrink-0 items-center justify-center rounded-full border px-4 text-sm font-semibold cursor-pointer ${
    on ? "border-accent bg-accent text-bg" : "border-line-strong bg-surface-1 text-text"
  }`;

function MatchCard({ show, now }: { show: ShowOut; now: Date }) {
  const [notified, setNotified] = useState(false);
  const v = statusView(show, now);
  return (
    <article className="flex flex-col gap-4 rounded-[18px] border border-line bg-surface-1 p-5">
      <div className="flex items-center justify-between gap-2">
        <span className={`inline-flex h-[26px] items-center gap-1.5 rounded-full px-2.5 text-xs font-semibold ${TONE[v.tone]}`}>
          {v.live && <span className="pulse h-[7px] w-[7px] rounded-full bg-current" />}
          {v.label}
        </span>
        <span className="text-[13px] text-muted">{formatMatchWhen(show.starts_at)}</span>
      </div>
      <div className="flex items-center gap-3">
        <TeamBadge code={show.home_team} />
        <span className="text-[13px] font-semibold text-muted">vs</span>
        <TeamBadge code={show.away_team} />
        <h2 className="ml-1.5 font-heading text-lg font-semibold leading-tight">{show.name}</h2>
      </div>
      <div className="flex flex-col gap-0.5 text-sm">
        <span>{show.venue_name}</span>
        <span className="text-muted">{show.city}</span>
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-line pt-3.5">
        <div className="flex flex-col">
          <span className="text-xs text-muted">All-in from</span>
          <span className="font-heading text-lg font-semibold">
            {show.min_all_in_paise === null ? "–" : formatInr(show.min_all_in_paise)}
          </span>
        </div>
        {(v.action === "join" || v.action === "book") && (
          <Link href={`/matches/${show.id}`} className="inline-flex h-11 items-center rounded-xl bg-accent px-[18px] text-sm font-semibold text-bg no-underline hover:brightness-110">
            {v.ctaLabel}
          </Link>
        )}
        {v.action === "notify" && (
          <button
            type="button"
            onClick={() => setNotified((n) => !n)}
            className={`h-11 rounded-xl border px-4 text-sm font-semibold ${
              notified ? "border-success bg-success-bg text-success" : "border-accent bg-transparent text-accent-soft-text"
            }`}
          >
            {notified ? "We’ll remind you" : "Notify me"}
          </button>
        )}
        {v.action === "sold_out" && (
          <button type="button" disabled className="h-11 rounded-xl bg-surface-2 px-4 text-sm font-semibold text-muted">
            Sold out
          </button>
        )}
      </div>
    </article>
  );
}

export function MatchesScreen({ now }: { now?: Date }) {
  const { data, error, refetch, isPending } = useShows();
  const [city, setCity] = useState<string | null>(null);
  const [dateKey, setDateKey] = useState<string | null>(null);

  const shows = data ?? [];
  const visible = filterShows(shows, city, dateKey);

  return (
    <main className="mx-auto flex max-w-[1240px] flex-col gap-6 px-6 pb-14 pt-8">
      <div className="flex flex-col gap-1.5">
        <span className="text-xs font-semibold uppercase tracking-[0.14em] text-accent">Cricket · T20 league</span>
        <h1 className="font-heading text-[40px] font-bold leading-tight tracking-tight">Upcoming matches</h1>
        <span className="text-[15px] text-muted">All prices include booking fees. Up to 6 tickets per person.</span>
      </div>

      {isPending && (
        <div role="status" aria-label="Loading matches" className="flex flex-col gap-4">
          <Skeleton className="h-11 w-2/3" />
          <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(340px,1fr))]">
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <Skeleton key={i} className="h-60" />
            ))}
          </div>
        </div>
      )}

      {error && <QueryError error={error} onRetry={() => refetch()} />}

      {data && (
        <>
          <div className="flex flex-col gap-3.5">
            <div role="group" aria-label="City" className="flex flex-wrap gap-2">
              <button type="button" className={chip(city === null)} aria-pressed={city === null} onClick={() => setCity(null)}>
                All cities
              </button>
              {citiesOf(shows).map((c) => (
                <button key={c} type="button" className={chip(city === c)} aria-pressed={city === c} onClick={() => setCity(c)}>
                  {c}
                </button>
              ))}
            </div>
            <div role="group" aria-label="Date" className="flex gap-2 overflow-x-auto pb-1">
              <DateChip label="Any date" dow="Any" day="·" on={dateKey === null} onClick={() => setDateKey(null)} />
              {dateOptions(shows).map((d) => (
                <DateChip key={d.key} label={`${d.dow} ${d.day}`} dow={d.dow} day={d.day} on={dateKey === d.key} onClick={() => setDateKey(d.key)} />
              ))}
            </div>
          </div>
          <span className="text-sm text-muted" aria-live="polite">{countText(visible.length)}</span>
          <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(340px,1fr))]">
            {visible.map((s) => (
              <MatchCard key={s.id} show={s} now={now ?? new Date()} />
            ))}
          </div>
          {visible.length === 0 && (
            <div className="rounded-[18px] border border-dashed border-line-strong p-10 text-center text-muted">
              No matches for this city and date. Try another date.
            </div>
          )}
        </>
      )}
    </main>
  );
}

function DateChip(p: { label: string; dow: string; day: string; on: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={p.label}
      aria-pressed={p.on}
      onClick={p.onClick}
      className={`flex h-16 min-w-[60px] shrink-0 cursor-pointer flex-col items-center justify-center gap-0.5 rounded-[14px] border px-2.5 ${
        p.on ? "border-accent bg-accent text-bg" : "border-line-strong bg-surface-1 text-text"
      }`}
    >
      <span className="text-[11px] uppercase tracking-[0.08em] opacity-80">{p.dow}</span>{" "}
      <span className="font-heading text-xl font-semibold">{p.day}</span>
    </button>
  );
}
