"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/api/client";
import { useJoinQueue, useQueuePosition, useQueueStats, useShow } from "@/api/hooks";
import { formatClock, timerTone } from "@/lib/holdTimer";
import { getUserId } from "@/lib/identity";
import { etaSeconds, formatEta, peopleBehind, queueProgress } from "@/lib/queueEta";
import { QueryError, Skeleton } from "./states";
import { ErrorStrip } from "./WarningStrip";
import { useOnline } from "@/lib/useOnline";
import { useTurnCountdown } from "@/lib/useTurnCountdown";

const count = new Intl.NumberFormat("en-IN");
const TURN_TONE = { normal: "text-text", warning: "text-warning", danger: "text-danger" } as const;

export function WaitingRoom({ id }: { id: number }) {
  const router = useRouter();
  const online = useOnline();
  const show = useShow(id);
  const waitingRoomOn = show.data ? show.data.waiting_count !== null : false;
  const soldOut = show.data ? show.data.seats_left === 0 : false;
  const [userId] = useState(() => getUserId());
  const active = !!show.data && waitingRoomOn && !soldOut;

  const join = useJoinQueue(id, userId, active);
  const position = useQueuePosition(id, userId, join.isSuccess);
  const stats = useQueueStats(id, active);

  // Shows without a waiting room go straight to seat picking.
  useEffect(() => {
    if (show.data && !waitingRoomOn) router.replace(`/matches/${id}/book`);
  }, [show.data, waitingRoomOn, id, router]);

  // The server forgot us (admission lapsed or queue cleared): join again.
  const lost = position.error instanceof ApiError && position.error.status === 404;
  useEffect(() => {
    // Join again, then restart the position polling (it stopped at "admitted").
    if (lost) void join.refetch().then(() => position.refetch());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lost]);

  // Where we started, for the progress bar.
  // After a 404 the position query still holds its old "admitted" answer; do not trust it.
  const current = (lost ? join.data : (position.data ?? join.data)) ?? null;
  const [start, setStart] = useState<number | null>(null);
  if (start === null && current?.status === "waiting" && current.position) {
    setStart(current.position); // allowed during render: it is this component's own state
  }

  // The turn has a deadline. When it passes, ask the server once: if the
  // admission lapsed it answers 404 and the effect above joins the line again.
  const turn = current?.status === "admitted" ? current : null;
  const turnLeft = useTurnCountdown(turn?.admitted_until, turn?.offsetMs ?? 0, () => void position.refetch());

  if (show.isPending) return <Shell><Skeleton className="h-[420px]" /></Shell>;
  if (show.error || !show.data) {
    return <Shell><QueryError error={show.error} onRetry={() => show.refetch()} /></Shell>;
  }
  if (!waitingRoomOn) return <Shell><Skeleton className="h-[420px]" /></Shell>;

  const seatsLeft = show.data.seats_left;
  if (soldOut) {
    return (
      <Shell>
        <Card>
          <h1 className="font-heading text-3xl font-bold">All seats are taken</h1>
          <p className="text-muted">Every seat for {show.data.name} has been booked, so there is nothing left to wait for.</p>
          <Link href="/" className="inline-flex h-12 items-center justify-center rounded-xl bg-accent px-5 text-[15px] font-bold text-bg no-underline">
            Back to matches
          </Link>
        </Card>
      </Shell>
    );
  }

  const joinFailed = join.isError;
  const admitted = current?.status === "admitted";
  const pos = current?.position ?? null;
  const admit = stats.data?.admit_per_second ?? null;
  const waiting = stats.data?.waiting_count ?? null;

  return (
    <Shell>
      {!online && <ErrorStrip>You are offline. Your place is kept on the server; the page will catch up when you reconnect.</ErrorStrip>}
      {joinFailed && (
        <ErrorStrip>
          Couldn&apos;t join the queue ({join.error instanceof ApiError && join.error.status === 429 && join.error.retryAfterSeconds
            ? `too many tries, retry in ${join.error.retryAfterSeconds} s`
            : "the server may be down"}).{" "}
          <button type="button" onClick={() => join.refetch()} className="cursor-pointer font-semibold underline">
            Try again
          </button>
        </ErrorStrip>
      )}
      {admitted ? (
        <Card>
          <span className="inline-flex w-fit items-center gap-2 rounded-full bg-success-bg px-3 py-1 text-[13px] font-semibold text-success">
            <span className="h-2 w-2 rounded-full bg-success" /> You&apos;re in
          </span>
          <h1 className="font-heading text-4xl font-bold">It&apos;s your turn</h1>
          <p className="text-lg text-muted">Choose your seats now.</p>
          {turnLeft !== null && (
            <div
              role="timer"
              data-tone={timerTone(turnLeft)}
              className={`font-heading text-2xl font-bold ${TURN_TONE[timerTone(turnLeft)]}`}
            >
              Your turn ends in {formatClock(turnLeft)}
            </div>
          )}
          <div className="text-sm text-muted">
            <span className="font-heading text-2xl font-bold text-text">{count.format(seatsLeft)}</span> seats left right now
          </div>
          <Link href={`/matches/${id}/book`} className="flex h-[52px] items-center justify-center rounded-[14px] bg-accent text-base font-bold text-bg no-underline hover:brightness-110">
            Choose seats
          </Link>
        </Card>
      ) : (
        <Card>
          <span className="inline-flex w-fit items-center gap-2 rounded-full bg-accent-soft px-3 py-1 text-[13px] font-semibold text-accent-soft-text">
            <span className="pulse h-2 w-2 rounded-full bg-accent-soft-text" /> You&apos;re in line
          </span>
          <h1 className="font-heading text-2xl font-semibold">{show.data.name}</h1>
          <p className="text-sm text-muted">Keep this page open. Your place is fixed, and refreshing won&apos;t lose it.</p>
          <div aria-live="polite" className="flex flex-col gap-1">
            <span className="text-[13px] text-muted">Your position</span>
            <span data-testid="queue-position" className="font-heading text-[64px] font-bold leading-none">
              {pos === null ? (
                <span role="status" aria-label="Loading your position" className="block">
                  <Skeleton className="h-16 w-32" />
                </span>
              ) : (
                count.format(pos)
              )}
            </span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[13px] text-muted">Estimated wait</span>
            <span data-testid="queue-eta" className="font-heading text-2xl font-bold">
              {pos !== null && admit !== null ? formatEta(etaSeconds(pos, admit)) : <Pending label="Loading your wait time" />}
            </span>
            {admit !== null && <span className="text-xs text-faint">We let {admit} fans in every second.</span>}
          </div>
          <div
            role="progressbar"
            aria-label="Progress through the queue"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={start !== null && pos !== null ? queueProgress(start, pos) : 0}
            className="h-2 overflow-hidden rounded-full bg-surface-3"
          >
            <div
              className="h-full rounded-full bg-accent transition-[width] duration-300"
              style={{ width: `${start !== null && pos !== null ? queueProgress(start, pos) : 0}%` }}
            />
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-[14px] bg-surface-2 p-3">
              <dt className="text-xs text-muted">Seats left now</dt>
              <dd className="font-heading text-xl font-bold">{count.format(seatsLeft)}</dd>
            </div>
            <div className="rounded-[14px] bg-surface-2 p-3">
              <dt className="text-xs text-muted">People behind you</dt>
              <dd className="font-heading text-xl font-bold">
                {waiting !== null && pos !== null ? count.format(peopleBehind(waiting, pos)) : <Pending label="Loading people behind you" />}
              </dd>
            </div>
          </dl>
          <p className="text-[13px] leading-normal text-muted">
            When it&apos;s your turn you get a window to choose seats. If the seats run out while you wait, we&apos;ll tell you here, not at checkout.
          </p>
        </Card>
      )}
    </Shell>
  );
}

function Pending({ label }: { label: string }) {
  return (
    <span role="status" aria-label={label} className="inline-block align-middle">
      <Skeleton className="h-5 w-14" />
    </span>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto flex max-w-[620px] flex-col gap-4 px-6 py-10">{children}</main>;
}

function Card({ children }: { children: React.ReactNode }) {
  return <section className="flex flex-col gap-4 rounded-[20px] border border-line-strong bg-surface-1 p-7">{children}</section>;
}
