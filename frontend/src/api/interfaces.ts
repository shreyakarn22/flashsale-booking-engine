// One interface per API group. Each has a live and a mock implementation.
import type {
  BookingOut,
  HoldCreated,
  MockOutcome,
  PaymentCreated,
  PaymentOut,
  QueueOut,
  QueueStatsOut,
  SeatMapOut,
  ShowDetailOut,
  ShowOut,
} from "./types";

export interface ShowsApi {
  list(): Promise<ShowOut[]>;
  detail(id: number): Promise<ShowDetailOut>;
}

export interface QueueStatsApi {
  get(showId: number): Promise<QueueStatsOut>;
}

export interface SeatsApi {
  map(showId: number): Promise<SeatMapOut>;
}

export interface QueueApi {
  /** Safe to repeat: joining again returns the same place. */
  join(showId: number, userId: string): Promise<QueueOut>;
  status(showId: number, userId: string): Promise<QueueOut>;
}

export interface CreateHoldInput {
  showId: number;
  seatIds: number[];
  userId: string;
  idempotencyKey: string;
}

export interface HoldResult {
  hold: HoldCreated;
  /** The response's Date header, to correct the countdown for a wrong local clock. */
  serverDate: string | null;
}

export interface HoldsApi {
  create(input: CreateHoldInput): Promise<HoldResult>;
  release(token: string): Promise<void>;
}

export interface CreatePaymentInput {
  holdToken: string;
  /** Reused on every retry of the same payment. */
  idempotencyKey: string;
}

export interface PaymentsApi {
  /** Safe to repeat with the same key and body: the backend adds an attempt. */
  create(input: CreatePaymentInput): Promise<PaymentCreated>;
  get(paymentId: string): Promise<PaymentOut>;
  /** Dev mock gateway: finish a pending attempt and send the webhook. */
  mockComplete(attemptId: string, outcome: MockOutcome): Promise<void>;
}

export interface BookingsApi {
  get(bookingId: string): Promise<BookingOut>;
}

export interface Apis {
  shows: ShowsApi;
  queueStats: QueueStatsApi;
  seats: SeatsApi;
  queue: QueueApi;
  holds: HoldsApi;
  payments: PaymentsApi;
  bookings: BookingsApi;
}
