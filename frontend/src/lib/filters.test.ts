import { describe, expect, it } from "vitest";
import { MOCK_SHOWS } from "@/api/mock/fixtures";
import { citiesOf, countText, dateOptions, filterShows } from "./filters";

describe("citiesOf", () => {
  it("lists each city once, sorted", () => {
    expect(citiesOf(MOCK_SHOWS)).toEqual(["Bengaluru", "Chennai", "Mumbai"]);
  });
  it("skips shows without a city", () => {
    expect(citiesOf([{ ...MOCK_SHOWS[0], city: null }])).toEqual([]);
  });
});

describe("dateOptions", () => {
  it("lists each Indian match day once, oldest first", () => {
    expect(dateOptions(MOCK_SHOWS).map((d) => d.key)).toEqual([
      "2026-12-23",
      "2026-12-24",
      "2026-12-26",
      "2026-12-28",
      "2026-12-30",
      "2026-12-31",
    ]);
  });
  it("gives a weekday and day number for the chip", () => {
    expect(dateOptions(MOCK_SHOWS)[0]).toEqual({
      key: "2026-12-23",
      dow: "Wed",
      day: "23",
    });
  });
});

describe("filterShows", () => {
  it("returns everything with no filters", () => {
    expect(filterShows(MOCK_SHOWS, null, null)).toHaveLength(6);
  });
  it("filters by city", () => {
    expect(filterShows(MOCK_SHOWS, "Chennai", null).map((s) => s.id)).toEqual([
      3, 6,
    ]);
  });
  it("filters by date", () => {
    expect(filterShows(MOCK_SHOWS, null, "2026-12-24").map((s) => s.id)).toEqual(
      [2],
    );
  });
  it("combines city and date", () => {
    expect(filterShows(MOCK_SHOWS, "Mumbai", "2026-12-24")).toEqual([]);
    expect(filterShows(MOCK_SHOWS, "Mumbai", "2026-12-28")).toHaveLength(1);
  });
});

describe("countText", () => {
  it("pluralises", () => {
    expect(countText(0)).toBe("0 matches");
    expect(countText(1)).toBe("1 match");
    expect(countText(6)).toBe("6 matches");
  });
});
