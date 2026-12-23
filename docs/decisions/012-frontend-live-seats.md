# 012 - Frontend live seat map over SSE (draft)

Status: draft. Rewrite in your own words.

## Context
The booking page polled the seat map every 3 s. Backend C2 added `GET /shows/{id}/seats/stream` (a snapshot, then `seats` changes). The browser reaches the backend through Next's `/api` rewrite, which buffered the stream (nothing arrived in 20 s when the browser offers gzip).

## Decision
- `EventSource` per booking page. A small controller (`seatStream.ts`) owns reconnecting: backoff 1, 2, 4, 8 s; after 3 failed connects in a row, poll every 3 s and keep retrying SSE. Polling stops while the stream is open.
- The status text says "Live" only while the connection is open.
- A change is applied to the cached map (`booked` is final). A change does not move the map's `dataUpdatedAt`, except one that takes a held seat away, so the lost-hold check never trusts a map that may not show my newest hold yet.
- A route handler streams the response for that one path, and the generic rewrite moved to Next's `fallback` phase so the handler wins.

## Alternatives not taken
- Letting `EventSource` reconnect by itself: no backoff control, no honest "polling" state.
- Only `compress: false` in `next.config.ts`: switches compression off for every response; the handler touches one path.
- `fetch` with a stream reader: more code for the same result.
- Keeping SSE events as "fresh" for every seat: a stray event could cause a false "hold lost".

## Consequences
- One open connection per booking page; the pay page still polls.
- A connection that dies silently is noticed only when the browser reports an error (no heartbeat watchdog).
- Production (`next start`) was not measured.
