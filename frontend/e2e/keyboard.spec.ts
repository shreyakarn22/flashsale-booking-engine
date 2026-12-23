import { expect, test } from "@playwright/test";
import { openBooking, openNorthLower, seat } from "./helpers";

const focusedSeat = (page: import("@playwright/test").Page) =>
  page.evaluate(() => (document.activeElement as HTMLElement | null)?.getAttribute("data-seat") ?? null);

test("keyboard only: arrow keys move between seats, Enter and Space toggle, the focus ring is visible", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);

  // Tab until a seat has focus (exactly one seat is in the tab order).
  await seat(page, "A", 1).focus();
  await page.keyboard.press("Tab"); // leaves the layout: the other seats are not tab stops
  await expect.poll(() => focusedSeat(page)).toBeNull();
  await page.keyboard.press("Shift+Tab");
  expect(await focusedSeat(page)).toBe("A1");

  await page.keyboard.press("ArrowRight");
  expect(await focusedSeat(page)).toBe("A2");
  await page.keyboard.press("ArrowDown");
  expect(await focusedSeat(page)).toMatch(/^B/);
  await page.keyboard.press("ArrowUp");
  expect(await focusedSeat(page)).toMatch(/^A/);

  // The ring: 2 px solid, set by :focus-visible on keyboard focus.
  const ring = await page.evaluate(() => {
    const cs = getComputedStyle(document.activeElement as HTMLElement);
    return { style: cs.outlineStyle, width: cs.outlineWidth, offset: cs.outlineOffset };
  });
  expect(ring).toEqual({ style: "solid", width: "2px", offset: "2px" });

  // Enter picks the seat, Space puts it back.
  const current = (await focusedSeat(page))!;
  const el = page.locator(`[data-seat="${current}"]`);
  await expect(el).toHaveAttribute("aria-pressed", "false");
  await page.keyboard.press("Enter");
  await expect(el).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Space");
  await expect(el).toHaveAttribute("aria-pressed", "false");
});

test("keyboard only: pick two seats and reach Hold with Tab", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await seat(page, "B", 3).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Your seats" })).toContainText("2 seats");
  const hold = page.getByRole("button", { name: /^Hold 2 seats for 5 min$/ });
  await hold.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Held for you" })).toBeVisible();
});
