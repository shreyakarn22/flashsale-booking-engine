import { expect, test } from "@playwright/test";
import { openBooking, openNorthLower, seat, takeSeatAsSomeoneElse } from "./helpers";

// Mock mode: the in-browser mock implements the same stream messages as the
// backend (snapshot, then seats changes), so this checks the page's wiring.
test("seat map is Live and another user's hold shows up well before the 3 s poll", async ({ page }) => {
  await openBooking(page);
  await openNorthLower(page);
  await expect(page.getByRole("status").filter({ hasText: "Live" })).toBeVisible();

  await expect(seat(page, "B", 3)).not.toHaveAccessibleName(/held by someone else/);
  const t0 = Date.now();
  await takeSeatAsSomeoneElse(page, 2, "B", 3);
  await expect(seat(page, "B", 3)).toHaveAccessibleName(/held by someone else/, { timeout: 2000 });
  expect(Date.now() - t0).toBeLessThan(2500);
});
