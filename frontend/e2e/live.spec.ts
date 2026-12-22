import { expect, test } from "@playwright/test";

// Optional smoke test against the real backend. Skipped unless E2E_LIVE=1.
// It only reads (matches list, a match page, the pay page with no hold), so it
// never takes seats from the dev database.
test.skip(process.env.E2E_LIVE !== "1", "set E2E_LIVE=1 to run against the real backend");

test("live: matches list, a match page, and the pay page without a hold", async ({ page, request }) => {
  const shows = await request.get("/api/shows");
  expect(shows.ok()).toBe(true);
  const list = (await shows.json()) as { id: number; name: string }[];
  expect(list.length).toBeGreaterThan(0);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: list[0].name })).toBeVisible();

  await page.goto(`/matches/${list[0].id}`);
  await expect(page.getByRole("heading", { name: list[0].name })).toBeVisible();

  await page.goto(`/matches/${list[0].id}/pay`);
  await expect(page.getByText("You have no held seats for this match.")).toBeVisible();
});
