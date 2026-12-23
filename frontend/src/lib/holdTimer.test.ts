import { describe, expect, it } from "vitest";
import { formatClock, parseServerTime, remainingMs, serverOffsetMs, timerProgress, timerTone } from "./holdTimer";

describe("timerTone", () => {
  it("is normal above 2:00", () => {
    expect(timerTone(5 * 60_000)).toBe("normal");
    expect(timerTone(120_000)).toBe("normal"); // exactly 2:00
  });
  it("is amber under 2:00", () => {
    expect(timerTone(119_999)).toBe("warning");
    expect(timerTone(60_000)).toBe("warning"); // exactly 1:00
  });
  it("is red under 1:00", () => {
    expect(timerTone(59_999)).toBe("danger");
    expect(timerTone(0)).toBe("danger");
  });
});

describe("remainingMs and the server clock", () => {
  it("uses the server offset, not just the local clock", () => {
    const expires = 1_000_000;
    // The server says 00:15:30 UTC (930 000 ms) while the local clock reads 900 000.
    const offset = serverOffsetMs("Thu, 01 Jan 1970 00:15:30 GMT", 900_000);
    expect(offset).toBe(30_999); // the header's second counts as ending at .999
    expect(remainingMs(expires, 900_000, 30_000)).toBe(70_000);
    expect(remainingMs(expires, 900_000, 0)).toBe(100_000);
  });
  it("never goes below zero", () => {
    expect(remainingMs(1000, 5000, 0)).toBe(0);
  });
  it("treats a missing or bad Date header as no offset", () => {
    expect(serverOffsetMs(null, 123)).toBe(0);
    expect(serverOffsetMs("nonsense", 123)).toBe(0);
  });
});

describe("formatClock / timerProgress", () => {
  it("formats M:SS rounding up", () => {
    expect(formatClock(300_000)).toBe("5:00");
    expect(formatClock(61_000)).toBe("1:01");
    expect(formatClock(59_001)).toBe("1:00");
    expect(formatClock(1)).toBe("0:01");
    expect(formatClock(0)).toBe("0:00");
  });
  it("clamps progress to 0..1", () => {
    expect(timerProgress(150_000)).toBe(0.5);
    expect(timerProgress(900_000)).toBe(1);
    expect(timerProgress(-5)).toBe(0);
  });
});

describe("parseServerTime", () => {
  it("reads zone-less timestamps as UTC, not local time", () => {
    expect(parseServerTime("2026-12-23T14:00:00")).toBe(Date.UTC(2026, 11, 23, 14));
  });
  it("respects an explicit zone", () => {
    expect(parseServerTime("2026-12-23T14:00:00Z")).toBe(Date.UTC(2026, 11, 23, 14));
    expect(parseServerTime("2026-12-23T19:30:00+05:30")).toBe(Date.UTC(2026, 11, 23, 14));
  });
});
