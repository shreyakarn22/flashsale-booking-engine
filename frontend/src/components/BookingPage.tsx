"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useAdmission, useLiveSeatMap, useShow } from "@/api/hooks";
import type { SeatOut } from "@/api/types";
import { describeRun, findBestAcrossBlocks, findBestRun } from "@/lib/bestView";
import { levelLabel } from "@/lib/blocks";
import { mapHoldError } from "@/lib/errors";
import { getUserId } from "@/lib/identity";
import { lostSeats, MAX_SEATS, nearestFreeSeat, seatLabel, toggleSeat } from "@/lib/selection";
import type { SeatUiState } from "@/lib/seatState";
import { seatStatusText } from "@/lib/seatStream";
import { useHold } from "@/lib/useHold";
import { useOnline } from "@/lib/useOnline";
import { BlockStep } from "./BlockStep";
import { HeldCard } from "./HeldCard";
import { SelectionCard } from "./SelectionCard";
import { StadiumStep } from "./StadiumStep";
import { HeldSkeleton, QueryError, Skeleton } from "./states";
import { useToasts } from "./Toasts";
import { ErrorStrip, WarningStrip } from "./WarningStrip";

const EMPTY: SeatOut[] = [];
export const EXPIRED_TOAST = "Your 5-minute hold ended, so the seats went back on sale.";

