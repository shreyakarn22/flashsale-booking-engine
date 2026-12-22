import { ApiError } from "../client";
import type { Apis } from "../interfaces";
import { MOCK_SHOWS, MOCK_STATS, mockDetail } from "./fixtures";

export function createMockApis(): Apis {
  return {
    shows: {
      list: async () => MOCK_SHOWS,
      detail: async (id) => {
        const show = MOCK_SHOWS.find((s) => s.id === id);
        if (!show) throw new ApiError("Show not found", 404, "show_not_found");
        return mockDetail(show);
      },
    },
    queueStats: { get: async () => MOCK_STATS },
  };
}
