// Flash sale: SEATS x USERS_PER_SEAT users all try to book at once.
// How to run and read it: docs/benchmarks/README.md
//
// Each user sends ONE POST /bookings for one seat, and every seat is wanted by
// exactly USERS_PER_SEAT users, so a correct run is exactly SEATS x 201 and
// SEATS x (USERS_PER_SEAT - 1) x 409.
import http from 'k6/http';
import { Counter, Trend } from 'k6/metrics';

const SEATS = Number(__ENV.SEATS || 500);
const USERS_PER_SEAT = Number(__ENV.USERS_PER_SEAT || 2);
const STRATEGY = __ENV.STRATEGY || 'unlabelled';
const BASE_URL = __ENV.BASE_URL || 'http://host.docker.internal:8000';
const SHOW_NAME = 'ZZ Benchmark (k6)'; // app/repositories/bench.py
const USERS = SEATS * USERS_PER_SEAT;

if (!Number.isInteger(SEATS) || SEATS < 1 || SEATS > 500) {
  throw new Error('SEATS must be a whole number from 1 to 500');
}
if (!Number.isInteger(USERS_PER_SEAT) || USERS_PER_SEAT < 1) {
  throw new Error('USERS_PER_SEAT must be a whole number, at least 1');
}

const created = new Counter('bookings_created');
const conflicts = new Counter('booking_conflicts');
const errors = new Counter('booking_errors');
// A counter per status, so the summary can say what the errors were. "0" means
// no response at all (refused, reset or timed out).
const STATUSES = ['0', '422', '429', '500', '502', '503', '504', 'other'];
const errorsBy = {};
for (const status of STATUSES) {
  errorsBy[status] = new Counter(`booking_errors_${status}`);
}
const duration = new Trend('booking_duration', true);
// Milliseconds since setup, to time the burst from first send to last reply.
const sentAt = new Trend('booking_sent_at');
const doneAt = new Trend('booking_done_at');

export const options = {
  scenarios: {
    burst: {
      executor: 'per-vu-iterations',
      vus: USERS,
      iterations: 1,
      maxDuration: '5m',
    },
  },
  summaryTrendStats: ['min', 'avg', 'med', 'max', 'p(95)', 'p(99)'],
  thresholds: {
    booking_errors: ['count==0'],
    bookings_created: [`count<=${SEATS}`],
    booking_duration: ['p(95)<500'], // the target in docs/spec.md
  },
};

export function setup() {
  const shows = http.get(`${BASE_URL}/shows`);
  if (shows.status !== 200) {
    throw new Error(`GET ${BASE_URL}/shows gave ${shows.status}: is the API running?`);
  }
  const show = shows.json().find((s) => s.name === SHOW_NAME);
  if (!show) {
    throw new Error('No benchmark show: run `uv run python -m app.bench reset`');
  }
  const seats = http.get(`${BASE_URL}/shows/${show.id}/seats`).json().seats;
  const free = seats.filter((s) => s.status === 'available').map((s) => s.id);
  if (free.length !== 500) {
    throw new Error(
      `${free.length} free seats, not 500: run \`uv run python -m app.bench reset\``,
    );
  }
  const now = Date.now();
  return { showId: show.id, seatIds: free.slice(0, SEATS), runId: String(now), start: now };
}

export default function (data) {
  // Neighbouring VUs want the same seat, so rivals are in flight together.
  const index = __VU - 1;
  const seatId = data.seatIds[Math.floor(index / USERS_PER_SEAT)];
  const user = `k6-${data.runId}-${__VU}`;
  const body = JSON.stringify({ show_id: data.showId, seat_ids: [seatId], user_id: user });

  sentAt.add(Date.now() - data.start);
  const res = http.post(`${BASE_URL}/bookings`, body, {
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': user },
    // 409 is an expected answer, not a failed request.
    responseCallback: http.expectedStatuses(201, 409),
  });
  // Status 0 is no response: it has no latency, and counting its 0 ms would
  // make the percentiles look better than they are.
  if (res.status !== 0) {
    duration.add(res.timings.duration);
    doneAt.add(Date.now() - data.start);
  }

  if (res.status === 201) {
    created.add(1);
  } else if (res.status === 409) {
    conflicts.add(1);
  } else {
    errors.add(1);
    const status = String(res.status);
    errorsBy[STATUSES.includes(status) ? status : 'other'].add(1);
  }
}

export function handleSummary(data) {
  const value = (name, stat) => data.metrics[name]?.values[stat] ?? 0;
  const count = (name) => value(name, 'count');
  const windowMs = value('booking_done_at', 'max') - value('booking_sent_at', 'min');
  const answered =
    count('bookings_created') +
    count('booking_conflicts') +
    count('booking_errors') -
    count('booking_errors_0');

  const failed = [];
  for (const [name, metric] of Object.entries(data.metrics)) {
    for (const [rule, result] of Object.entries(metric.thresholds || {})) {
      if (!result.ok) failed.push(`${name}: ${rule}`);
    }
  }
  const byStatus = {};
  for (const status of STATUSES) {
    const n = count(`booking_errors_${status}`);
    if (n) byStatus[status] = n;
  }

  // The field names are read by app/bench.py.
  const summary = {
    run_id: data.setup_data?.runId ?? 'none',
    strategy: STRATEGY,
    seats: SEATS,
    users_per_seat: USERS_PER_SEAT,
    created: count('bookings_created'),
    conflicts: count('booking_conflicts'),
    errors: byStatus,
    p95_ms: value('booking_duration', 'p(95)'),
    p99_ms: value('booking_duration', 'p(99)'),
    rps: windowMs > 0 ? (answered * 1000) / windowMs : 0,
    thresholds_failed: failed,
    finished_at: new Date().toISOString(),
    metrics: data.metrics,
  };

  const json = JSON.stringify(summary, null, 2);
  const name = `${STRATEGY}-${SEATS}x${USERS_PER_SEAT}-${summary.run_id}`;
  const line =
    `\n201: ${summary.created}  409: ${summary.conflicts}  errors: ${count('booking_errors')}` +
    `  p95: ${summary.p95_ms.toFixed(0)} ms  p99: ${summary.p99_ms.toFixed(0)} ms` +
    `  req/s: ${summary.rps.toFixed(0)}\n` +
    `thresholds failed: ${failed.join(', ') || 'none'}\n` +
    `summary: k6/results/${name}.json\n\n`;
  return {
    stdout: line,
    [`/scripts/results/${name}.json`]: json,
    '/scripts/results/latest.json': json,
  };
}