export function BookingPage({ id }: { id: number }) {
  const router = useRouter();
  const toasts = useToasts();
  const online = useOnline();
  const show = useShow(id);
  const map = useLiveSeatMap(id);
  const [userId] = useState(() => getUserId());

  const [step, setStep] = useState<"stadium" | "block">("stadium");
  const [blockCode, setBlockCode] = useState<string | null>(null);
  const [together, setTogether] = useState(2);
  const [budget, setBudget] = useState<number | null>(null);
  const [rawSelected, setSelected] = useState<number[]>([]);
  const [showBest, setShowBest] = useState(true);
  const [hoverSeat, setHoverSeat] = useState<SeatOut | null>(null);
  const [hoverBlock, setHoverBlock] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [holding, setHolding] = useState(false);
  const [releasing, setReleasing] = useState(false);
  const [retryAfter, setRetryAfter] = useState<number | null>(null);
  const holdBlock = useRef<string | null>(null);

  const { hold, remaining, create, release } = useHold(
    id,
    () => {
      // Expiry (countdown or the seat map): back to the block, selection
      // cleared, the spec's toast.
      setSelected([]);
      setStep("block");
      setBlockCode((c) => holdBlock.current ?? c);
      toasts.push(EXPIRED_TOAST);
      void map.refetch();
    },
    {
      seats: map.data?.seats,
      holdsKnown: map.data?.holds_known ?? true,
      updatedAtMs: map.dataUpdatedAt,
      paymentInFlight: false,
    },
  );

  const waitingRoomOn = show.data ? show.data.waiting_count !== null : false;
  const admission = useAdmission(id, userId, waitingRoomOn && !hold);
  const notAdmitted =
    admission.data?.status === "waiting" ||
    (admission.error as { status?: number } | null)?.status === 404;
  useEffect(() => {
    if (notAdmitted) router.replace(`/matches/${id}/queue`);
  }, [notAdmitted, id, router]);

  const seats = map.data?.seats ?? EMPTY;
  const holdsKnown = map.data?.holds_known ?? true;
  const heldSet = useMemo(() => new Set(hold?.seatIds ?? []), [hold]);
  const heldSeats = useMemo(() => seats.filter((s) => heldSet.has(s.id)), [seats, heldSet]);

  // A hold restored after a refresh opens straight onto its block.
  useEffect(() => {
    if (!hold || holdBlock.current || heldSeats.length === 0) return;
    holdBlock.current = heldSeats[0].block_code;
    setBlockCode(holdBlock.current);
    setStep("block");
  }, [hold, heldSeats]);

  // A seat I picked (not held) that someone else took drops out of the
  // selection (derived, not stored), and one toast offers a neighbour.
  const lost = useMemo(
    () => (map.data ? lostSeats(rawSelected, map.data.seats) : EMPTY),
    [rawSelected, map.data],
  );
  const selected = useMemo(
    () => rawSelected.filter((sid) => !lost.some((l) => l.id === sid)),
    [rawSelected, lost],
  );
  const selSet = useMemo(() => new Set(selected), [selected]);
  const lostKey = lost.map((l) => l.id).join(",");
  useEffect(() => {
    if (!lostKey) return;
    offerNeighbour(lost[0], `Someone just took ${lost.map(seatLabel).join(", ")}.`, selSet);
    // Runs once per new set of lost seats.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lostKey]);

  if (show.isPending) return <BookingSkeleton />;
  if (show.error || !show.data) {
    return (
      <div className="mx-auto max-w-[1240px] px-6 py-16">
        <QueryError error={show.error} onRetry={() => show.refetch()} />
      </div>
    );
  }
  const data = show.data;
  const block = data.blocks.find((b) => b.block_code === blockCode) ?? null;
  const blockSeats = block ? seats.filter((s) => s.block_code === block.block_code) : EMPTY;
  const pickedSeats = selected.map((sid) => seats.find((s) => s.id === sid)).filter((s): s is SeatOut => !!s);

  function offerNeighbour(taken: SeatOut, lead: string, picked: ReadonlySet<number>) {
    const near = nearestFreeSeat(seats, taken, picked);
    if (!near) {
      toasts.push(lead);
      return;
    }
    toasts.push(`${lead} ${seatLabel(near)} next to it is free.`, {
      label: `Take ${seatLabel(near)}`,
      onClick: () =>
        setSelected((sel) => (sel.includes(near.id) || sel.length >= MAX_SEATS ? sel : [...sel, near.id])),
    });
  }

  function openBlock(code: string) {
    const b = data.blocks.find((x) => x.block_code === code);
    if (!b) return;
    if (b.seats_left === 0) {
      toasts.push(`${b.stand_name} · ${levelLabel(b)} is sold out.`);
      return;
    }
    if (code !== blockCode && !hold) setSelected([]);
    setBlockCode(code);
    setStep("block");
  }

  function findBest() {
    const run = findBestAcrossBlocks(seats, data.blocks, together, budget);
    if (!run) {
      toasts.push(`No ${together} seats side by side in this budget. Try fewer seats or a higher budget.`);
      return;
    }
    const b = data.blocks.find((x) => x.block_code === run.blockCode);
    if (!b) return;
    setBlockCode(run.blockCode);
    setStep("block");
    setSelected(run.seatIds);
    toasts.push(`Best view for ${together}: ${describeRun(run, b.stand_name, levelLabel(b))}`);
  }

  function bestHere() {
    if (!block) return;
    const run = findBestRun(blockSeats, together);
    if (!run) {
      toasts.push(`No ${together} seats side by side here. Try fewer seats or another block.`);
      return;
    }
    setSelected(run.seatIds);
    toasts.push(`Best view for ${together}: ${describeRun(run, block.stand_name, levelLabel(block))}`);
  }

  function onSeatClick(seat: SeatOut, state: SeatUiState) {
    if (hold) {
      toasts.push("Release your held seats first if you want to choose different ones.");
      return;
    }
    if (state === "held" || state === "sold") {
      offerNeighbour(seat, `${seatLabel(seat)} is taken.`, selSet);
      return;
    }
    const result = toggleSeat(selected, seat.id);
    if (result.rejected === "limit") toasts.push("You can hold up to 6 seats per booking.");
    setSelected(result.selected);
  }

  async function holdNow() {
    if (selected.length === 0 || holding) return;
    setHolding(true);
    setNotice(null);
    try {
      await create(selected, userId);
      holdBlock.current = blockCode;
      setSelected([]);
      void map.refetch();
    } catch (err) {
      const f = mapHoldError(err);
      if (f.kind === "taken") {
        const gone = seats.filter((s) => f.seatIds.includes(s.id));
        setSelected((sel) => sel.filter((sid) => !f.seatIds.includes(sid)));
        const names = gone.map(seatLabel).join(", ");
        setNotice(
          names
            ? `Seat${gone.length === 1 ? "" : "s"} ${names} ${gone.length === 1 ? "was" : "were"} just taken. Nothing was held; the rest of your picks are still here.`
            : "Some seats were just taken. Nothing was held.",
        );
        if (gone[0]) offerNeighbour(gone[0], `Someone just took ${names}.`, selSet);
        void map.refetch();
      } else if (f.kind === "not_admitted") {
        toasts.push(f.message);
        router.push(`/matches/${id}/queue`);
      } else if (f.kind === "expired") {
        setSelected([]);
        toasts.push(f.message);
      } else if (f.kind === "rate_limited") {
        setNotice(f.message);
        if (f.retryAfterSeconds) {
          setRetryAfter(f.retryAfterSeconds);
          setTimeout(() => setRetryAfter(null), f.retryAfterSeconds * 1000);
        }
      } else {
        setNotice(f.message);
      }
    } finally {
      setHolding(false);
    }
  }

  async function releaseNow() {
    setReleasing(true);
    try {
      await release();
      setSelected([]);
      toasts.push("Seats released. They are back on sale.");
      void map.refetch();
    } catch (err) {
      setNotice(mapHoldError(err).message);
    } finally {
      setReleasing(false);
    }
  }

  const heldCard =
    hold && remaining !== null ? (
      map.isPending ? (
        <HeldSkeleton />
      ) : (
      <HeldCard
        seats={heldSeats}
        block={data.blocks.find((b) => b.block_code === (heldSeats[0]?.block_code ?? "")) ?? null}
        remainingMs={remaining}
        payHref={`/matches/${id}/pay`}
        onRelease={releaseNow}
        releasing={releasing}
      />
      )
    ) : null;

  const banners = (
    <>
      {!online && <ErrorStrip>You are offline. Seat info may be out of date, and holds will not work until you reconnect.</ErrorStrip>}
      {map.data && !holdsKnown && (
        <WarningStrip>Seat holds temporarily unavailable. Seats held by other people may look free. Holding may fail.</WarningStrip>
      )}
      {map.error && !map.data && <ErrorStrip>Can&apos;t load the seat map. Retrying every 3 s.</ErrorStrip>}
      {notice && <ErrorStrip>{notice}</ErrorStrip>}
    </>
  );
  const hasBanner =
    !online || !!notice || (!!map.data && !holdsKnown) || (!!map.error && !map.data);
  const statusText = seatStatusText(map.streamStatus, map.isError);

  if (step === "block" && block) {
    return (
      <BlockStep
        show={data}
        block={block}
        blockSeats={blockSeats}
        together={together}
        selected={selSet}
        held={heldSet}
        holdActive={!!hold}
        showBest={showBest}
        onShowBest={setShowBest}
        hoverSeat={hoverSeat}
        onHoverSeat={setHoverSeat}
        onSeatClick={onSeatClick}
        onBestHere={bestHere}
        onBack={() => setStep("stadium")}
        statusText={statusText}
        statusLive={map.streamStatus === "live"}
        seatsLoading={map.isPending}
        banners={banners}
        aside={
          heldCard ?? (
            <SelectionCard
              seats={pickedSeats}
              onRemove={(sid) => setSelected((sel) => sel.filter((x) => x !== sid))}
              onHold={holdNow}
              holding={holding}
              disabledReason={retryAfter ? `Too many tries. Try again in ${retryAfter} s.` : null}
            />
          )
        }
      />
    );
  }

  return (
    <>
      {hasBanner && <div className="mx-auto flex max-w-[1240px] flex-col gap-3 px-6 pt-5">{banners}</div>}
      <StadiumStep
        show={data}
        seats={map.data?.seats}
        together={together}
        onTogether={setTogether}
        budget={budget}
        onBudget={setBudget}
        hovered={hoverBlock}
        onHover={setHoverBlock}
        onOpen={openBlock}
        onFindBest={findBest}
        aside={heldCard}
      />
    </>
  );
}

export function BookingSkeleton() {
  return (
    <div role="status" aria-label="Loading seats" className="mx-auto flex max-w-[1240px] flex-wrap gap-6 px-6 py-8">
      <Skeleton className="h-[520px] flex-[999_1_620px]" />
      <Skeleton className="h-[420px] flex-[1_1_340px]" />
    </div>
  );
}
