import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { row } from "@/lib/seat-fixtures";
import { HeldCard } from "./HeldCard";

const seats = row("C", [90, 90], 1, { status: "held" });

function mockMatchMedia(matches: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}
afterEach(() => vi.unstubAllGlobals());

const card = (over = {}) => (
  <HeldCard seats={seats} block={null} remainingMs={125_000} payHref="/matches/1/pay" onRelease={() => {}} releasing={false} {...over} />
);

describe("HeldCard", () => {
  it("wide screen: the full card in the page, no sheet", () => {
    mockMatchMedia(false);
    render(card());
    const region = screen.getByRole("region", { name: "Held for you" });
    expect(region).not.toHaveAttribute("data-variant", "sheet");
    expect(screen.getByRole("button", { name: "Release seats" })).toBeVisible();
    expect(screen.queryByRole("button", { name: /details/i })).toBeNull();
  });

  it("under 768 px: a bottom sheet, collapsed to the timer and the Pay link", () => {
    mockMatchMedia(true);
    render(card());
    const sheet = screen.getByRole("region", { name: "Held for you" });
    expect(sheet).toHaveAttribute("data-variant", "sheet");
    expect(sheet.className).toContain("fixed");
    expect(sheet.className).toContain("bottom-0");
    expect(screen.getByRole("timer")).toHaveTextContent("2:05");
    expect(screen.getByRole("link", { name: /^Pay ₹/ })).toHaveAttribute("href", "/matches/1/pay");
    expect(screen.queryByRole("button", { name: "Release seats" })).toBeNull();
    expect(screen.getByRole("button", { name: "Show details" })).toHaveAttribute("aria-expanded", "false");
  });

  it("the sheet expands to show the seats and Release, and collapses again", async () => {
    mockMatchMedia(true);
    const user = userEvent.setup();
    const onRelease = vi.fn();
    render(card({ onRelease }));
    await user.click(screen.getByRole("button", { name: "Show details" }));
    expect(screen.getByRole("button", { name: "Hide details" })).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("button", { name: "Release seats" }));
    expect(onRelease).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Hide details" }));
    expect(screen.queryByRole("button", { name: "Release seats" })).toBeNull();
  });

  it("the sheet keeps the timer colours (amber under 2:00, red under 1:00)", () => {
    mockMatchMedia(true);
    const { rerender } = render(card({ remainingMs: 90_000 }));
    expect(screen.getByRole("timer")).toHaveAttribute("data-tone", "warning");
    rerender(card({ remainingMs: 30_000 }));
    expect(screen.getByRole("timer")).toHaveAttribute("data-tone", "danger");
  });

  it("the sheet leaves room at the end of the page so it never covers content", () => {
    mockMatchMedia(true);
    const { container } = render(card());
    expect(container.querySelector('[data-testid="sheet-spacer"]')).not.toBeNull();
  });
});
