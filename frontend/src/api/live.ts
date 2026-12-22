import { apiFetch } from "./client";
import type { Apis } from "./interfaces";
import type { QueueStatsOut, ShowDetailOut, ShowOut } from "./types";

export const liveApis: Apis = {
  shows: {
    list: () => apiFetch<ShowOut[]>("/shows"),
    detail: (id) => apiFetch<ShowDetailOut>(`/shows/${id}`),
  },
  queueStats: {
    get: (id) => apiFetch<QueueStatsOut>(`/shows/${id}/queue/stats`),
  },
};
