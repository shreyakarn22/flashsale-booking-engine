# Architecture

Companion to [spec.md](spec.md). Diagrams are Mermaid text, so GitHub renders them and git can diff them.
The flow shown is the target flow from Wednesday onward, where the payment webhook creates the bookings. See the open questions in spec.md.

## Components

```mermaid
flowchart LR
    Client[Client]
    API[API instances<br/>FastAPI]
    Redis[(Redis)]
    PG[(Postgres)]
    Worker[Celery worker]
    Beat[Celery Beat]
    GW[Mock payment gateway]

    Client -->|1 hold seats| API
    API -->|2 Lua hold with TTL| Redis
    Client -->|3 start payment| API
    API -->|4 create payment| GW
    GW -->|5 signed webhook| API
    API -->|6 one transaction: bookings, hold consumed, outbox| PG
    Beat -->|7 schedule outbox poll and hold sweep| Worker
    Worker -->|8 read unpublished outbox rows| PG
    Worker -->|9 publish event| Redis
    Redis -->|10 pub/sub seat update| API
    API -->|11 live seat map| Client
```

## Happy path

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant R as Redis
    participant G as Mock gateway
    participant P as Postgres
    participant W as Celery worker

    C->>A: POST /holds (Idempotency-Key)
    A->>R: Lua script, SET NX with 5 min TTL
    R-->>A: all seats held
    A-->>C: 201 hold token
    C->>A: POST /payments (Idempotency-Key, hold token)
    A->>G: create payment
    G-->>A: payment pending
    A-->>C: 201 payment id
    G->>A: POST /payments/webhook (HMAC signed)
    A->>P: BEGIN
    A->>P: insert bookings, mark hold consumed
    A->>P: insert outbox event
    A->>P: COMMIT
    A-->>G: 200
    W->>P: read unpublished outbox rows
    W->>R: publish seat booked event
    W->>P: set published_at
    R-->>A: pub/sub event to every API instance
    A-->>C: live seat map update
```

## Guarantees

| Guarantee | Enforced by | Last guard if that fails |
|---|---|---|
| No double booking | Postgres `UNIQUE (show_id, seat_id)` on bookings | Same constraint, since the DB is the final authority |
| No seat held twice | Redis Lua script, all-or-none `SET NX` | Postgres unique constraint at booking time (survives a Redis restart) |
| No duplicate payment | `payments.idempotency_key` UNIQUE in Postgres, plus webhook dedupe by event id | Webhook handler ignores an already-processed event |
| No lost event | Outbox row written in the same transaction as the booking, then republished by the Celery worker until `published_at` is set | Beat reruns the poll, so a worker crash only delays the event |
| Hold auto-release | Redis TTL of 5 minutes on every held seat | Beat sweep marks expired holds in Postgres (assumed, see spec.md) |
