"use client";

import Link from "next/link";
import { errorKind } from "@/api/client";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`pulse rounded-2xl bg-surface-2 ${className}`} />;
}

export function ServerError({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className="mx-auto flex max-w-md flex-col items-center gap-3 rounded-2xl border border-danger/40 bg-danger-bg p-8 text-center">
      <h2 className="font-heading text-xl font-semibold text-danger">Can&apos;t reach the server</h2>
      <p className="text-sm text-muted">Check that the backend is running, then try again. Nothing was changed.</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-2 inline-flex h-11 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-bg"
      >
        Retry
      </button>
    </div>
  );
}

export function NotFoundState() {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-3 rounded-2xl border border-line-strong bg-surface-1 p-8 text-center">
      <h2 className="font-heading text-xl font-semibold">Match not found</h2>
      <p className="text-sm text-muted">This match doesn&apos;t exist or is no longer listed.</p>
      <Link href="/" className="mt-2 inline-flex h-11 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-bg no-underline">
        Back to matches
      </Link>
    </div>
  );
}

/** 404 -> "Match not found"; anything else -> "Can't reach the server". */
export function QueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return errorKind(error) === "not_found" ? <NotFoundState /> : <ServerError onRetry={onRetry} />;
}

/** Shown instead of the stadium map when the API's layout_key is missing or unknown. */
export function MapUnavailable() {
  return (
    <p role="note" className="rounded-[14px] border border-line-strong bg-surface-2 px-4 py-3 text-sm text-muted">
      The stadium map isn&apos;t available for this venue.
    </p>
  );
}

/** Stands in for the Held for you card while the seat map it is built from loads. */
export function HeldSkeleton() {
  return (
    <div role="status" aria-label="Loading your held seats">
      <Skeleton className="h-[280px] rounded-[20px]" />
    </div>
  );
}
