# 002: App factory with lifespan-owned resources (DRAFT, rewrite in your own words)

## Context
The API needs an async DB engine and a Redis client, and tests must run without Docker. Resources created at import time make that hard.

## Decision
- `create_app(settings)` builds the app. The lifespan creates the engine, session factory and Redis client at startup and closes them at shutdown.
- Routes get them through `Depends(get_session)` / `Depends(get_redis)`, which read from `app.state`. Tests replace them with `app.dependency_overrides`.
- Health checks are separate dependencies (`check_postgres`, `check_redis`), each with a 2 s timeout, so each can be overridden alone.
- Every error uses `{"error": {"code", "message", "request_id"}}`. `/health` 503 keeps its own body (`status` plus per-dependency `checks`) so the failing dependency is named.
- `X-Request-ID` is accepted only if it matches `[A-Za-z0-9-]{1,64}`; otherwise a uuid4 is generated. This stops log injection and oversized ids.
- `get_session` never commits; the service layer decides transaction boundaries (later slice).

## Alternatives
- Module-level global engine/client: rejected. Import side effects, no isolated test apps.
- A DI container library: rejected. Extra dependency; `Depends` is enough.

## Consequences
- The ASGI test transport does not run the lifespan, so tests must override the dependencies (they do).
- uvicorn's own startup lines are still plain text; only app logs are JSON. Run with `--no-access-log` to avoid duplicate request lines.
- The first `/health` call is slower because it opens the first connections.
