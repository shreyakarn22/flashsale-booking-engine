import { describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch, errorKind } from "./client";

const json = (body: unknown, status = 200) =>
  Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    }),
  );

// Runs a call that must fail and hands back the error.
const failure = (p: Promise<unknown>) =>
  p.then(
    () => {
      throw new Error("expected the call to fail");
    },
    (e: unknown) => e as ApiError,
  );

describe("apiFetch", () => {
  it("returns parsed JSON on success", async () => {
    const f = vi.fn().mockReturnValue(json({ ok: 1 }));
    await expect(apiFetch("/shows", undefined, f)).resolves.toEqual({ ok: 1 });
    expect(f).toHaveBeenCalledWith("/api/shows", undefined);
  });
  it("throws a not_found error on 404 and keeps the API message", async () => {
    const f = () =>
      json({ error: { code: "show_not_found", message: "Show not found" } }, 404);
    const err = await failure(apiFetch("/shows/9", undefined, f));
    expect(err).toBeInstanceOf(ApiError);
    expect(errorKind(err)).toBe("not_found");
    expect(err.status).toBe(404);
    expect(err.code).toBe("show_not_found");
    expect(err.message).toBe("Show not found");
  });
  it("throws an unreachable error on 5xx", async () => {
    const err = await failure(apiFetch("/shows", undefined, () =>
      json({}, 502),
    ));
    expect(errorKind(err)).toBe("unreachable");
  });
  it("throws an unreachable error when fetch itself fails", async () => {
    const err = await failure(apiFetch("/shows", undefined, () =>
      Promise.reject(new TypeError("Failed to fetch")),
    ));
    expect(errorKind(err)).toBe("unreachable");
    expect(err.status).toBeNull();
  });
  it("treats other 4xx as a plain error", async () => {
    const err = await failure(apiFetch("/x", undefined, () => json({}, 422)));
    expect(errorKind(err)).toBe("other");
  });
});

describe("errorKind", () => {
  it("is other for non-API errors", () => {
    expect(errorKind(new Error("boom"))).toBe("other");
  });
});

describe("apiFetch error details", () => {
  it("keeps details and Retry-After on the error", async () => {
    const f = () =>
      Promise.resolve(
        new Response(
          JSON.stringify({ error: { code: "rate_limited", message: "Too many", details: { seat_ids: [4] } } }),
          { status: 429, headers: { "Retry-After": "7" } },
        ),
      );
    const err = await failure(apiFetch("/holds", undefined, f));
    expect(err.retryAfterSeconds).toBe(7);
    expect(err.details).toEqual({ seat_ids: [4] });
  });
  it("returns undefined for a 204", async () => {
    const f = () => Promise.resolve(new Response(null, { status: 204 }));
    await expect(apiFetch("/holds/t", { method: "DELETE" }, f)).resolves.toBeUndefined();
  });
});
