import { describe, expect, it } from "vitest";
import { createApis } from "./index";
import { liveApis } from "./live";

describe("createApis", () => {
  it("an empty group list uses a mock for every group", () => {
    const apis = createApis("");
    for (const key of Object.keys(liveApis) as (keyof typeof liveApis)[]) {
      expect(apis[key]).not.toBe(liveApis[key]);
    }
  });
  it("undefined uses the live default groups", () => {
    const apis = createApis(undefined);
    expect(apis.payments).toBe(liveApis.payments);
    expect(apis.bookings).toBe(liveApis.bookings);
  });
});
