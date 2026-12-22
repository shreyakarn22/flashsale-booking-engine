"use client";

import { useQuery } from "@tanstack/react-query";
import { ApiError } from "./client";
import { useApis } from "./context";
import { mapPayment } from "@/lib/paymentState";

// Live numbers on the match page refresh every 3 s (spec section 9).
export const POLL_MS = 3000;

export function useShows() {
  const { shows } = useApis();
  return useQuery({ queryKey: ["shows"], queryFn: () => shows.list() });
}

export function useShow(id: number) {
  const { shows } = useApis();
  return useQuery({
    queryKey: ["show", id],
    queryFn: () => shows.detail(id),
    refetchInterval: POLL_MS,
  });
}

export function useQueueStats(id: number, enabled: boolean) {
  const { queueStats } = useApis();
  return useQuery({
    queryKey: ["queue-stats", id],
    queryFn: () => queueStats.get(id),
    refetchInterval: POLL_MS,
    enabled,
  });
}

export const QUEUE_POLL_MS = 1000;

/** Joins the waiting room once (the endpoint is safe to repeat). */
export function useJoinQueue(showId: number, userId: string, enabled: boolean) {
  const { queue } = useApis();
  return useQuery({
    queryKey: ["queue-join", showId, userId],
    queryFn: () => queue.join(showId, userId),
    enabled,
    staleTime: Infinity,
    gcTime: 0,
    retry: 1,
  });
}

/** Polls the user's place every second until they are admitted. */
export function useQueuePosition(showId: number, userId: string, enabled: boolean) {
  const { queue } = useApis();
  return useQuery({
    queryKey: ["queue-position", showId, userId],
    queryFn: () => queue.status(showId, userId),
    enabled,
    refetchInterval: (q) => (q.state.data?.status === "admitted" ? false : QUEUE_POLL_MS),
    gcTime: 0,
    retry: false,
  });
}

/** The seat map, refreshed every 3 s (SSE comes in D3). */
export function useSeatMap(showId: number) {
  const { seats } = useApis();
  return useQuery({
    queryKey: ["seats", showId],
    queryFn: () => seats.map(showId),
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
  });
}

/** One look at the user's queue status, to see whether they may pick seats. */
export function useAdmission(showId: number, userId: string, enabled: boolean) {
  const { queue } = useApis();
  return useQuery({
    queryKey: ["admission", showId, userId],
    queryFn: () => queue.status(showId, userId),
    enabled,
    retry: false,
    gcTime: 0,
    staleTime: Infinity,
  });
}

export const PAYMENT_POLL_MS = 1000;

/**
 * Polls one payment until it is succeeded, awaiting_retry, needs_refund or
 * failed. `run` changes on every pay/retry click so the first poll after a
 * retry is fresh, never the old "awaiting_retry" answer.
 */
export function usePayment(paymentId: string | null, run: number) {
  const { payments } = useApis();
  return useQuery({
    queryKey: ["payment", paymentId, run],
    queryFn: () => payments.get(paymentId as string),
    enabled: paymentId !== null,
    gcTime: 0,
    retry: false,
    refetchInterval: (q) => {
      if (q.state.error instanceof ApiError && q.state.error.status === 404) return false;
      // No answer yet (or a hiccup): keep trying. Never stop on a blip.
      if (!q.state.data) return PAYMENT_POLL_MS;
      return mapPayment(q.state.data).keepPolling ? PAYMENT_POLL_MS : false;
    },
  });
}

export function useBooking(bookingId: string) {
  const { bookings } = useApis();
  return useQuery({
    queryKey: ["booking", bookingId],
    queryFn: () => bookings.get(bookingId),
    retry: false,
  });
}
