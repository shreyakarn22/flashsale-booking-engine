import { describe, expect, it } from "vitest";
import { FALLBACK_TEAM_COLOR, teamColor } from "./teams";

describe("teamColor", () => {
  it("knows the franchise colours", () => {
    expect(teamColor("MI")).toBe("#2F6FD6");
    expect(teamColor("CSK")).toBe("#E7C04A");
  });
  it("falls back to a neutral colour for unknown or missing codes", () => {
    expect(teamColor("ZZZ")).toBe(FALLBACK_TEAM_COLOR);
    expect(teamColor(null)).toBe(FALLBACK_TEAM_COLOR);
  });
});
