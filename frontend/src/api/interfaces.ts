// One interface per API group. Each has a live and a mock implementation.
import type { QueueStatsOut, ShowDetailOut, ShowOut } from "./types";

export interface ShowsApi {
  list(): Promise<ShowOut[]>;
  detail(id: number): Promise<ShowDetailOut>;
}

export interface QueueStatsApi {
  get(showId: number): Promise<QueueStatsOut>;
}

export interface Apis {
  shows: ShowsApi;
  queueStats: QueueStatsApi;
}
