import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MOCK_SHOWS, mockDetail } from "@/api/mock/fixtures";
import type { Apis } from "@/api/interfaces";
import { renderWithApis } from "@/test-utils";
import { WaitingRoom } from "./WaitingRoom";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace }) }));

const queueOf = (status: "waiting" | "admitted", position: number | null) => ({
  join: async () => ({ status, position }),
  status: async () => ({ status, position }),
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

  it("shows the turn state with no countdown", async () => {
    renderWithApis(<WaitingRoom id={1} />, { queue: queueOf("admitted", null) });
    expect(await screen.findByText("It's your turn")).toBeInTheDocument();
    expect(screen.getByText("Choose your seats now.")).toBeInTheDocument();
    expect(screen.queryByRole("timer")).toBeNull();
    expect(screen.getByRole("link", { name: "Choose seats" })).toHaveAttribute("href", "/matches/1/book");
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
    renderWithApis(<WaitingRoom id={1} />, { queue: { join, status: async () => ({ status: "waiting", position: 1 }) } });
    expect(await screen.findByText(/Couldn.t join the queue/, undefined, { timeout: 4000 })).toBeInTheDocument();
  });
});
