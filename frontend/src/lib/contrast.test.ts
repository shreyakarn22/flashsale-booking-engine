import { describe, expect, it } from "vitest";
import { contrastRatio, DARK_TEXT, LIGHT_TEXT, readableTextOn } from "./contrast";
import { FALLBACK_TEAM_COLOR, TEAM_CODES, teamColor } from "./teams";

describe("contrastRatio", () => {
  it("is 21 for black on white and 1 for the same colour", () => {
    expect(contrastRatio("#000000", "#FFFFFF")).toBeCloseTo(21, 1);
    expect(contrastRatio("#A99BFF", "#A99BFF")).toBeCloseTo(1, 5);
  });
  it("does not care which colour is first", () => {
    expect(contrastRatio("#2F6FD6", "#FFFFFF")).toBeCloseTo(contrastRatio("#FFFFFF", "#2F6FD6"), 8);
  });
});

describe("readableTextOn", () => {
  it("dark text on a light colour, light text on a dark colour", () => {
    expect(readableTextOn("#E7C04A")).toBe(DARK_TEXT);
    expect(readableTextOn("#2C4A73")).toBe(LIGHT_TEXT);
  });
});

describe("team badges", () => {
  it.each([...TEAM_CODES, "unknown"])("%s: the badge text has at least 4.5:1 contrast", (code) => {
    const bg = code === "unknown" ? FALLBACK_TEAM_COLOR : teamColor(code);
    expect(contrastRatio(bg, readableTextOn(bg))).toBeGreaterThanOrEqual(4.5);
  });
});
