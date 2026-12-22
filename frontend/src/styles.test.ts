import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(process.cwd(), "src/app/globals.css"), "utf8");

describe("reduced motion", () => {
  it("turns off the pulse and pop animations under prefers-reduced-motion", () => {
    const block = css.match(
      /@media \(prefers-reduced-motion: reduce\)\s*\{([\s\S]*?)\n\}/,
    );
    expect(block, "media query exists").not.toBeNull();
    expect(block![1]).toMatch(/\.pulse/);
    expect(block![1]).toMatch(/\.pop/);
    expect(block![1]).toMatch(/animation:\s*none/);
  });
});
