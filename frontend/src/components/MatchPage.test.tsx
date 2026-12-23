import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { MOCK_SHOWS, MOCK_STATS, mockDetail } from "@/api/mock/fixtures";
import { renderWithApis } from "@/test-utils";
import { MatchPage } from "./MatchPage";

const NOW = new Date("2026-12-26T00:00:00Z");
const blocks = (container: HTMLElement) =>
  Array.from(container.querySelectorAll<SVGGElement>("[data-block]"));

async function loaded(id = 1) {
  const r = renderWithApis(<MatchPage id={id} now={NOW} />);
  await screen.findByRole("heading", { level: 1 });
  return r;
}

describe("MatchPage", () => {
  it("shows a loading skeleton first", () => {
    renderWithApis(<MatchPage id={1} now={NOW} />);
    expect(screen.getByRole("status", { name: "Loading match" })).toBeInTheDocument();
  });

  it("shows the hero", async () => {
    await loaded();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Mumbai vs Chennai");
    expect(
      screen.getByText("Wankhede Stadium, Mumbai · Wed 23 Dec · 7:30 PM"),
    ).toBeInTheDocument();
    expect(screen.getByText("High demand · waiting room is on")).toBeInTheDocument();
  });

  it("draws 12 blocks, coloured by price", async () => {
    const { container } = await loaded();
    const all = blocks(container);
    expect(all).toHaveLength(12);
    const fills = new Set(all.map((b) => b.querySelector("path.fill")!.getAttribute("fill")));
    expect(fills.size).toBe(5);
    expect(all[0].getAttribute("aria-label")).toBe(
      "North Pavilion · Lower, ₹7,645, view 98 out of 100, 41 left",
    );
  });

  it("has price chips for each all-in price, and dims other blocks when one is picked", async () => {
    const { container } = await loaded();
    const user = userEvent.setup();
    const group = screen.getByRole("group", { name: "Filter by price" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "All prices",
      "₹1,650",
      "₹2,750",
      "₹3,850",
      "₹4,950",
      "₹7,645",
    ]);
    expect(blocks(container).filter((b) => b.dataset.dimmed === "true")).toHaveLength(0);
    await user.click(within(group).getByRole("button", { name: "₹7,645" }));
    const lit = blocks(container).filter((b) => b.dataset.dimmed === "false");
    expect(lit.map((b) => b.dataset.block)).toEqual(["N.L"]);
    expect(within(group).getByRole("button", { name: "₹7,645" })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(group).getByRole("button", { name: "All prices" }));
    expect(blocks(container).filter((b) => b.dataset.dimmed === "true")).toHaveLength(0);
  });

  it("draws the map from the API's layout_key; an unknown or missing key shows a note, not a wrong map", async () => {
    for (const key of ["no-such-ground", null]) {
      const shows = {
        list: async () => MOCK_SHOWS,
        detail: async () => ({ ...mockDetail(MOCK_SHOWS[0]), layout_key: key }),
      };
      const r = renderWithApis(<MatchPage id={1} now={NOW} />, { shows });
      await screen.findByRole("heading", { level: 1 });
      expect(blocks(r.container)).toHaveLength(0);
      expect(screen.getByText(/stadium map isn.t available/i)).toBeInTheDocument();
      r.unmount();
    }
  });

  it("shows block info on hover and on focus, and a hint at rest", async () => {
    const { container } = await loaded();
    const user = userEvent.setup();
    const strip = screen.getByTestId("info-strip");
    expect(strip).toHaveTextContent("Hover a block");
    await user.hover(blocks(container)[0]);
    expect(strip).toHaveTextContent("North Pavilion · Lower");
    expect(strip).toHaveTextContent("Straight behind the bowler’s arm");
    expect(strip).toHaveTextContent("View 98/100");
    expect(strip).toHaveTextContent("₹7,645");
    blocks(container)[2].focus();
    await waitFor(() => expect(strip).toHaveTextContent("North-East · Lower"));
    expect(strip).toHaveTextContent("Angled view of the pitch");
  });

  it("preview mode: blocks are not links or buttons", async () => {
    const { container } = await loaded();
    expect(container.querySelectorAll("svg a, svg button")).toHaveLength(0);
  });

  it("shows the waiting room with live numbers from the API", async () => {
    await loaded();
    expect(screen.getByText("4,210")).toBeInTheDocument();
    expect(screen.getByText("fans in line")).toBeInTheDocument();
    expect(
      await screen.findByText(/We let 10 fans in every second\./),
    ).toBeInTheDocument();
    expect(screen.getByText("386 of 500 seats left")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Join queue" })).toHaveAttribute(
      "href",
      "/matches/1/queue",
    );
  });

  it("uses the admit rate from the stats endpoint, never a fixed 50", async () => {
    renderWithApis(<MatchPage id={1} now={NOW} />, {
      queueStats: { get: async () => ({ ...MOCK_STATS, admit_per_second: 25 }) },
    });
    expect(await screen.findByText(/We let 25 fans in every second\./)).toBeInTheDocument();
  });

  it("when the waiting room is off: no queue numbers, a Book tickets link", async () => {
    await loaded(4);
    expect(screen.queryByText("fans in line")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Book tickets" })).toHaveAttribute(
      "href",
      "/matches/4/book",
    );
    expect(screen.queryByText("High demand · waiting room is on")).not.toBeInTheDocument();
  });

  it("rules card quotes the fee from the API", async () => {
    await loaded();
    expect(screen.getByText("Prices shown include the 10% booking fee.")).toBeInTheDocument();
    expect(screen.getByText("Seats are held for 5 minutes while you pay.")).toBeInTheDocument();
  });

  it("shows Match not found for an unknown id", async () => {
    const detail = vi
      .fn()
      .mockRejectedValue(new ApiError("Show not found", 404, "show_not_found"));
    renderWithApis(<MatchPage id={999} now={NOW} />, {
      shows: { list: vi.fn(), detail },
    });
    expect(await screen.findByText("Match not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to matches" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  });

  it("shows Can't reach the server with Retry when the backend is down", async () => {
    const detail = vi
      .fn()
      .mockRejectedValueOnce(new ApiError("down", null, "network_error"))
      .mockResolvedValue(mockDetail(MOCK_SHOWS[0]));
    renderWithApis(<MatchPage id={1} now={NOW} />, {
      shows: { list: vi.fn(), detail },
    });
    expect(await screen.findByText("Can't reach the server")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Mumbai vs Chennai");
  });
});
