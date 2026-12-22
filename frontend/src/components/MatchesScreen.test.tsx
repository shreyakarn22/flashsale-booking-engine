import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { MOCK_SHOWS } from "@/api/mock/fixtures";
import { renderWithApis } from "@/test-utils";
import { MatchesScreen } from "./MatchesScreen";

const NOW = new Date("2026-12-26T00:00:00Z");

async function loaded() {
  renderWithApis(<MatchesScreen now={NOW} />);
  await screen.findAllByRole("article");
}

describe("MatchesScreen", () => {
  it("shows a loading skeleton first", () => {
    renderWithApis(<MatchesScreen now={NOW} />);
    expect(screen.getByRole("status", { name: "Loading matches" })).toBeInTheDocument();
    expect(screen.queryAllByRole("article")).toHaveLength(0);
  });

  it("shows the title, the all-in line and 6 matches", async () => {
    await loaded();
    expect(
      screen.getByRole("heading", { name: "Upcoming matches" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("All prices include booking fees. Up to 6 tickets per person."),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(6);
    expect(screen.getByText("6 matches")).toBeInTheDocument();
  });

  it("shows the right badge and action for each status", async () => {
    await loaded();
    const card = (title: string) =>
      screen.getByRole("heading", { name: title }).closest("article")!;
    const q = within(card("Mumbai vs Chennai"));
    expect(q.getByText("Queue live · 4,210 waiting")).toBeInTheDocument();
    expect(q.getByRole("link", { name: "Join queue" })).toHaveAttribute(
      "href",
      "/matches/1",
    );
    const f = within(card("Bengaluru vs Kolkata"));
    expect(f.getByText("Filling fast")).toBeInTheDocument();
    expect(f.getByRole("link", { name: "Book tickets" })).toBeInTheDocument();
    const o = within(card("Chennai vs Rajasthan"));
    expect(o.getByText("Opens 6:00 AM today")).toBeInTheDocument();
    expect(o.getByRole("button", { name: "Notify me" })).toBeInTheDocument();
    const on = within(card("Mumbai vs Delhi"));
    expect(on.getByText("On sale")).toBeInTheDocument();
    const s = within(card("Bengaluru vs Hyderabad"));
    expect(s.getAllByText("Sold out")).toHaveLength(2); // badge + disabled button
    expect(s.getByRole("button", { name: "Sold out" })).toBeDisabled();
  });

  it("shows the API's minimum all-in price, formatted", async () => {
    await loaded();
    const card = screen.getByRole("heading", { name: "Mumbai vs Chennai" }).closest("article")!;
    expect(within(card).getByText("All-in from")).toBeInTheDocument();
    expect(within(card).getByText("₹1,650")).toBeInTheDocument();
  });

  it("shows the team short codes and the Indian date and time", async () => {
    await loaded();
    const card = screen.getByRole("heading", { name: "Mumbai vs Chennai" }).closest("article")!;
    expect(within(card).getByText("MI")).toBeInTheDocument();
    expect(within(card).getByText("CSK")).toBeInTheDocument();
    expect(within(card).getByText("Wed 23 Dec · 7:30 PM")).toBeInTheDocument();
    expect(within(card).getByText("Wankhede Stadium")).toBeInTheDocument();
  });

  it("filters by city and updates the count", async () => {
    await loaded();
    const user = userEvent.setup();
    expect(screen.getByRole("button", { name: "All cities" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "Chennai" }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
    expect(screen.getByText("2 matches")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chennai" })).toHaveAttribute("aria-pressed", "true");
  });

  it("filters by date", async () => {
    await loaded();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Thu 24" }));
    expect(screen.getAllByRole("article")).toHaveLength(1);
    expect(screen.getByText("1 match")).toBeInTheDocument();
  });

  it("shows the empty state when the filters match nothing", async () => {
    await loaded();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Chennai" }));
    await user.click(screen.getByRole("button", { name: "Thu 24" }));
    expect(screen.queryAllByRole("article")).toHaveLength(0);
    expect(
      screen.getByText("No matches for this city and date. Try another date."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Any date" }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
  });

  it("toggles Notify me (client only)", async () => {
    await loaded();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Notify me" }));
    expect(screen.getByRole("button", { name: "We’ll remind you" })).toBeInTheDocument();
  });

  it("shows Can't reach the server with Retry when the backend is down", async () => {
    const list = vi
      .fn()
      .mockRejectedValueOnce(new ApiError("down", null, "network_error"))
      .mockResolvedValue(MOCK_SHOWS);
    renderWithApis(<MatchesScreen now={NOW} />, {
      shows: { list, detail: vi.fn() },
    });
    expect(await screen.findByText("Can't reach the server")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(6));
    expect(list).toHaveBeenCalledTimes(2);
  });
});
