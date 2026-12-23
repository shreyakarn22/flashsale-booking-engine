import { expect, test } from "@playwright/test";
import { EXPIRED, holdSeats, openBooking, openNorthLower, seat, takeSeatAsSomeoneElse } from "./helpers";

test("happy path: pick seats, hold, pay, see the ticket", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await holdSeats(page, [["B", 3], ["B", 4]]);

  await page.getByRole("link", { name: /^Pay ₹/ }).click();
  await expect(page.getByRole("heading", { name: "Pay for your tickets" })).toBeVisible();
  await expect(page.getByRole("timer")).toBeVisible();
  // The payment is created on open, so the exact amount shows before paying.
  const payButton = page.getByRole("button", { name: /^Pay ₹/ });
  await expect(payButton).toBeVisible();
  const amount = (await payButton.innerText()).replace("Pay ", "").trim();
  await expect(page.getByText("Total").locator("..")).toContainText(amount);
  await payButton.click();

  await expect(page).toHaveURL(/\/bookings\/.+/);
  await expect(page.getByRole("heading", { name: "You're going!" })).toBeVisible();
  const seats = page.getByRole("list", { name: "Your seats" }).getByRole("listitem");
  await expect(seats).toHaveText(["Row B · Seat 3", "Row B · Seat 4"]);
  await expect(page.getByRole("img", { name: "Ticket QR code" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to matches" })).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Add to calendar" }).click();
  expect((await download).suggestedFilename()).toBe("flashsale-ticket.ics");
});

test("seat conflict: someone takes a seat first and the page suggests a neighbour", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await seat(page, "B", 3).click();
  await seat(page, "B", 4).click();
  await takeSeatAsSomeoneElse(page, 2, "B", 4);

  // The live stream tells the page at once (no Hold click needed): the taken
  // seat leaves my selection and the nearest free neighbour is offered.
  await expect(page.getByText(/Someone just took B4\. .* next to it is free/).first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Your seats" })).toContainText("1 seat");
  await expect(page.getByRole("region", { name: "Held for you" })).toHaveCount(0);
});

test("payment fails, then the retry succeeds on the same payment", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await holdSeats(page, [["C", 3], ["C", 4]]);
  await page.getByRole("link", { name: /^Pay ₹/ }).click();

  const demo = page.getByRole("checkbox", { name: "Demo: make this payment fail" });
  await demo.check();
  const payButton = page.getByRole("button", { name: /^Pay ₹/ });
  const amount = (await payButton.innerText()).replace("Pay ", "").trim();
  await payButton.click();

  const banner = page.getByRole("alert").filter({ hasText: "Payment didn't go through" });
  await expect(banner).toBeVisible();
  await expect(banner).toContainText("You haven't been charged");
  await expect(banner).toContainText("same payment reference");
  const retry = page.getByRole("button", { name: /^Retry ₹/ });
  await expect(retry).toBeVisible();
  await expect(retry).toHaveText(`Retry ${amount}`); // same payment, same amount

  await demo.uncheck();
  await retry.click();
  await expect(page).toHaveURL(/\/bookings\/.+/);
  await expect(page.getByRole("heading", { name: "You're going!" })).toBeVisible();
});

test("hold expiry: after 5 minutes the seats go back on sale", async ({ page }) => {
  await page.clock.install();
  await openBooking(page);
  await openNorthLower(page);
  await holdSeats(page, [["D", 3], ["D", 4]]);

  await page.clock.fastForward("05:01");

  await expect(page.getByText(EXPIRED)).toBeVisible();
  await expect(page.getByRole("region", { name: "Held for you" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /North Pavilion · Lower/ })).toBeVisible();
});
