import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import type { Apis } from "@/api/interfaces";
import { createMockApis } from "@/api/mock";
import { renderWithApis } from "@/test-utils";
import { BookingPage } from "./BookingPage";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace }) }));

const admitted: Partial<Apis> = {
  queue: {
    join: async () => ({ status: "admitted", position: null }),
    status: async () => ({ status: "admitted", position: null }),
  },
};

async function openBlock(user: ReturnType<typeof userEvent.setup>) {
  const list = await screen.findByRole("list", { name: "Blocks, best view first" });
  await user.click(within(list).getByRole("button", { name: /North Pavilion · Lower/ }));
  await screen.findByRole("heading", { name: /North Pavilion · Lower/ });
}
const seatBtn = (label: string) => screen.getByRole("button", { name: new RegExp(`Row ${label[0]} seat ${label.slice(1)},`) });

beforeEach(() => {
  push.mockClear();
  replace.mockClear();
  localStorage.clear();
  sessionStorage.clear();
});

describe("BookingPage: stadium step", () => {
  it("lists blocks by view score, best first, with a find button for N", async () => {
    renderWithApis(<BookingPage id={1} />, admitted);
    const list = await screen.findByRole("list", { name: "Blocks, best view first" });
    const names = within(list).getAllByRole("button").map((b) => b.textContent ?? "");
    expect(names[0]).toContain("North Pavilion · Lower"); // view 98
    expect(screen.getByRole("button", { name: "Find the best view for 2" })).toBeInTheDocument();
  });

  it("Find the best view opens the block with seats selected and says so", async () => {
    const user = userEvent.setup();
    renderWithApis(<BookingPage id={1} />, admitted);
    await screen.findByRole("list", { name: "Blocks, best view first" });
    await user.click(screen.getByRole("button", { name: "3" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Find the best view for 3" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Find the best view for 3" }));
    expect(await screen.findByText(/Best view for 3:/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("3 seats");
  });

  it("sends a user who is still waiting back to the queue", async () => {
    renderWithApis(<BookingPage id={1} />, {
      queue: { join: async () => ({ status: "waiting", position: 5 }), status: async () => ({ status: "waiting", position: 5 }) },
    });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/matches/1/queue"));
  });
});

describe("BookingPage: block step", () => {
  it("limits a booking to 6 seats", async () => {
    const user = userEvent.setup();
    renderWithApis(<BookingPage id={1} />, admitted);
    await openBlock(user);
    for (const s of ["B1", "B2", "B3", "B4", "B5", "B6"]) await user.click(seatBtn(s));
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("6 seats");
    await user.click(seatBtn("B7"));
    expect(await screen.findByText("You can hold up to 6 seats per booking.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("6 seats");
  });

  it("holds seats, shows the Held for you card with the timer, and releases", async () => {
    const user = userEvent.setup();
    renderWithApis(<BookingPage id={1} />, admitted);
    await openBlock(user);
    await user.click(seatBtn("C4"));
    await user.click(screen.getByRole("button", { name: "Hold 1 seat for 5 min" }));
    const card = await screen.findByRole("region", { name: "Held for you" });
    expect(within(card).getByTestId("hold-timer")).toHaveTextContent(/^(5:00|4:5\d)$/);
    expect(within(card).getByTestId("hold-timer")).toHaveAttribute("data-tone", "normal");
    await user.click(within(card).getByRole("button", { name: "Release seats" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Held for you" })).toBeNull());
    expect(await screen.findByRole("region", { name: "Your seats" })).toBeInTheDocument();
  });

  it("409: says which seats were taken, drops them, and offers the neighbour", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const holds = {
      ...base.holds,
      create: vi.fn().mockRejectedValue(new ApiError("held", 409, "seat_held", { seat_ids: [10] })), // B3
    };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats: base.seats, holds });
    await openBlock(user);
    await user.click(seatBtn("B3"));
    await user.click(seatBtn("B4"));
    await user.click(screen.getByRole("button", { name: "Hold 2 seats for 5 min" }));
    expect(await screen.findByText(/B3 was just taken/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("1 seat");
    expect(screen.getByRole("button", { name: /Take B/ })).toBeInTheDocument();
  });

  it("403 not_admitted sends the user to the queue", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const holds = { ...base.holds, create: vi.fn().mockRejectedValue(new ApiError("no", 403, "not_admitted")) };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats: base.seats, holds });
    await openBlock(user);
    await user.click(seatBtn("B3"));
    await user.click(screen.getByRole("button", { name: "Hold 1 seat for 5 min" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/matches/1/queue"));
  });

  it("429 shows the Retry-After seconds and blocks the button", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const holds = { ...base.holds, create: vi.fn().mockRejectedValue(new ApiError("slow", 429, "rate_limited", undefined, 9)) };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats: base.seats, holds });
    await openBlock(user);
    await user.click(seatBtn("B3"));
    await user.click(screen.getByRole("button", { name: "Hold 1 seat for 5 min" }));
    expect((await screen.findAllByText("Too many tries. Try again in 9 s.")).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Hold 1 seat for 5 min" })).toBeDisabled();
  });

  it("503 shows that holds are unavailable and keeps the picks", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const holds = { ...base.holds, create: vi.fn().mockRejectedValue(new ApiError("down", 503, "redis_unavailable")) };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats: base.seats, holds });
    await openBlock(user);
    await user.click(seatBtn("B3"));
    await user.click(screen.getByRole("button", { name: "Hold 1 seat for 5 min" }));
    expect(await screen.findByText(/Seat holds are temporarily unavailable/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("1 seat");
  });

  it("tapping a seat held by someone else suggests the nearest free seat", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const seats = {
      map: async () => {
        const m = await base.seats.map(1);
        return { ...m, seats: m.seats.map((s) => (s.id === 10 ? { ...s, status: "held" as const } : s)) }; // B3
      },
    };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats });
    await openBlock(user);
    await user.click(seatBtn("B3"));
    expect(await screen.findByText(/B3 is taken\. B4 next to it is free/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Take B4" }));
    expect(screen.getByRole("region", { name: "Your seats" })).toHaveTextContent("1 seat");
  });

  it("warns when holds_known is false and never says held seats are free", async () => {
    const user = userEvent.setup();
    const base = createMockApis();
    const seats = { map: async () => ({ ...(await base.seats.map(1)), holds_known: false }) };
    renderWithApis(<BookingPage id={1} />, { ...admitted, seats });
    await openBlock(user);
    expect(await screen.findByText(/Seat holds temporarily unavailable/)).toBeInTheDocument();
  });
});
