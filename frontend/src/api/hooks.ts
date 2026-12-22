"use client";

import { useQuery } from "@tanstack/react-query";
import { useApis } from "./context";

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
