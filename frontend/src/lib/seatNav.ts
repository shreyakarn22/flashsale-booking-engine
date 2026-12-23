// Keyboard movement between seats. Rows are listed top to bottom (row A, the
// one nearest the ground, first); each seat has the x of its centre.
export interface NavSeat {
  id: number;
  x: number;
}
export interface NavRow {
  seats: NavSeat[];
}
export type NavKey = "ArrowLeft" | "ArrowRight" | "ArrowUp" | "ArrowDown" | "Home" | "End";

export const NAV_KEYS: readonly string[] = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];

/** The seat to move focus to, or null when there is nowhere to go. */
export function nextSeatId(rows: NavRow[], currentId: number, key: NavKey): number | null {
  const r = rows.findIndex((row) => row.seats.some((s) => s.id === currentId));
  if (r < 0) return null;
  const row = rows[r].seats;
  const i = row.findIndex((s) => s.id === currentId);
  switch (key) {
    case "ArrowLeft":
      return i > 0 ? row[i - 1].id : null;
    case "ArrowRight":
      return i < row.length - 1 ? row[i + 1].id : null;
    case "Home":
      return i > 0 ? row[0].id : null;
    case "End":
      return i < row.length - 1 ? row[row.length - 1].id : null;
    case "ArrowUp":
    case "ArrowDown": {
      const other = rows[r + (key === "ArrowUp" ? -1 : 1)];
      if (!other || other.seats.length === 0) return null;
      const x = row[i].x;
      let best = other.seats[0];
      for (const s of other.seats) if (Math.abs(s.x - x) < Math.abs(best.x - x)) best = s;
      return best.id;
    }
  }
}
