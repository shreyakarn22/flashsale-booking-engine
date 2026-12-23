import { describe, expect, it } from "vitest";
import { etaSeconds, formatEta, peopleBehind, queueProgress } from "./queueEta";

describe("queue ETA", () => {
  it("is ceil(position / admit_per_second)", () => {
    expect(etaSeconds(1, 10)).toBe(1);
    expect(etaSeconds(10, 10)).toBe(1);
    expect(etaSeconds(11, 10)).toBe(2);
    expect(etaSeconds(1240, 50)).toBe(25);
  });
  it("uses the admit rate it is given, never a fixed one", () => {
    expect(etaSeconds(100, 10)).not.toBe(etaSeconds(100, 50));
  });
  it("formats seconds and minutes", () => {
    expect(formatEta(25)).toBe("25 s");
    expect(formatEta(59)).toBe("59 s");
    expect(formatEta(60)).toBe("1 min 0 s");
    expect(formatEta(125)).toBe("2 min 5 s");
  });
  it("tracks progress from the starting position", () => {
    expect(queueProgress(200, 200)).toBe(0);
    expect(queueProgress(200, 50)).toBe(75);
    expect(queueProgress(200, 0)).toBe(100);
    expect(queueProgress(0, 0)).toBe(100);
  });
  it("counts people behind you", () => {
    expect(peopleBehind(100, 30)).toBe(70);
    expect(peopleBehind(10, 30)).toBe(0);
  });
});
