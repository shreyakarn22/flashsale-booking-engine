// Thin names for the generated OpenAPI types. Regenerate schema.d.ts with
// `npm run gen:api` after every backend block; never edit it by hand.
import type { components } from "./schema";

export type ShowOut = components["schemas"]["ShowOut"];
export type ShowDetailOut = components["schemas"]["ShowDetailOut"];
export type BlockOut = components["schemas"]["BlockOut"];
export type QueueStatsOut = components["schemas"]["QueueStatsOut"];
export type ShowStatus = components["schemas"]["ShowStatus"];
export type SeatOut = components["schemas"]["SeatOut"];
export type SeatMapOut = components["schemas"]["SeatMapOut"];
export type QueueOut = components["schemas"]["QueueOut"];
export type HoldCreated = components["schemas"]["HoldCreated"];
export type PaymentCreated = components["schemas"]["PaymentCreated"];
export type PaymentOut = components["schemas"]["PaymentOut"];
export type PaymentStatus = PaymentOut["status"];
export type AttemptOut = components["schemas"]["AttemptOut"];
export type BookingOut = components["schemas"]["BookingOut"];
export type OrderSeatOut = components["schemas"]["OrderSeatOut"];
export type MockOutcome = components["schemas"]["MockCompletion"]["outcome"];

/** One `seats` event on the live stream (backend: services/seat_events.py). */
export interface SeatChange {
  type: "seats";
  show_id: number;
  status: components["schemas"]["SeatStatus"];
  seat_ids: number[];
}
