# Flash-sale booking engine

Portfolio project 1 of 5. Spec: docs/spec.md. Current state: docs/progress.md. Decisions: docs/decisions/.
At the start of every session, read docs/progress.md. Read docs/spec.md only for the section the current slice needs.

## About me
- I'm new to Claude Code and rusty with Git. Whenever I must do something myself (run a command, install something, use GitHub), give exact step-by-step instructions: the exact command, where to run it, what output to expect, and what to do if it fails.
- I'm on Windows (PowerShell in the VS Code terminal). Prefer commands that work there.
- I am learning. I must understand every line, so work in small slices: one module, endpoint or migration at a time.

## How to work with me
- Tests first for each slice.
- Before writing code, give a plan in at most 10 bullets: files to touch, the key design choice, 1–2 alternatives and why not. Wait for my OK.
- After coding, run the tests and summarise: files changed, one line on what each does, test result. Don't explain line by line unless I ask.
- Don't add dependencies, refactor unrelated code or create files outside the slice without asking.
- Never invent benchmark or load-test numbers; only report what was actually run.
- Don't run git commit or git push; tell me the commands and I'll run them myself.

## Block workflow
For a block of several sub-slices:
- **Plan.** Reply with a plan of at most 10 bullets: files, the decisions with 1-2 alternatives each, the test list, and 3 break-it drills (the edit, what I predict fails, why). Then stop for my OK.
- **Build.** After my OK, build all sub-slices in order, tests first, running pytest and ruff after each. Commit nothing. Keep going unless a test fails twice for the same reason, a decision differs from the plan, or a file outside the constraints needs touching.
- **Drills.** When tests are green, run each drill yourself, one at a time: copy the file to a backup, make the edit, run the tests, record which failed, restore the file from the backup and confirm it is byte-identical, then delete the backup. Never use git restore for this. Report a table: drill | predicted | actual | match.
- **Finish.** Run `uv run pre-commit run --all-files` before reporting. Then report: a summary of at most 10 lines, `git diff --stat`, the final pytest line, the drill table, and ONE PowerShell block with explicit `git add` and `git commit` lines per sub-slice (do not run them).

## Stack and conventions
- Python 3.12 via uv, FastAPI, async SQLAlchemy 2.x, Alembic, Postgres 16, Redis 7 (both in Docker Compose), Celery from week 2, Next.js + TypeScript in week 2.
- Tests: pytest, pytest-asyncio, Hypothesis, testcontainers. Lint/format: ruff.
- Layout: app/api (routers), app/services (business logic), app/repositories (DB access), app/models, app/schemas, app/workers, tests/.
- Money as integers (paise). All timestamps UTC. Every write endpoint takes an Idempotency-Key header.

## Commands
- Start services: docker compose up -d
- Tests: uv run pytest -q   (show only failures and the summary line)
- Lint: uv run ruff check --fix ; uv run ruff format
- Migrations: uv run alembic upgrade head

## End of session
Update docs/progress.md (done, current slice, next, open questions) and draft docs/decisions/NNN-title.md for any real design choice. I rewrite decision records in my own words.

## Compact instructions
When compacting, keep: current slice goal, files changed, failing tests, open decisions. Drop exploration output.
