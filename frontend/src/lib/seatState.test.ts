import { describe, expect, it } from "vitest";
import { bestViewCut, seatUiState } from "./seatState";
import { seat } from "./seat-fixtures";

const none = new Set<number>();

describe("bestViewCut", () => {
  it("takes the score at index floor(0.15 * n) of the sorted non-restricted scores", () => {
    // 20 scores 100..81: floor(0.15 * 20) = 3 -> the 4th highest, 97.
    const seats = Array.from({ length: 20 }, (_, i) => seat({ id: i + 1, view_score: 100 - i }));
    expect(bestViewCut(seats)).toBe(97);
  });
  it("ignores restricted seats when working out the cut", () => {
    const seats = [
      ...Array.from({ length: 20 }, (_, i) => seat({ id: i + 1, view_score: 100 - i })),
      seat({ id: 99, view_score: 100, restricted_view: true }),
    ];
    expect(bestViewCut(seats)).toBe(97);
  });
  it("floors rather than rounds (7 seats: index 1, not 2)", () => {
    const seats = Array.from({ length: 7 }, (_, i) => seat({ id: i + 1, view_score: 90 - i }));
    expect(bestViewCut(seats)).toBe(89);
  });
  it("is null when nothing has a score", () => {
    expect(bestViewCut([seat({ view_score: null })])).toBeNull();
  });
});

describe("seatUiState", () => {
  const base = { selected: none, held: none, showBest: true, cut: 90 };
  it("maps each API status", () => {
    expect(seatUiState({ ...base, seat: seat({ status: "booked" }) })).toBe("sold");
    expect(seatUiState({ ...base, seat: seat({ status: "held" }) })).toBe("held");
    expect(seatUiState({ ...base, seat: seat({ view_score: 50 }) })).toBe("free");
  });
  it("marks restricted free seats, never as best", () => {
    expect(seatUiState({ ...base, seat: seat({ restricted_view: true, view_score: 99 }) })).toBe("restricted");
  });
  it("stars free seats at or above the cut, ties included", () => {
    expect(seatUiState({ ...base, seat: seat({ view_score: 90 }) })).toBe("best");
    expect(seatUiState({ ...base, seat: seat({ view_score: 89 }) })).toBe("free");
  });
  it("shows no stars when the switch is off", () => {
    expect(seatUiState({ ...base, showBest: false, seat: seat({ view_score: 99 }) })).toBe("free");
  });
  it("a seat in my selection or my hold is Yours, even if the API says held", () => {
    const s = seat({ id: 5, status: "held" });
    expect(seatUiState({ ...base, selected: new Set([5]), seat: s })).toBe("yours");
    expect(seatUiState({ ...base, held: new Set([5]), seat: s })).toBe("yours");
  });
  it("a selected seat that someone else has since booked is still reported by selection first", () => {
    // The screen removes it from the selection on the next poll; the state
    // function itself only looks at the sets.
    expect(seatUiState({ ...base, selected: new Set([5]), seat: seat({ id: 5, status: "booked" }) })).toBe("yours");
  });
});
