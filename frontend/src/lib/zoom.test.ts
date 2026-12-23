import { describe, expect, it } from "vitest";
import { clampZoom, pinchZoom, stepZoom, ZOOM_MAX, ZOOM_MIN } from "./zoom";

describe("zoom", () => {
  it("clamps to the limits", () => {
    expect(clampZoom(0.1)).toBe(ZOOM_MIN);
    expect(clampZoom(9)).toBe(ZOOM_MAX);
    expect(clampZoom(1.2)).toBe(1.2);
  });
  it("steps by 0.2 without floating-point drift, and stops at the limits", () => {
    expect(stepZoom(1, 1)).toBe(1.2);
    expect(stepZoom(1.2, 1)).toBe(1.4);
    expect(stepZoom(1.4, -1)).toBe(1.2);
    expect(stepZoom(ZOOM_MAX, 1)).toBe(ZOOM_MAX);
    expect(stepZoom(ZOOM_MIN, -1)).toBe(ZOOM_MIN);
  });
  it("pinch scales by the ratio of finger distances, clamped", () => {
    expect(pinchZoom(1, 100, 150)).toBe(1.5);
    expect(pinchZoom(1, 100, 50)).toBe(ZOOM_MIN);
    expect(pinchZoom(1.4, 100, 400)).toBe(ZOOM_MAX);
  });
  it("a zero start distance changes nothing", () => {
    expect(pinchZoom(1.2, 0, 100)).toBe(1.2);
  });
});
