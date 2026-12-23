import { beforeEach, describe, expect, it } from "vitest";
import {
  clearIdempotencyKey,
  getIdempotencyKey,
  getUserId,
  newIdempotencyKey,
} from "./identity";

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe("getUserId", () => {
  it("makes u- plus 8 random characters", () => {
    expect(getUserId()).toMatch(/^u-[a-z0-9]{8}$/);
  });
  it("is stored and reused on the next call", () => {
    const first = getUserId();
    expect(localStorage.getItem("flashsale.user_id")).toBe(first);
    expect(getUserId()).toBe(first);
  });
  it("repairs a stored value that has the wrong shape", () => {
    localStorage.setItem("flashsale.user_id", "garbage");
    expect(getUserId()).toMatch(/^u-[a-z0-9]{8}$/);
  });
  it("works without storage (server render): fresh id, nothing saved", () => {
    expect(getUserId(null)).toMatch(/^u-[a-z0-9]{8}$/);
  });
});

describe("idempotency keys", () => {
  it("newIdempotencyKey is a UUID", () => {
    expect(newIdempotencyKey()).toMatch(/^[0-9a-f-]{36}$/);
  });
  it("a retry of the same action reuses the same key", () => {
    const a = getIdempotencyKey("pay:7");
    expect(getIdempotencyKey("pay:7")).toBe(a);
  });
  it("different actions get different keys", () => {
    expect(getIdempotencyKey("hold:1")).not.toBe(getIdempotencyKey("pay:1"));
  });
  it("a cleared action gets a new key next time", () => {
    const a = getIdempotencyKey("hold:1");
    clearIdempotencyKey("hold:1");
    expect(getIdempotencyKey("hold:1")).not.toBe(a);
  });
});
