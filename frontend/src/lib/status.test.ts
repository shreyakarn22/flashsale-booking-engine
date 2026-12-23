import { describe, expect, it } from "vitest";
import type { ShowStatus } from "@/api/types";
import { statusView } from "./status";

const now = new Date("2026-12-26T00:00:00Z");
const show = (
  status: ShowStatus,
  waiting_count: number | null = null,
  sale_opens_at: string | null = null,
) => ({ status, waiting_count, sale_opens_at });

describe("statusView", () => {
  it.each([
    ["on_sale", "On sale", "success", "book", "Book tickets", false],
    ["filling_fast", "Filling fast", "warning", "book", "Book tickets", false],
    ["sold_out", "Sold out", "neutral", "sold_out", "Sold out", false],
  ] as const)("%s", (status, label, tone, action, cta, live) => {
    expect(statusView(show(status), now)).toEqual({
      label,
      tone,
      action,
      ctaLabel: cta,
      live,
    });
  });

  it("queue shows live waiting count and Join queue", () => {
    expect(statusView(show("queue", 4210), now)).toEqual({
      label: "Queue live · 4,210 waiting",
      tone: "accent",
      action: "join",
      ctaLabel: "Join queue",
      live: true,
    });
  });
  it("queue with a zero count says 0 waiting (not hidden)", () => {
    expect(statusView(show("queue", 0), now).label).toBe(
      "Queue live · 0 waiting",
    );
  });
  it("queue without a count drops the number", () => {
    expect(statusView(show("queue", null), now).label).toBe("Queue live");
  });
  it("opens_at shows the opening time and a Notify me action", () => {
    expect(
      statusView(show("opens_at", null, "2026-12-26T12:30:00Z"), now),
    ).toEqual({
      label: "Opens 6:00 PM today",
      tone: "neutral",
      action: "notify",
      ctaLabel: "Notify me",
      live: false,
    });
  });
});
