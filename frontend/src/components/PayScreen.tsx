"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useApis } from "@/api/context";
import { usePayment, useSeatMap, useShow } from "@/api/hooks";
import { mapHoldError } from "@/lib/errors";
import { formatClock } from "@/lib/holdTimer";
import { formatInr } from "@/lib/money";
import { completePayment, openPayment } from "@/lib/payFlow";
import { clearPayment } from "@/lib/payRetry";
import { mapPayment } from "@/lib/paymentState";
import { useHold } from "@/lib/useHold";
import { EXPIRED_TOAST } from "./BookingPage";
import { HeldCard } from "./HeldCard";
import { useToasts } from "./Toasts";
import { HeldSkeleton, Skeleton } from "./states";
import { ErrorStrip } from "./WarningStrip";

const METHODS = ["UPI", "Card", "Net banking"] as const; // mock: the method changes nothing
export const REFUND_TEXT = "Someone else got a seat first. You won't be charged; this booking will be refunded.";

// Dev-only demo switch (spec 5.6). Next replaces NODE_ENV at build time, so a
// production build never renders the checkbox.
const SHOW_DEMO = process.env.NODE_ENV !== "production";

type UiState =
  | "idle" // no hold
  | "preparing" // POST /payments is running
  | "prepare_failed"
  | "ready" // payment exists, nothing charged, waiting for Pay
  | "processing"
  | "retry"
  | "needs_refund"
  | "succeeded"
  | "failed";

