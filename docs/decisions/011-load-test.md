# 011: The first load test (DRAFT)

> DRAFT written by Claude. Rewrite it in your own words.

## Context

The spec asks for proof: 1,000 users against 500 seats with no double booking
and no lost seat, and a comparison of the two locking strategies (004).

## Decisions

1. **A separate benchmark show.** `python -m app.bench reset` empties that show
   only, so each run starts at 500 free seats and the demo matches are untouched.
2. **A known number of rivals per seat** (`SEATS` x `USERS_PER_SEAT`, default
   500 x 2; "hot seats" 50 x 20). The right answer is then exact: `SEATS` 201s
   and the rest 409s.
3. **Check the database against what clients were told.** "booked + available =
   500" is almost always true by itself, so `verify` also requires a booking row
   for every 201 and exactly `SEATS` booked seats.
4. **k6 runs in Docker with a pinned version** (`grafana/k6:2.4.0`).
5. **Baseline first, tune later.** Pool sizes stay at their defaults.

## Alternatives not chosen

- Random seats per user: more lifelike, but every run has a different right
  answer.
- Retry until sold out: measures the retry loop as much as the booking.
- Reusing the hot match: a reset would delete bookings you made by hand.
- Hiding the benchmark show from `GET /shows`: changes the API for a test.

## Known gaps

- The benchmark show appears last in `GET /shows` and in the frontend.
- The strategy in a result is a label typed by hand.
- The first trials showed errors under the burst (refused connections, Redis
  pool exhausted). See `docs/benchmarks/README.md`.

## Break-it drills

Run against throwaway containers; drills 1 and 2 with real k6.

| Drill | What happened | As predicted |
|---|---|---|
| Drop the unique constraint and the "already booked" check | `verify` reported double-booked seats. The k6 500 limit did not fail: refused connections kept the 201s below 500 | partly |
| `POST /bookings` rolls back but still answers 201 | `verify` reported 201s with no booking row | yes |
| Remove the show filter from `reset`'s booking delete | "leaves other shows alone" failed | yes |
