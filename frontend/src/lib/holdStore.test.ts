import { beforeEach, describe, expect, it } from "vitest";
import { clearHold, loadHold, saveHold, type StoredHold } from "./holdStore";

const hold: StoredHold = { token: "t1", seatIds: [1, 2], expiresAtMs: 10_000, offsetMs: 0 };

describe("holdStore", () => {
  beforeEach(() => sessionStorage.clear());
  it("saves and loads a live hold", () => {
    saveHold(1, hold);
    expect(loadHold(1, 5_000)).toEqual(hold);
  });
  it("keeps holds apart per show", () => {
    saveHold(1, hold);
    expect(loadHold(2, 5_000)).toBeNull();
  });
  it("drops an expired hold, using the server offset", () => {
    saveHold(1, { ...hold, offsetMs: 6_000 });
    // local 5 000 + offset 6 000 = 11 000 > expiry 10 000
    expect(loadHold(1, 5_000)).toBeNull();
    expect(sessionStorage.getItem("flashsale.hold.1")).toBeNull();
  });
  it("ignores corrupt storage", () => {
    sessionStorage.setItem("flashsale.hold.1", "{nope");
    expect(loadHold(1, 0)).toBeNull();
  });
  it("clears", () => {
    saveHold(1, hold);
    clearHold(1);
    expect(loadHold(1, 0)).toBeNull();
  });
});
