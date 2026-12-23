import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { row } from "@/lib/seat-fixtures";
import { SeatLayout } from "./SeatLayout";

const seats = [...row("A", [90, 90, 90], 1), ...row("B", [80, 80, 80, 80], 10, { status: "available" })];
seats[1] = { ...seats[1], status: "held" }; // A2 is held by someone else

function setup(over: Partial<React.ComponentProps<typeof SeatLayout>> = {}) {
  const onSeatClick = vi.fn();
  const utils = render(
    <SeatLayout
      seats={seats}
      straight={false}
      selected={new Set()}
      held={new Set()}
      holdActive={false}
      showBest={false}
      onSeatClick={onSeatClick}
      onHoverSeat={() => {}}
      {...over}
    />,
  );
  return { onSeatClick, ...utils };
}
const seatEl = (label: string) => screen.getByRole("button", { name: new RegExp(`Row ${label[0]} seat ${label.slice(1)},`) });

function mockMatchMedia(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    (query: string) => ({ matches, media: query, addEventListener: () => {}, removeEventListener: () => {} }),
  );
}
afterEach(() => vi.unstubAllGlobals());

describe("SeatLayout: keyboard", () => {
  it("only one seat is in the tab order (roving tabindex)", () => {
    setup();
    const stops = screen.getAllByRole("button").filter((b) => b.getAttribute("tabindex") === "0");
    expect(stops).toHaveLength(1);
  });

  it("Tab lands on a seat; arrow keys move focus along the row and between rows", async () => {
    const user = userEvent.setup();
    setup();
    await user.tab();
    expect(document.activeElement).toBe(seatEl("A1"));
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(seatEl("A2"));
    await user.keyboard("{ArrowDown}");
    expect(document.activeElement?.getAttribute("data-seat")).toMatch(/^B/);
    await user.keyboard("{ArrowUp}");
    expect(document.activeElement?.getAttribute("data-seat")).toMatch(/^A/);
  });

  it("the arrow keys do not go past the edge of the row", async () => {
    const user = userEvent.setup();
    setup();
    await user.tab();
    await user.keyboard("{ArrowLeft}");
    expect(document.activeElement).toBe(seatEl("A1"));
  });

  it("the focused seat becomes the single tab stop", async () => {
    const user = userEvent.setup();
    setup();
    await user.tab();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(seatEl("A3")).toHaveAttribute("tabindex", "0");
    expect(seatEl("A1")).toHaveAttribute("tabindex", "-1");
  });

  it("Enter and Space toggle the focused seat", async () => {
    const user = userEvent.setup();
    const { onSeatClick } = setup();
    await user.tab();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");
    expect(onSeatClick).toHaveBeenCalledTimes(2);
    expect(onSeatClick.mock.calls[0][0].id).toBe(1);
  });

  it("a held seat can be reached and is announced, but is marked aria-disabled", async () => {
    const user = userEvent.setup();
    setup();
    await user.tab();
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(seatEl("A2"));
    expect(seatEl("A2")).toHaveAttribute("aria-disabled", "true");
    expect(seatEl("A2")).toHaveAccessibleName(/held by someone else/);
  });

  it("explains the keys to screen-reader users", () => {
    setup();
    expect(screen.getByRole("group", { name: /seats/i })).toHaveAccessibleDescription(/arrow keys/i);
  });
});

describe("SeatLayout: small screens", () => {
  it("no zoom buttons on a big screen", () => {
    mockMatchMedia(false);
    setup();
    expect(screen.queryByRole("button", { name: "Zoom in" })).toBeNull();
  });

  it("on a phone: starts at 1.4x, buttons zoom in and out, and stop at the limits", async () => {
    mockMatchMedia(true);
    const user = userEvent.setup();
    setup();
    const scaled = () => screen.getByTestId("seat-layout").style.transform;
    expect(scaled()).toBe("scale(1.4)");
    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(scaled()).toBe("scale(1.6)");
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(scaled()).toBe("scale(1.2)");
    for (let i = 0; i < 6; i++) await user.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(scaled()).toBe("scale(0.6)");
    expect(screen.getByRole("button", { name: "Zoom out" })).toBeDisabled();
  });

  it("the layout scrolls inside its own box", () => {
    mockMatchMedia(true);
    setup();
    const scroller = screen.getByTestId("seat-scroll");
    expect(scroller.className).toContain("overflow-auto");
  });
});
