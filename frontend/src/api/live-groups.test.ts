import { describe, expect, it } from "vitest";
import { DEFAULT_LIVE_GROUPS, parseLiveGroups, pick } from "./live-groups";

describe("parseLiveGroups", () => {
  it("defaults to shows, queue-stats, queue, seats and holds when unset", () => {
    expect([...parseLiveGroups(undefined)].sort()).toEqual(
      [...DEFAULT_LIVE_GROUPS].sort(),
    );
    expect([...parseLiveGroups(undefined)].sort()).toEqual([
      "holds",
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
