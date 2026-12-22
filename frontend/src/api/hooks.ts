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
