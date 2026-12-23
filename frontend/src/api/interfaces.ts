// One interface per API group. Each has a live and a mock implementation.
import type {
  BookingOut,
  SeatChange,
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

export interface SeatStreamHandlers {
  /** The connection is open (not yet the first data). */
  onOpen(): void;
  /** The whole seat map; always the first event after a (re)connect. */
  onSnapshot(map: SeatMapOut): void;
  /** One change: these seats are now held / available / booked. */
  onSeats(change: SeatChange): void;
  /** The connection failed or ended. The caller closes it and reconnects. */
  onError(): void;
}

export interface SeatsApi {
  map(showId: number): Promise<SeatMapOut>;
  /**
   * Live seat map over SSE. Returns a function that closes the connection.
   * Optional: an implementation without it is simply polled.
   */
  stream?(showId: number, handlers: SeatStreamHandlers): () => void;
}

/** QueueOut plus the response's Date header, to correct the turn countdown for a wrong local clock. */
export type QueueStatus = QueueOut & { serverDate?: string | null };

export interface QueueApi {
  /** Safe to repeat: joining again returns the same place. */
  join(showId: number, userId: string): Promise<QueueStatus>;
  status(showId: number, userId: string): Promise<QueueStatus>;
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
