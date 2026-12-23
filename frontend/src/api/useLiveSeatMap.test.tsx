import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { seat } from "@/lib/seat-fixtures";
import { ApiProvider } from "./context";
import { POLL_MS, pollIntervalFor, useLiveSeatMap } from "./hooks";
import type { Apis, SeatStreamHandlers } from "./interfaces";
import { createMockApis } from "./mock";
import type { SeatMapOut } from "./types";

const MAP: SeatMapOut = { holds_known: true, seats: [seat({ id: 1 }), seat({ id: 2 })] };

/** A seats API whose stream the test drives by hand. */
function fakeSeats() {
  let h: SeatStreamHandlers | null = null;
  const close = vi.fn();
  const map = vi.fn(async () => MAP);
  const stream = vi.fn((_id: number, handlers: SeatStreamHandlers) => {
    h = handlers;
    return close;
  });
  return { api: { map, stream }, close, map, stream, handlers: () => h! };
}

function wrapperFor(seats: Apis["seats"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <ApiProvider apis={{ ...createMockApis(), seats }}>{children}</ApiProvider>
      </QueryClientProvider>
    );
  };
}

describe("pollIntervalFor", () => {
  it("polls every 3 s unless the stream is live", () => {
    expect(pollIntervalFor("live")).toBe(false);
    expect(pollIntervalFor("connecting")).toBe(POLL_MS);
    expect(pollIntervalFor("reconnecting")).toBe(POLL_MS);
    expect(pollIntervalFor("polling")).toBe(POLL_MS);
  });
});

describe("useLiveSeatMap", () => {
  it("is not Live until the connection opens, then applies the snapshot and the deltas", async () => {
    const f = fakeSeats();
    const { result } = renderHook(() => useLiveSeatMap(1), { wrapper: wrapperFor(f.api) });
    await waitFor(() => expect(result.current.data).toBeDefined()); // first poll
    expect(result.current.streamStatus).toBe("connecting");

    act(() => f.handlers().onOpen());
    expect(result.current.streamStatus).toBe("live");

    act(() => f.handlers().onSnapshot({ holds_known: true, seats: [seat({ id: 1, status: "held" }), seat({ id: 2 })] }));
    await waitFor(() => expect(result.current.data?.seats.map((s) => s.status)).toEqual(["held", "available"]));

    act(() => f.handlers().onSeats({ type: "seats", show_id: 1, status: "booked", seat_ids: [2] }));
    await waitFor(() => expect(result.current.data?.seats.map((s) => s.status)).toEqual(["held", "booked"]));
  });

  it("says reconnecting after an error, then polling after 3 failed connects", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      const f = fakeSeats();
      const { result } = renderHook(() => useLiveSeatMap(1), { wrapper: wrapperFor(f.api) });
      act(() => f.handlers().onError());
      expect(result.current.streamStatus).toBe("reconnecting");
      for (let i = 0; i < 2; i++) {
        act(() => void vi.advanceTimersByTime(8000));
        act(() => f.handlers().onError());
      }
      expect(result.current.streamStatus).toBe("polling");
    } finally {
      vi.useRealTimers();
    }
  });

  it("a delta does not make the map look newer than a hold, except when it takes a held seat away", async () => {
    const f = fakeSeats();
    const { result } = renderHook(() => useLiveSeatMap(1), { wrapper: wrapperFor(f.api) });
    await waitFor(() => expect(result.current.data).toBeDefined());
    act(() => f.handlers().onOpen());
    const t0 = result.current.dataUpdatedAt;
    await new Promise((r) => setTimeout(r, 15));

    // Someone else's seat: the map is no fresher about MY hold.
    act(() => f.handlers().onSeats({ type: "seats", show_id: 1, status: "held", seat_ids: [1] }));
    await waitFor(() => expect(result.current.data?.seats[0].status).toBe("held"));
    expect(result.current.dataUpdatedAt).toBe(t0);

    // A held seat is released/expired: that is a real, fresh fact.
    act(() => f.handlers().onSeats({ type: "seats", show_id: 1, status: "available", seat_ids: [1] }));
    await waitFor(() => expect(result.current.data?.seats[0].status).toBe("available"));
    expect(result.current.dataUpdatedAt).toBeGreaterThan(t0);
  });

  it("closes the stream when the page goes away", async () => {
    const f = fakeSeats();
    const { unmount } = renderHook(() => useLiveSeatMap(1), { wrapper: wrapperFor(f.api) });
    unmount();
    expect(f.close).toHaveBeenCalled();
  });

  it("without a stream the map is simply polled, and the status says so", async () => {
    const map = vi.fn(async () => MAP);
    const { result } = renderHook(() => useLiveSeatMap(1), { wrapper: wrapperFor({ map }) });
    await waitFor(() => expect(result.current.data).toBeDefined());
    expect(result.current.streamStatus).toBe("polling");
  });
});
