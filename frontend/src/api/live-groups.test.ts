import { describe, expect, it } from "vitest";
import { DEFAULT_LIVE_GROUPS, parseLiveGroups, pick } from "./live-groups";

describe("parseLiveGroups", () => {
  it("defaults to shows, queue-stats, queue, seats, holds, payments and bookings when unset", () => {
    expect([...parseLiveGroups(undefined)].sort()).toEqual(
      [...DEFAULT_LIVE_GROUPS].sort(),
    );
    expect([...parseLiveGroups(undefined)].sort()).toEqual([
      "bookings",
      "holds",
      "payments",
      "queue",
      "queue-stats",
      "seats",
      "shows",
    ]);
  });
  it("reads a comma list and ignores spaces", () => {
    expect([...parseLiveGroups(" shows , holds ")].sort()).toEqual([
      "holds",
      "shows",
    ]);
  });
  it("an empty string means everything is mocked", () => {
    expect(parseLiveGroups("").size).toBe(0);
  });
  it("ignores unknown group names", () => {
    expect([...parseLiveGroups("shows,banana")]).toEqual(["shows"]);
  });
});

describe("pick", () => {
  const live = { name: "live" };
  const mock = { name: "mock" };
  it("returns the live implementation for a live group", () => {
    expect(pick("shows", new Set(["shows"]), live, mock)).toBe(live);
  });
  it("returns the mock implementation otherwise", () => {
    expect(pick("holds", new Set(["shows"]), live, mock)).toBe(mock);
  });
});

describe("empty NEXT_PUBLIC_LIVE_GROUPS", () => {
  it("set but empty is all mocked and never falls back to the code default", () => {
    const live = parseLiveGroups("");
    expect(live.size).toBe(0);
    expect(live.size).not.toBe(DEFAULT_LIVE_GROUPS.length);
  });
  it("only a missing variable uses the default", () => {
    expect(parseLiveGroups(undefined).size).toBe(DEFAULT_LIVE_GROUPS.length);
  });
  it("whitespace only is also all mocked", () => {
    expect(parseLiveGroups("  ").size).toBe(0);
  });
  it("includes payments and bookings in the default", () => {
    expect(DEFAULT_LIVE_GROUPS).toContain("payments");
    expect(DEFAULT_LIVE_GROUPS).toContain("bookings");
  });
});
