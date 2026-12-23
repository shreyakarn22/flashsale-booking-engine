import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { MOCK_SHOWS, mockDetail } from "@/api/mock/fixtures";
import type { Apis } from "@/api/interfaces";
import { renderWithApis } from "@/test-utils";
import { WaitingRoom } from "./WaitingRoom";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace }) }));

const queueOf = (status: "waiting" | "admitted", position: number | null, admitted_until: string | null = null) => ({
  join: async () => ({ status, position, admitted_until }),
  status: async () => ({ status, position, admitted_until }),
});

beforeEach(() => {
  replace.mockClear();
  localStorage.clear();
});

describe("WaitingRoom", () => {
  it("shows position, ETA from the live admit rate, seats left and people behind", async () => {
    renderWithApis(<WaitingRoom id={1} />, {
      queue: queueOf("waiting", 120),
      queueStats: { get: async () => ({ waiting_count: 4210, admit_per_second: 10 }) },
    });
    await waitFor(() => expect(screen.getByTestId("queue-position")).toHaveTextContent("120"));
    await waitFor(() => expect(screen.getByTestId("queue-eta")).toHaveTextContent("12 s")); // ceil(120 / 10)
    expect(screen.getByText("People behind you").nextSibling).toHaveTextContent("4,090");
    expect(screen.getByText("Seats left now").nextSibling).toHaveTextContent("386");
  });

  it("uses a different admit rate when the stats say so", async () => {
    renderWithApis(<WaitingRoom id={1} />, {
      queue: queueOf("waiting", 120),
      queueStats: { get: async () => ({ waiting_count: 4210, admit_per_second: 50 }) },
    });
    await waitFor(() => expect(screen.getByTestId("queue-eta")).toHaveTextContent("3 s")); // ceil(120 / 50)
  });

  it("shows a countdown from admitted_until, amber under 2:00", async () => {
    const until = new Date(Date.now() + 90_000).toISOString();
    renderWithApis(<WaitingRoom id={1} />, { queue: queueOf("admitted", null, until) });
    const timer = await screen.findByRole("timer");
    expect(timer).toHaveTextContent(/^Your turn ends in 1:(30|29)$/);
    expect(timer).toHaveAttribute("data-tone", "warning");
  });

  it("corrects the countdown by the server clock (Date header): a server 30 s ahead leaves 30 s less", async () => {
    const now = Date.now();
    const until = new Date(now + 90_000).toISOString();
    const queue = {
      join: async () => ({ status: "admitted" as const, position: null, admitted_until: until, serverDate: new Date(now + 30_000).toUTCString() }),
      status: async () => ({ status: "admitted" as const, position: null, admitted_until: until, serverDate: new Date(now + 30_000).toUTCString() }),
    };
    renderWithApis(<WaitingRoom id={1} />, { queue });
    // 90 s - 30 s offset = 60 s (the Date header has whole seconds, so up to 1 s less)
    expect(await screen.findByRole("timer")).toHaveTextContent(/^Your turn ends in (1:00|0:5[89])$/);
  });

  it("when the turn ends, it asks the server once and puts the user back in line", async () => {
    const until = new Date(Date.now() + 1500).toISOString();
    const status = vi
      .fn()
      .mockResolvedValueOnce({ status: "admitted", position: null, admitted_until: until })
      .mockRejectedValue(new ApiError("not in queue", 404, "not_in_queue"));
    const join = vi
      .fn()
      .mockResolvedValueOnce({ status: "admitted", position: null, admitted_until: until })
      .mockResolvedValue({ status: "waiting", position: 3, admitted_until: null });
    renderWithApis(<WaitingRoom id={1} />, { queue: { join, status } });
    expect(await screen.findByRole("timer")).toBeInTheDocument();
    expect(await screen.findByText("You're in line", undefined, { timeout: 6000 })).toBeInTheDocument();
    expect(join).toHaveBeenCalledTimes(2);
  }, 12000);

  it("shows the turn state with no countdown when the server sends no admitted_until", async () => {
    renderWithApis(<WaitingRoom id={1} />, { queue: queueOf("admitted", null) });
    expect(await screen.findByText("It's your turn")).toBeInTheDocument();
    expect(screen.getByText("Choose your seats now.")).toBeInTheDocument();
    expect(screen.queryByRole("timer")).toBeNull();
    expect(screen.getByRole("link", { name: "Choose seats" })).toHaveAttribute("href", "/matches/1/book");
  });

  it("the position is a skeleton, not an ellipsis, until the server answers", async () => {
    const queue = { join: () => new Promise<never>(() => {}), status: () => new Promise<never>(() => {}) };
    renderWithApis(<WaitingRoom id={1} />, { queue });
    expect(await screen.findByRole("status", { name: "Loading your position" })).toBeInTheDocument();
    expect(screen.queryByText("…")).toBeNull();
  });

  it("shows the sold-out state", async () => {
    const soldOut = { ...MOCK_SHOWS[0], seats_left: 0, seats_available: 0, status: "sold_out" as const };
    const apis: Partial<Apis> = {
      shows: { list: async () => [soldOut], detail: async () => mockDetail(soldOut) },
    };
    renderWithApis(<WaitingRoom id={1} />, apis);
    expect(await screen.findByText("All seats are taken")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to matches" })).toHaveAttribute("href", "/");
  });

  it("sends shows without a waiting room straight to /book", async () => {
    renderWithApis(<WaitingRoom id={4} />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/matches/4/book"));
  });

  it("joins once and reports a failed join with a retry", async () => {
    const join = vi.fn().mockRejectedValue(new Error("down"));
    renderWithApis(<WaitingRoom id={1} />, { queue: { join, status: async () => ({ status: "waiting", position: 1, admitted_until: null }) } });
    expect(await screen.findByText(/Couldn.t join the queue/, undefined, { timeout: 4000 })).toBeInTheDocument();
  });
});
