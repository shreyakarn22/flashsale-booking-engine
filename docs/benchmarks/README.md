# Load test: flash sale with 1,000 users

k6 sends 1,000 `POST /bookings` requests at once, then `app.bench verify` checks
the database. Results below are filled in only from real runs.

## Setup these numbers belong to

- One `uvicorn` process, started with `uv run`, on a Windows 11 laptop.
- Postgres 16 and Redis 7 in Docker Desktop (`docker compose`).
- k6 2.4.0 in Docker (`grafana/k6:2.4.0`), on the same laptop. It reaches the
  API at `http://host.docker.internal:8000`.
- Celery worker and Beat **stopped**.
- Default pool sizes: database 5 + 10 overflow, Redis 100. Rate limiter on.

## Before you start

1. Plug the laptop in and stop it sleeping (Windows Settings, System, Power,
   "Screen, sleep and hibernate timeouts": sleep **Never**). A run that the
   laptop sleeps through has meaningless timings.
2. Stop the Celery worker and Beat, and any API already on port 8000 (Ctrl+C).
3. Close heavy programs. They share the CPU with the test.

All commands are PowerShell, run from the project folder.

## Run it

**Terminal 1**, the API. Pick the strategy first, because the server reads it at
startup:

```powershell
docker compose up -d
uv run alembic upgrade head
$env:BOOKING_LOCK_STRATEGY = "pessimistic"
uv run uvicorn app.main:create_app --factory --port 8000
```

Expect `Uvicorn running on http://127.0.0.1:8000`. If it says the address is in
use, another API is still running: stop it.

**Terminal 2**, one run is three commands:

```powershell
uv run python -m app.bench reset
docker run --rm -v "${PWD}/k6:/scripts" -e STRATEGY=pessimistic grafana/k6:2.4.0 run --quiet /scripts/flash_sale_1k.js
uv run python -m app.bench verify
```

| Command | Expect | If it fails |
|---|---|---|
| `reset` | `Benchmark show N is reset: 500 free seats` | Check `docker compose ps` shows both healthy |
| `docker run` | One `201: ... 409: ...` line and a summary file name. The first time, Docker downloads the image | `is the API running?`: start terminal 1. `free seats, not 500`: run `reset` |
| `verify` | A report ending `RESULT: PASS` or `RESULT: FAIL` | `latest.json does not exist`: k6 did not finish |

A long list of `Request Failed` warnings from k6 means requests got no answer.
That is a result, not a broken script: run `verify` anyway.

`STRATEGY` in the k6 command is only a **label** for the report. k6 cannot ask
the server which strategy it uses, so make it match terminal 1.

### Hot seats: 50 seats, 20 users each

Still 1,000 users, but crowded on a few seats. This is where the two strategies
differ.

```powershell
uv run python -m app.bench reset
docker run --rm -v "${PWD}/k6:/scripts" -e STRATEGY=pessimistic -e SEATS=50 -e USERS_PER_SEAT=20 grafana/k6:2.4.0 run --quiet /scripts/flash_sale_1k.js
uv run python -m app.bench verify
```

The other 450 seats stay free, so booked + available is still 500.

### The other strategy

In terminal 1 press Ctrl+C, then:

```powershell
$env:BOOKING_LOCK_STRATEGY = "optimistic"
uv run uvicorn app.main:create_app --factory --port 8000
```

Repeat both shapes with `-e STRATEGY=optimistic`. When you are done, put the
terminal back with `Remove-Item Env:BOOKING_LOCK_STRATEGY`.

## Reading the report

A correct run has exactly `SEATS` bookings (201) and
`SEATS x (USERS_PER_SEAT - 1)` conflicts (409).

| Line | Meaning |
|---|---|
| successful bookings (201) | Users told "yes" |
| conflicts (409) | Users told "that seat is taken". Expected, not an error |
| other errors | Anything else, by status. `0` is no response at all |
| latency p95 / p99 | 95% / 99% of **answered** requests were faster than this |
| requests per second | Answered requests divided by first send to last reply |
| k6 thresholds failed | p95 < 500 ms, no errors, at most `SEATS` bookings |

`verify` decides PASS or FAIL from correctness only; a slow run can pass. It
checks that no seat is booked twice, that booked + available = 500, and that the
database agrees with what k6 was told: every 201 has a booking row, and exactly
`SEATS` seats are booked. It exits with code 1 on FAIL. k6 itself exits with 99
when a threshold fails.

Raw results are in `k6/results/` (not committed). `latest.json` is the last run.
To look at the database without k6: `uv run python -m app.bench verify --db-only`.

## Results

Not run yet.

| Date | Strategy | Seats x users | 201 | 409 | Other errors | verify | p95 ms | p99 ms | req/s |
|---|---|---|---|---|---|---|---|---|---|
| | pessimistic | 500 x 2 | | | | | | | |
| | pessimistic | 50 x 20 | | | | | | | |
| | optimistic | 500 x 2 | | | | | | | |
| | optimistic | 50 x 20 | | | | | | | |

One run is noisy. Run each row three times before comparing strategies.

## First finding: the burst produces errors

Seen in trial runs while the test was being built. No numbers are recorded here;
use your own runs. Nothing has been tuned.

1. **Connections refused** (status `0`). Many requests never reach the API.
   Cause not proven. A bare `uvicorn` server with no Docker in the path
   answered all of a 1,000 connection burst, so it looks like either Docker's
   route to the host or the app being too busy to accept new connections.
2. **Redis `MaxConnectionsError: Too many connections`** in the API log. The
   pool stops at 100 and raises instead of waiting. In the rate limiter this is
   swallowed (it fails open, so those requests are not limited); in the held
   seat check it becomes a `503`.

In those trials no seat was booked twice, and every 201 had a booking row.

## Limits of this test

- At most 15 requests hold a database connection at once, so that is the most
  that can compete for a lock. The two strategies may look closer than they
  would with a bigger pool.
- k6 and the API share one laptop, so they compete for CPU.
- It covers the direct `POST /bookings` path only: no holds, payment or waiting
  room. The Redis lock in `docs/spec.md` is not built.
