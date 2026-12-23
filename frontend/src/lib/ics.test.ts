import { describe, expect, it } from "vitest";
import { buildIcs, escapeIcsText } from "./ics";

const input = {
  uid: "b1@flashsale",
  title: "Mumbai vs Chennai",
  startsAtIso: "2026-12-23T14:00:00Z",
  location: "Wankhede Stadium, Mumbai",
  description: "Seats: N.L A1, A2; Booking b1",
  nowIso: "2026-12-22T08:30:15Z",
};

describe("buildIcs", () => {
  const text = buildIcs(input);
  const lines = text.split("\r\n");

  it("is a VCALENDAR with one VEVENT and CRLF line endings", () => {
    expect(lines[0]).toBe("BEGIN:VCALENDAR");
    expect(lines).toContain("BEGIN:VEVENT");
    expect(lines).toContain("END:VEVENT");
    expect(lines.at(-2)).toBe("END:VCALENDAR");
    expect(text.endsWith("\r\n")).toBe(true);
    expect(text.replace(/\r\n/g, "")).not.toMatch(/[\r\n]/);
  });
  it("writes UTC times", () => {
    expect(lines).toContain("DTSTART:20261223T140000Z");
    expect(lines).toContain("DTSTAMP:20261222T083015Z");
    expect(lines).toContain("DTEND:20261223T180000Z");
  });
  it("carries the uid and summary", () => {
    expect(lines).toContain("UID:b1@flashsale");
    expect(lines).toContain("SUMMARY:Mumbai vs Chennai");
  });
  it("escapes commas, semicolons and newlines in text", () => {
    expect(escapeIcsText("a,b;c\nd\\e")).toBe("a\\,b\\;c\\nd\\\\e");
    expect(lines).toContain("LOCATION:Wankhede Stadium\\, Mumbai");
    expect(lines.find((l) => l.startsWith("DESCRIPTION:"))).toBe("DESCRIPTION:Seats: N.L A1\\, A2\\; Booking b1");
  });
  it("folds lines longer than 75 bytes", () => {
    const long = buildIcs({ ...input, description: "x".repeat(200) }).split("\r\n");
    expect(long.every((l) => l.length <= 75)).toBe(true);
  });
});
