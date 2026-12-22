import { expect, type Page } from "@playwright/test";

// The mocks live inside the page, so a full reload would reset them. Every
// test loads the app once and then moves around with in-app links only.

export const EXPIRED = "Your 5-minute hold ended, so the seats went back on sale.";

/** Show 2 has no waiting room, so /book opens straight onto the stadium. */
export async function openBooking(page: Page) {
  await page.goto("/matches/2/book");
  await expect(page.getByRole("list", { name: "Blocks, best view first" })).toBeVisible();
}

export async function openNorthLower(page: Page) {
  const list = page.getByRole("list", { name: "Blocks, best view first" });
  await list.getByRole("button", { name: /North Pavilion · Lower/ }).click();
  await expect(page.getByRole("heading", { name: /North Pavilion · Lower/ })).toBeVisible();
}

export const seat = (page: Page, row: string, n: number) =>
  page.getByRole("button", { name: new RegExp(`Row ${row} seat ${n},`) });

export async function holdSeats(page: Page, seats: [string, number][]) {
  for (const [row, n] of seats) await seat(page, row, n).click();
  await page.getByRole("button", { name: /^Hold \d seats? for 5 min$/ }).click();
  await expect(page.getByRole("region", { name: "Held for you" })).toBeVisible();
}

/** Someone else takes a seat in the same in-browser mock backend. */
export async function takeSeatAsSomeoneElse(page: Page, showId: number, row: string, n: number) {
  await page.evaluate(
    async ({ showId, row, n }) => {
      type Seat = { id: number; block_code: string | null; row_label: string | null; seat_number: number | null };
      const apis = (
        window as unknown as {
          __flashsaleApis: {
            seats: { map(id: number): Promise<{ seats: Seat[] }> };
            holds: { create(i: object): Promise<unknown> };
          };
        }
      ).__flashsaleApis;
      const map = await apis.seats.map(showId);
      const target = map.seats.find(
        (s) => s.block_code === "N.L" && s.row_label === row && s.seat_number === n,
      );
      if (!target) throw new Error(`no seat ${row}${n}`);
      await apis.holds.create({ showId, seatIds: [target.id], userId: "u-someone1", idempotencyKey: `other-${row}${n}` });
    },
    { showId, row, n },
  );
}
