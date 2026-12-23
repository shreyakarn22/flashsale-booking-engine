import { describe, expect, it } from "vitest";
import { qrMatrix } from "./qr";

describe("qrMatrix", () => {
  it("makes a square matrix of at least 21 modules", () => {
    const m = qrMatrix("flashsale:booking:123");
    expect(m.size).toBeGreaterThanOrEqual(21);
    expect(m.dark.length).toBe(m.size * m.size);
  });
  it("is deterministic and depends on the payload", () => {
    expect(qrMatrix("abc").dark).toEqual(qrMatrix("abc").dark);
    expect(qrMatrix("abc").dark).not.toEqual(qrMatrix("abd").dark);
  });
  it("has the finder pattern in the top-left corner", () => {
    const m = qrMatrix("abc");
    expect([0, 1, 2, 3, 4, 5, 6].every((x) => m.dark[x])).toBe(true);
  });
});
