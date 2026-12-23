import { describe, expect, it } from "vitest";
import { formatMatchWhen, formatOpens, istDayKey } from "./time";

describe("formatMatchWhen (IST)", () => {
  it("shows weekday, day, month and 12-hour time in India", () => {
    expect(formatMatchWhen("2026-12-23T14:00:00Z")).toBe("Wed 23 Dec · 7:30 PM");
  });
  it("uses the Indian date even when UTC is still the previous day", () => {
    // 20:00Z on the 22nd is 1:30 AM on the 23rd in India.
    expect(formatMatchWhen("2026-12-22T20:00:00Z")).toBe("Wed 23 Dec · 1:30 AM");
  });
});

describe("istDayKey", () => {
  it("returns the Indian calendar day", () => {
    expect(istDayKey("2026-12-22T20:00:00Z")).toBe("2026-12-23");
    expect(istDayKey("2026-12-23T14:00:00Z")).toBe("2026-12-23");
  });
});

describe("formatOpens", () => {
  const now = new Date("2026-12-26T00:00:00Z"); // 5:30 AM IST on the 26th
  it('says "today" when the sale opens on the same Indian day', () => {
    expect(formatOpens("2026-12-26T12:30:00Z", now)).toBe("Opens 6:00 PM today");
  });
  it("names the day when it opens on another day", () => {
    expect(formatOpens("2026-12-27T12:30:00Z", now)).toBe(
      "Opens Sun 27 Dec, 6:00 PM",
    );
  });
  it("falls back when there is no opening time", () => {
    expect(formatOpens(null, now)).toBe("Opens soon");
  });
});
