import { describe, expect, it } from "vitest";
import { shouldExposeTestHook } from "./testHook";

describe("shouldExposeTestHook", () => {
  it("is on in development when NEXT_PUBLIC_E2E=1", () => {
    expect(shouldExposeTestHook({ NODE_ENV: "development", NEXT_PUBLIC_E2E: "1" })).toBe(true);
  });
  it("is never on in a production build, even with NEXT_PUBLIC_E2E=1", () => {
    expect(shouldExposeTestHook({ NODE_ENV: "production", NEXT_PUBLIC_E2E: "1" })).toBe(false);
  });
  it("is off unless NEXT_PUBLIC_E2E is exactly 1", () => {
    expect(shouldExposeTestHook({ NODE_ENV: "development" })).toBe(false);
    expect(shouldExposeTestHook({ NODE_ENV: "development", NEXT_PUBLIC_E2E: "true" })).toBe(false);
    expect(shouldExposeTestHook({ NODE_ENV: "test", NEXT_PUBLIC_E2E: "" })).toBe(false);
  });
});
