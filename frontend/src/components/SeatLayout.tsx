"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { SeatOut } from "@/api/types";
import { LAYOUT_H, LAYOUT_W, ROW_LABELS, SEAT_H, SEAT_W, rowLabelPoint, seatPoint } from "@/lib/seatGeometry";
import { NAV_KEYS, nextSeatId, type NavKey, type NavRow } from "@/lib/seatNav";
import { bestViewCut, seatUiState, type SeatUiState } from "@/lib/seatState";
import { PHONE_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { clampZoom, pinchZoom, stepZoom, ZOOM_MAX, ZOOM_MIN, ZOOM_PHONE_DEFAULT } from "@/lib/zoom";

interface SeatLayoutProps {
  seats: SeatOut[]; // one block's seats
  straight: boolean; // straight behind the bowler's arm
  selected: ReadonlySet<number>;
  held: ReadonlySet<number>; // in my live hold
  holdActive: boolean;
  showBest: boolean;
  onSeatClick: (seat: SeatOut, state: SeatUiState) => void;
  onHoverSeat: (seat: SeatOut | null) => void;
}

const CHANGED_MS = 3000;

const STATE_CLASS: Record<SeatUiState, string> = {
  free: "border-[#8A92A3] text-[#8A92A3] bg-transparent",
  best: "border-success text-success bg-[rgba(91,212,154,.16)] text-[11px]",
  restricted: "border-dashed border-danger text-danger bg-transparent",
  held: "border-warning text-warning cursor-not-allowed",
  sold: "border-[#2A2F3A] bg-[#2A2F3A] text-[#2A2F3A] cursor-not-allowed",
  yours: "border-accent bg-accent text-bg",
};

const STATE_WORD: Record<SeatUiState, string> = {
  free: "available",
  best: "available, best view in this block",
  restricted: "available, restricted view",
  held: "held by someone else",
  sold: "sold",
  yours: "yours",
};

const HELD_STRIPES = "repeating-linear-gradient(45deg, #F2C46B 0 3px, #4A3F25 3px 6px)";

export function SeatLayout({
  seats,
  straight,
  selected,
  held,
  holdActive,
  showBest,
  onSeatClick,
  onHoverSeat,
}: SeatLayoutProps) {
  const cut = useMemo(() => bestViewCut(seats), [seats]);
  const rows = useMemo(() => {
    const byRow = new Map<string, SeatOut[]>();
    for (const s of seats) byRow.set(s.row_label ?? "?", [...(byRow.get(s.row_label ?? "?") ?? []), s]);
    const labels = [...byRow.keys()].sort();
    return labels.map((label) => ({
      label,
      index: ROW_LABELS.indexOf(label as (typeof ROW_LABELS)[number]) >= 0
        ? ROW_LABELS.indexOf(label as (typeof ROW_LABELS)[number])
        : labels.indexOf(label),
      seats: (byRow.get(label) as SeatOut[]).sort((a, b) => (a.seat_number ?? 0) - (b.seat_number ?? 0)),
    }));
  }, [seats]);

  // "Just changed": a seat that flipped between polls gets an amber ring.
  const prev = useRef<Map<number, string>>(new Map());
  const [changed, setChanged] = useState<Set<number>>(new Set());
  useEffect(() => {
    const flipped: number[] = [];
    for (const s of seats) {
      const before = prev.current.get(s.id);
      if (before !== undefined && before !== s.status) flipped.push(s.id);
    }
    prev.current = new Map(seats.map((s) => [s.id, s.status]));
    if (flipped.length === 0) return;
    // Seats I picked or held myself are not "changes".
    const timers = setTimeout(() => setChanged(new Set()), CHANGED_MS);
    queueMicrotask(() => setChanged(new Set(flipped)));
    return () => clearTimeout(timers);
  }, [seats]);

  // Zoom (phones): buttons or a two-finger pinch. null = the default for this screen.
  const phone = useMediaQuery(PHONE_QUERY);
  const [zoomChoice, setZoomChoice] = useState<number | null>(null);
  const zoom = zoomChoice ?? (phone ? ZOOM_PHONE_DEFAULT : 1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const pinch = useRef<{ dist: number; zoom: number } | null>(null);
  const hintId = useId();

  // Start in the middle of a zoomed-in layout, not at its left edge.
  useEffect(() => {
    const el = scrollRef.current;
    if (el && phone) el.scrollLeft = Math.max(0, (el.scrollWidth - el.clientWidth) / 2);
  }, [phone]);

  const touchDist = (t: React.TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);

  // Keyboard: one seat is the tab stop (roving tabindex); arrow keys move it.
  const navRows: NavRow[] = useMemo(
    () => rows.map((r) => ({ seats: r.seats.map((seat, i) => ({ id: seat.id, x: seatPoint(r.index, r.seats.length, i).x })) })),
    [rows],
  );
  const firstId = useMemo(
    () => (seats.find((s) => s.status === "available" && rows[0]?.seats.includes(s)) ?? rows[0]?.seats[0])?.id ?? null,
    [seats, rows],
  );
  const [activeRaw, setActive] = useState<number | null>(null);
  const activeId = activeRaw !== null && seats.some((s) => s.id === activeRaw) ? activeRaw : firstId;
  const seatRefs = useRef(new Map<number, HTMLButtonElement>());
  function onSeatKeyDown(e: React.KeyboardEvent, id: number) {
    if (!NAV_KEYS.includes(e.key)) return;
    e.preventDefault();
    const next = nextSeatId(navRows, id, e.key as NavKey);
    if (next !== null) seatRefs.current.get(next)?.focus();
  }

  return (
    <div>
      {phone && (
        <div role="group" aria-label="Zoom the seat layout" className="mb-2 flex items-center justify-end gap-2">
          <span aria-hidden="true" className="mr-1 text-xs text-faint">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            aria-label="Zoom out"
            disabled={zoom <= ZOOM_MIN}
            onClick={() => setZoomChoice(stepZoom(zoom, -1))}
            className="inline-flex size-11 cursor-pointer items-center justify-center rounded-xl border border-line-strong bg-surface-2 text-lg font-bold text-text disabled:opacity-40"
          >
            −
          </button>
          <button
            type="button"
            aria-label="Zoom in"
            disabled={zoom >= ZOOM_MAX}
            onClick={() => setZoomChoice(stepZoom(zoom, 1))}
            className="inline-flex size-11 cursor-pointer items-center justify-center rounded-xl border border-line-strong bg-surface-2 text-lg font-bold text-text disabled:opacity-40"
          >
            +
          </button>
        </div>
      )}
      <p id={hintId} className="sr-only">
        Use the arrow keys to move between seats. Press Enter or Space to select a seat.
      </p>
      <div
        ref={scrollRef}
        data-testid="seat-scroll"
        className="overflow-auto"
        style={{ touchAction: phone ? "pan-x pan-y" : undefined }}
        onTouchStart={(e) => {
          if (phone && e.touches.length === 2) pinch.current = { dist: touchDist(e.touches), zoom };
        }}
        onTouchMove={(e) => {
          if (pinch.current && e.touches.length === 2) {
            setZoomChoice(pinchZoom(pinch.current.zoom, pinch.current.dist, touchDist(e.touches)));
          }
        }}
        onTouchEnd={(e) => {
          if (e.touches.length < 2) pinch.current = null;
        }}
      >
      <div className="relative mx-auto" style={{ width: LAYOUT_W * clampZoom(zoom), height: LAYOUT_H * clampZoom(zoom) }}>
      <div
        data-testid="seat-layout"
        role="group"
        aria-label="Seats in this block"
        aria-describedby={hintId}
        className="absolute left-0 top-0 origin-top-left"
        style={{ width: LAYOUT_W, height: LAYOUT_H, transform: `scale(${zoom})` }}
      >
        <svg aria-hidden="true" width={LAYOUT_W} height={LAYOUT_H} className="absolute inset-0">
          <circle cx="320" cy="-560" r="600" fill="#1C4632" stroke="#3A7A58" strokeWidth="2" />
          {straight && (
            <>
              <rect x="304" y="14" width="32" height="5" rx="1" fill="#CDB98F" />
              <rect x="296" y="26" width="48" height="4" rx="1" fill="#ECEEF2" />
            </>
          )}
          <text x="320" y={straight ? 8 : 20} textAnchor="middle" fill="#A3A9B6" fontSize="10" fontWeight="600" letterSpacing="0.12em">
            {straight ? "PITCH STRAIGHT AHEAD" : "GROUND"}
          </text>
        </svg>
        {rows.map((row) => {
          const lp = rowLabelPoint(row.index, row.seats.length);
          return (
            <span
              key={`label-${row.label}`}
              aria-hidden="true"
              className="absolute text-xs font-semibold text-faint"
              style={{ left: lp.x, top: lp.y }}
            >
              {row.label}
            </span>
          );
        })}
        {rows.flatMap((row) =>
          row.seats.map((seat, i) => {
            const p = seatPoint(row.index, row.seats.length, i);
            const state = seatUiState({ seat, selected, held, showBest, cut });
            const word = STATE_WORD[state];
            const isChanged = changed.has(seat.id) && state !== "yours";
            return (
              <button
                key={seat.id}
                ref={(el) => {
                  if (el) seatRefs.current.set(seat.id, el);
                  else seatRefs.current.delete(seat.id);
                }}
                type="button"
                tabIndex={seat.id === activeId ? 0 : -1}
                onKeyDown={(e) => onSeatKeyDown(e, seat.id)}
                data-seat={`${seat.row_label}${seat.seat_number}`}
                data-state={state}
                aria-label={`Row ${seat.row_label} seat ${seat.seat_number}, ${word}, view ${seat.view_score ?? "unknown"}${seat.restricted_view ? ", restricted by sight screen" : ""}`}
                aria-disabled={state === "held" || state === "sold"}
                aria-pressed={state === "yours"}
                onClick={() => onSeatClick(seat, state)}
                onMouseEnter={() => onHoverSeat(seat)}
                onMouseLeave={() => onHoverSeat(null)}
                onFocus={() => {
                  setActive(seat.id);
                  onHoverSeat(seat);
                }}
                onBlur={() => onHoverSeat(null)}
                className={`absolute flex items-center justify-center rounded-[7px_7px_4px_4px] border-[1.5px] p-0 text-[12px] font-semibold before:absolute before:-inset-2 before:content-[''] after:absolute after:-bottom-[5px] after:h-[2px] after:w-[16px] after:rounded after:bg-current after:content-[''] ${STATE_CLASS[state]}`}
                style={{
                  width: SEAT_W,
                  height: SEAT_H,
                  left: p.x - SEAT_W / 2,
                  top: p.y - SEAT_H / 2,
                  transform: `rotate(${(-p.angle).toFixed(3)}rad)`,
                  background: state === "held" ? HELD_STRIPES : undefined,
                  boxShadow: isChanged
                    ? "0 0 0 3px rgba(242,196,107,.45)"
                    : state === "yours" && holdActive && held.has(seat.id)
                      ? "0 0 0 4px rgba(169,155,255,.3)"
                      : undefined,
                }}
              >
                {state === "yours" ? "✓" : state === "best" ? "★" : state === "held" || state === "sold" ? "" : seat.seat_number}
              </button>
            );
          }),
        )}
      </div>
      </div>
      </div>
    </div>
  );
}

export function SeatLegend() {
  const item = (cls: string, label: string, style?: React.CSSProperties) => (
    <span className="inline-flex items-center gap-2 text-[13px] text-muted">
      <span aria-hidden="true" className={`inline-block h-4 w-[18px] rounded-[5px_5px_3px_3px] border-[1.5px] ${cls}`} style={style} />
      {label}
    </span>
  );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2" aria-label="Seat legend" role="group">
      {item("border-[#8A92A3]", "Free")}
      {item("border-warning", "Held", { background: HELD_STRIPES })}
      {item("border-[#2A2F3A] bg-[#2A2F3A]", "Sold")}
      {item("border-accent bg-accent", "Yours")}
      {item("border-success bg-[rgba(91,212,154,.16)]", "★ Best view")}
      {item("border-dashed border-danger", "Restricted view")}
    </div>
  );
}
