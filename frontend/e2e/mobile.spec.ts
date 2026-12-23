import { expect, test } from "@playwright/test";
import { openBooking, openNorthLower, seat } from "./helpers";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

test("phone: the seat layout scrolls and zooms, and nothing makes the page scroll sideways", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);

  const layout = page.getByTestId("seat-layout");
  await expect(layout).toHaveCSS("transform", /matrix\(1\.4, 0, 0, 1\.4/); // starts at 1.4x

  // The layout box scrolls sideways inside itself ...
  const sizes = await page.getByTestId("seat-scroll").evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
  expect(sizes.scroll).toBeGreaterThan(sizes.client);
  // ... but the page itself does not.
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  // Seats are far enough apart for a finger (centre to centre >= 44 px).
  const a = await seat(page, "B", 4).boundingBox();
  const b = await seat(page, "B", 5).boundingBox();
  expect(a && b && Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(44);

  await page.getByRole("button", { name: "Zoom out" }).click();
  await expect(layout).toHaveCSS("transform", /matrix\(1\.2, 0, 0, 1\.2/);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(layout).toHaveCSS("transform", /matrix\(1\.6, 0, 0, 1\.6/);
});

test("phone: Held for you is a bottom sheet with the timer and Pay always in view", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await seat(page, "B", 3).tap();
  await seat(page, "B", 4).tap();
  await page.getByRole("button", { name: /^Hold 2 seats for 5 min$/ }).tap();

  const sheet = page.getByRole("region", { name: "Held for you" });
  await expect(sheet).toHaveAttribute("data-variant", "sheet");
  const box = await sheet.boundingBox();
  expect(box && Math.round(box.y + box.height)).toBe(844); // glued to the bottom edge
  await expect(sheet.getByRole("timer")).toBeInViewport();
  await expect(sheet.getByRole("link", { name: /^Pay ₹/ })).toBeInViewport();

  // Still there after scrolling the page.
  await page.mouse.wheel(0, 600);
  await expect(sheet.getByRole("link", { name: /^Pay ₹/ })).toBeInViewport();

  await sheet.getByRole("button", { name: "Show details" }).tap();
  await expect(sheet.getByRole("button", { name: "Release seats" })).toBeVisible();
});

test("phone: the pay page also works", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await seat(page, "C", 3).tap();
  await seat(page, "C", 4).tap();
  await page.getByRole("button", { name: /^Hold 2 seats for 5 min$/ }).tap();
  await page.getByRole("region", { name: "Held for you" }).getByRole("link", { name: /^Pay ₹/ }).tap();
  await expect(page.getByRole("heading", { name: "Pay for your tickets" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("button", { name: /^Pay ₹/ }).tap();
  await expect(page.getByRole("heading", { name: "You're going!" })).toBeVisible();
});
