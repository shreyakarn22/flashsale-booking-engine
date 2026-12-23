import type { BookingOut, OrderSeatOut } from "@/api/types";
import { buildIcs } from "./ics";

/** Block, then row, then seat number: the order seats are printed in. */
export function sortOrderSeats(seats: OrderSeatOut[]): OrderSeatOut[] {
  return [...seats].sort(
    (a, b) =>
      (a.block_code ?? "").localeCompare(b.block_code ?? "") ||
      (a.row_label ?? "").localeCompare(b.row_label ?? "") ||
      (a.seat_number ?? 0) - (b.seat_number ?? 0) ||
      a.seat_id - b.seat_id,
  );
}

export const orderSeatLabel = (s: OrderSeatOut): string =>
  s.row_label && s.seat_number !== null ? `Row ${s.row_label} · Seat ${s.seat_number}` : s.seat_no;

export function bookingIcs(b: BookingOut, nowIso: string): string {
  const seats = sortOrderSeats(b.seats);
  const where = [b.match.venue_name, b.match.city].filter(Boolean).join(", ");
  return buildIcs({
    uid: `${b.id}@flashsale`,
    title: b.match.name,
    startsAtIso: b.match.starts_at,
    location: where,
    description: `Seats: ${seats.map((s) => `${s.block_code ?? ""} ${orderSeatLabel(s)}`.trim()).join("; ")}. Booking ID ${b.id}`,
    nowIso,
  });
}
