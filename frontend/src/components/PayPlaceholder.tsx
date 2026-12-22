"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSeatMap, useShow } from "@/api/hooks";
import { mapHoldError } from "@/lib/errors";
import { useHold } from "@/lib/useHold";
import { HeldCard } from "./HeldCard";
import { EXPIRED_TOAST } from "./BookingPage";
import { useToasts } from "./Toasts";
import { ErrorStrip } from "./WarningStrip";

/** Payment arrives in D3. For now: the held seats, their timer, and a way back. */
export function PayPlaceholder({ id }: { id: number }) {
  const router = useRouter();
  const toasts = useToasts();
  const show = useShow(id);
  const map = useSeatMap(id);
  const [error, setError] = useState<string | null>(null);
  const [releasing, setReleasing] = useState(false);
  const { hold, remaining, release } = useHold(id, () => {
    toasts.push(EXPIRED_TOAST);
    router.replace(`/matches/${id}/book`);
  });
  const heldSeats = (map.data?.seats ?? []).filter((s) => hold?.seatIds.includes(s.id));

  return (
    <main className="mx-auto flex max-w-[1240px] flex-wrap items-start gap-6 px-6 py-8">
      <section className="flex min-w-0 flex-[999_1_620px] flex-col gap-4 rounded-[20px] border border-line bg-surface-1 p-6">
        <h1 className="font-heading text-2xl font-semibold">Payment is coming next</h1>
        <p className="text-sm leading-normal text-muted">
          This step is a placeholder until the payment screen is built (block D3). Your seats stay held while the timer runs.
        </p>
        {!hold && <p className="text-sm text-muted">You have no held seats for this match.</p>}
        {error && <ErrorStrip>{error}</ErrorStrip>}
        <Link href={`/matches/${id}/book`} className="inline-flex h-11 w-fit items-center rounded-xl border border-line-strong px-4 text-sm font-semibold text-text no-underline">
          ← Back to seats
        </Link>
      </section>
      <aside className="flex min-w-[300px] flex-[1_1_340px] flex-col gap-4">
        {hold && remaining !== null && (
          <HeldCard
            seats={heldSeats}
            block={show.data?.blocks.find((b) => b.block_code === heldSeats[0]?.block_code) ?? null}
            remainingMs={remaining}
            releasing={releasing}
            onRelease={async () => {
              setReleasing(true);
              try {
                await release();
                router.replace(`/matches/${id}/book`);
              } catch (e) {
                setError(mapHoldError(e).message);
              } finally {
                setReleasing(false);
              }
            }}
          />
        )}
      </aside>
    </main>
  );
}
