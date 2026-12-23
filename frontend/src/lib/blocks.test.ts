import { describe, expect, it } from "vitest";
import { MOCK_BLOCKS } from "@/api/mock/fixtures";
import type { BlockOut } from "@/api/types";
import {
  BAND_COLORS,
  SOLD_OUT_COLOR,
  blockAllIn,
  blockAriaLabel,
  blockFill,
  isDimmed,
  priceBands,
} from "./blocks";

const byCode = (code: string): BlockOut =>
  MOCK_BLOCKS.find((b) => b.block_code === code)!;

describe("blockAllIn", () => {
  it("adds the fee from the API to the price", () => {
    expect(blockAllIn(byCode("N.L"))).toBe(764500);
  });
});

describe("priceBands", () => {
  it("lists distinct all-in prices ascending with a colour each", () => {
    const bands = priceBands(MOCK_BLOCKS);
    expect(bands.map((b) => b.paise)).toEqual([
      165000, 275000, 385000, 495000, 764500,
    ]);
    expect(bands.map((b) => b.color)).toEqual(BAND_COLORS);
  });
  it("reuses the last colour if there are more prices than colours", () => {
    const many = [1, 2, 3, 4, 5, 6].map((n) => ({
      ...MOCK_BLOCKS[0],
      block_code: `X${n}`,
      price_paise: n * 100000,
      fee_paise: 0,
    }));
    const bands = priceBands(many);
    expect(bands).toHaveLength(6);
    expect(bands[5].color).toBe(BAND_COLORS[4]);
  });
});

describe("blockFill", () => {
  it("colours by price band", () => {
    const bands = priceBands(MOCK_BLOCKS);
    expect(blockFill(byCode("NE.U"), bands)).toBe(BAND_COLORS[0]);
    expect(blockFill(byCode("N.L"), bands)).toBe(BAND_COLORS[4]);
  });
  it("greys out a sold-out block", () => {
    const sold = { ...byCode("N.L"), seats_left: 0 };
    expect(blockFill(sold, priceBands(MOCK_BLOCKS))).toBe(SOLD_OUT_COLOR);
  });
});

describe("isDimmed", () => {
  it("dims nothing when no price is picked", () => {
    expect(MOCK_BLOCKS.some((b) => isDimmed(b, null))).toBe(false);
  });
  it("dims blocks whose all-in price is not the picked one", () => {
    const dimmed = MOCK_BLOCKS.filter((b) => isDimmed(b, 764500));
    expect(dimmed).toHaveLength(11);
    expect(isDimmed(byCode("N.L"), 764500)).toBe(false);
  });
  it("always dims a sold-out block", () => {
    expect(isDimmed({ ...byCode("N.L"), seats_left: 0 }, null)).toBe(true);
  });
});

describe("blockAriaLabel", () => {
  it("names stand, level, all-in price, view and seats left", () => {
    expect(blockAriaLabel(byCode("N.L"))).toBe(
      "North Pavilion · Lower, ₹7,645, view 98 out of 100, 41 left",
    );
  });
  it("says sold out instead of a price", () => {
    expect(blockAriaLabel({ ...byCode("N.U"), seats_left: 0 })).toBe(
      "North Pavilion · Upper, sold out",
    );
  });
  it("omits the view when the API has none", () => {
    expect(
      blockAriaLabel({ ...byCode("N.U"), best_view_score: null }),
    ).toBe("North Pavilion · Upper, ₹4,950, 41 left");
  });
});
