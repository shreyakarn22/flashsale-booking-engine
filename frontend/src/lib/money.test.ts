import { describe, expect, it } from "vitest";
import { allInPaise, formatInr } from "./money";

describe("formatInr", () => {
  it("formats paise as whole rupees", () => {
    expect(formatInr(165000)).toBe("₹1,650");
  });
  it("uses Indian digit grouping", () => {
    expect(formatInr(10000000)).toBe("₹1,00,000");
  });
  it("formats zero", () => {
    expect(formatInr(0)).toBe("₹0");
  });
});

describe("allInPaise", () => {
  it("is the API price plus the API fee", () => {
    expect(allInPaise({ price_paise: 695000, fee_paise: 69500 })).toBe(764500);
  });
  it("matches the formatted all-in price", () => {
    expect(
      formatInr(allInPaise({ price_paise: 150000, fee_paise: 15000 })),
    ).toBe("₹1,650");
  });
});