export function PayScreen({ id }: { id: number }) {
  const router = useRouter();
  const toasts = useToasts();
  const { payments } = useApis();
  const show = useShow(id);
  const map = useSeatMap(id);

  const [method, setMethod] = useState<(typeof METHODS)[number]>("UPI");
  const [demoFail, setDemoFail] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [prepareFailed, setPrepareFailed] = useState(false);
  const [starting, setStarting] = useState(false); // a Pay / Retry click is running
  const [submitted, setSubmitted] = useState(false); // the attempt was handed to the gateway
  const [error, setError] = useState<string | null>(null);
  const [releasing, setReleasing] = useState(false);
  const [paymentId, setPaymentId] = useState<string | null>(null);
  const [run, setRun] = useState(0);
  const [amountPaise, setAmountPaise] = useState<number | null>(null);
  const paymentLive = useRef(false);
  const preparedFor = useRef<string | null>(null);

  const poll = usePayment(paymentId, run);
  const view = mapPayment(poll.data);
  const hasPayment = paymentId !== null;
  let uiState: UiState;
  if (!hasPayment) uiState = preparing ? "preparing" : prepareFailed ? "prepare_failed" : "idle";
  else if (starting) uiState = "processing";
  else if (!poll.data) uiState = submitted ? "processing" : "ready";
  else if (view.state === "processing") uiState = submitted ? "processing" : "ready";
  else uiState = view.state;
  const terminal = uiState === "succeeded" || uiState === "needs_refund";
  // Seats are mid-payment or booked: a seat map that says "not held" is not a lost hold.
  const inFlight = uiState === "processing" || terminal;
  useEffect(() => {
    paymentLive.current = uiState === "processing";
  });

  const { hold, remaining, release, drop } = useHold(
    id,
    () => {
      // A payment that is already running decides the outcome itself.
      if (paymentLive.current || terminal) return;
      toasts.push(EXPIRED_TOAST);
      router.replace(`/matches/${id}/book`);
    },
    {
      seats: map.data?.seats,
      holdsKnown: map.data?.holds_known ?? true,
      updatedAtMs: map.dataUpdatedAt,
      paymentInFlight: inFlight,
    },
  );
  const holdToken = hold?.token ?? null;

  /** POST /payments with the stored key: new payment, replay after a refresh, or a retry attempt. */
  async function prepare(token: string): Promise<boolean> {
    try {
      // A stored payment is read with GET (keeps a failure banner after a refresh).
      const out = await openPayment(payments, token);
      setAmountPaise(out.amountPaise);
      setPaymentId(out.paymentId);
      setRun((r) => r + 1);
      setPrepareFailed(false);
      return true;
    } catch (err) {
      setPrepareFailed(true);
      const f = mapHoldError(err);
      if (f.kind === "expired") {
        toasts.push(f.message);
        router.replace(`/matches/${id}/book`);
      } else if (f.kind === "unavailable") {
        setError("Payments are temporarily unavailable. You haven't been charged. Try again in a moment.");
      } else {
        setError(f.message);
      }
      return false;
    }
  }

  // The payment intent is created when the page opens, so the exact amount
  // shows before the user pays. Nothing is charged until Pay is pressed.
  useEffect(() => {
    if (!holdToken || preparedFor.current === holdToken) return;
    preparedFor.current = holdToken;
    setPreparing(true);
    void prepare(holdToken).then(() => setPreparing(false));
    // prepare only reads stable values; it must run once per hold.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [holdToken]);

  // Paid: forget the key and the hold, then show the ticket.
  const bookingId = poll.data?.booking_id ?? null;
  useEffect(() => {
    if (uiState !== "succeeded" || !bookingId) return;
    if (holdToken) clearPayment(holdToken);
    drop();
    router.replace(`/bookings/${bookingId}`);
  }, [uiState, bookingId, holdToken, drop, router]);

  const heldSeats = (map.data?.seats ?? []).filter((s) => hold?.seatIds.includes(s.id));
  const amount = poll.data?.amount_paise ?? amountPaise;
  const payLabel = amount === null ? "Pay" : `${uiState === "retry" ? "Retry" : "Pay"} ${formatInr(amount)}`;

  async function pay() {
    if (!holdToken || !paymentId || starting || uiState === "processing") return;
    setStarting(true);
    setError(null);
    try {
      // Re-reads the payment first; if the sweeper failed the attempt, it POSTs
      // again (same key and body) for a new attempt, then completes it.
      await completePayment(payments, paymentId, demoFail, holdToken);
      setSubmitted(true);
      setRun((r) => r + 1);
    } catch (err) {
      const f = mapHoldError(err);
      if (f.kind === "expired") {
        toasts.push(f.message);
        router.replace(`/matches/${id}/book`);
      } else if (f.kind === "unavailable") {
        setError("Payments are temporarily unavailable. You haven't been charged. Try again in a moment.");
      } else {
        setError(f.message);
      }
    } finally {
      setStarting(false);
    }
  }

  async function tryPrepareAgain() {
    if (!holdToken) return;
    setError(null);
    setPreparing(true);
    await prepare(holdToken);
    setPreparing(false);
  }

  async function releaseNow() {
    setReleasing(true);
    try {
      await release();
      if (holdToken) clearPayment(holdToken);
      router.replace(`/matches/${id}/book`);
    } catch (err) {
      setError(mapHoldError(err).message);
    } finally {
      setReleasing(false);
    }
  }

  const canRelease = uiState === "ready" || uiState === "retry" || uiState === "prepare_failed";
  const buttonDisabled = !hold || uiState === "preparing" || uiState === "processing" || uiState === "failed" || terminal;
  const onButton = uiState === "prepare_failed" ? tryPrepareAgain : pay;

  return (
    <main className="mx-auto flex max-w-[1240px] flex-wrap items-start gap-6 px-6 py-8">
      <section className="flex min-w-0 flex-[999_1_620px] flex-col gap-5 rounded-[20px] border border-line bg-surface-1 p-6">
        {uiState === "retry" && (
          <ErrorStrip>
            <strong className="block font-bold">Payment didn&apos;t go through</strong>
            You haven&apos;t been charged. Your seats are still held for {remaining !== null ? formatClock(remaining) : "a little while"}.
            Retrying uses the same payment reference, so you can&apos;t be charged twice.
          </ErrorStrip>
        )}
        {uiState === "failed" && (
          <ErrorStrip>
            <strong className="block font-bold">Payment failed</strong>
            You haven&apos;t been charged, and these seats can&apos;t be paid for any more. Pick your seats again.
          </ErrorStrip>
        )}
        {uiState === "needs_refund" && (
          <div role="alert" className="rounded-[14px] border border-warning/40 bg-warning-bg px-4 py-3 text-sm text-warning">
            {REFUND_TEXT}
          </div>
        )}
        {error && <ErrorStrip>{error}</ErrorStrip>}

        <div className="flex items-center gap-3">
          <Link
            href={`/matches/${id}/book`}
            aria-label="Back to seats"
            className="inline-flex size-11 items-center justify-center rounded-xl border border-line-strong bg-surface-2 text-text no-underline"
          >
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </Link>
          <h1 className="font-heading text-2xl font-bold">Pay for your tickets</h1>
        </div>

        {!hold && uiState === "idle" && (
          <p className="text-sm text-muted">You have no held seats for this match.</p>
        )}

        {(hold || hasPayment) && (
          <>
            <fieldset className="flex flex-col gap-2.5 border-0 p-0">
              <legend className="mb-2.5 text-sm font-semibold">Payment method</legend>
              {METHODS.map((m) => (
                <label key={m} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-line-strong bg-surface-2 px-4 text-sm">
                  <input
                    type="radio"
                    name="method"
                    checked={method === m}
                    onChange={() => setMethod(m)}
                    className="size-[18px] accent-accent"
                  />
                  {m}
                </label>
              ))}
            </fieldset>

            <div className="flex flex-col gap-2 rounded-xl bg-surface-2 p-4 text-sm">
              <div className="flex justify-between text-muted">
                <span>{hold?.seatIds.length ?? poll.data?.seat_ids.length ?? 0} × ticket</span>
              </div>
              <div className="flex justify-between border-t border-line-strong pt-2 font-semibold">
                <span>Total</span>
                {amount !== null ? (
                  <span className="font-heading text-lg font-bold">{formatInr(amount)}</span>
                ) : uiState === "prepare_failed" ? (
                  <span className="text-muted">Not available</span>
                ) : (
                  <span role="status" aria-label="Getting your total">
                    <Skeleton className="h-6 w-24" />
                  </span>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={onButton}
              disabled={buttonDisabled}
              className="inline-flex h-[54px] cursor-pointer items-center justify-center gap-2.5 rounded-[14px] border-0 bg-accent text-base font-bold text-bg disabled:cursor-not-allowed disabled:opacity-60"
            >
              {uiState === "processing" && (
                <span aria-hidden="true" className="size-[18px] animate-spin rounded-full border-2 border-bg border-r-transparent" />
              )}
              {uiState === "processing" ? "Processing…" : uiState === "prepare_failed" ? "Try again" : payLabel}
            </button>
            {uiState === "processing" && poll.data?.status === "pending" && (
              <p role="status" className="text-sm text-muted">
                Waiting for the payment to finish. Don&apos;t pay again; this page updates by itself.
              </p>
            )}

            {SHOW_DEMO && (
              <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-[13px] text-muted">
                <input
                  type="checkbox"
                  checked={demoFail}
                  onChange={(e) => setDemoFail(e.target.checked)}
                  className="size-[18px] accent-danger"
                />
                Demo: make this payment fail
              </label>
            )}
          </>
        )}

        {uiState === "needs_refund" && (
          <Link href="/" className="inline-flex h-11 w-fit items-center rounded-xl bg-accent px-5 text-sm font-semibold text-bg no-underline">
            Back to matches
          </Link>
        )}
      </section>

      <aside className="flex min-w-[300px] flex-[1_1_340px] flex-col gap-4">
        {hold && remaining !== null && !terminal && map.isPending && <HeldSkeleton />}
        {hold && remaining !== null && !terminal && !map.isPending && (
          <HeldCard
            seats={heldSeats}
            block={show.data?.blocks.find((b) => b.block_code === heldSeats[0]?.block_code) ?? null}
            remainingMs={remaining}
            releasing={releasing}
            onRelease={canRelease ? releaseNow : () => {}}
          />
        )}
      </aside>
    </main>
  );
}
