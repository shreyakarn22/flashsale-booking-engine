import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { holdSeats, openBooking, openNorthLower } from "./helpers";

// axe-core on every screen. Serious and critical findings fail the test; the
// message lists each rule with the elements, so a failure says what to fix.
async function expectNoSeriousViolations(page: Page, where: string) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const report = bad.map((v) => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map((n) => `${n.target.join(" ")} -> ${n.any[0]?.message ?? n.failureSummary}`).join(" | ")}`);
  expect(report, `axe violations on ${where}`).toEqual([]);
}

test("axe: Matches and Match page", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectNoSeriousViolations(page, "Matches");
  await page.goto("/matches/2");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectNoSeriousViolations(page, "Match page");
});

test("axe: stadium step, block step, pay page and ticket", async ({ page }) => {
  await openBooking(page);
  await expectNoSeriousViolations(page, "stadium step");

  await openNorthLower(page);
  await expect(page.getByTestId("seat-layout")).toBeVisible();
  await expectNoSeriousViolations(page, "block step");

  await holdSeats(page, [["B", 3], ["B", 4]]);
  await expectNoSeriousViolations(page, "block step with a hold");

  await page.getByRole("link", { name: /^Pay ₹/ }).click();
  await expect(page.getByRole("button", { name: /^Pay ₹/ })).toBeVisible();
  await expectNoSeriousViolations(page, "pay page");

  await page.getByRole("button", { name: /^Pay ₹/ }).click();
  await expect(page.getByRole("heading", { name: "You're going!" })).toBeVisible();
  await expectNoSeriousViolations(page, "ticket");
});

test("axe: waiting room", async ({ page }) => {
  await page.goto("/matches/1/queue");
  await expect(page.getByText(/You.re in line|It.s your turn/)).toBeVisible();
  await expectNoSeriousViolations(page, "waiting room");
});
