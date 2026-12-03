# 001: Local services with Docker Compose

## Context
The booking engine needs Postgres and Redis for local development from day one. Everything else (app, tests, later Celery) depends on them being reproducible on a Windows machine, and the dev database must not be exposed to other devices on the network.

## Decision
- Run Postgres 16 and Redis 7 in Docker Compose, pinned to major-version images, each with a healthcheck.
- Publish ports on `127.0.0.1` only (`127.0.0.1:5432:5432`, `127.0.0.1:6379:6379`), so other devices on the same Wi-Fi cannot reach them.
- Postgres uses a named volume (`pgdata`) so data survives `docker compose down`.
- Redis has no volume for now. Its data (holds, rate limits) is short-lived and rebuildable, so losing it on restart is acceptable. Revisit if Redis ever holds data that must survive.
- The uv project has no `[build-system]`. There is no installable package yet, so uv only manages the Python version, environment and lockfile. Add a build-system if the app is ever packaged.

## Alternatives
- Native Postgres/Redis install on Windows: rejected. Version drift, harder to reset, and Redis has no official Windows build.
- testcontainers only: rejected as the sole option. It suits tests, but there would be no long-running dev database to use with Alembic or by hand. testcontainers is still used for tests later.
- Ports as `5432:5432`: rejected, it binds to all interfaces.
- `uv init --package` (src layout): rejected, it creates application structure before it is needed.

## Consequences
- Docker Desktop must be running to develop.
- Credentials come from `.env` (git-ignored); `.env.example` is committed.
- Major-only pins mean minor updates arrive on image pull, with a small risk of surprise changes.
- Redis data is lost on container removal.
