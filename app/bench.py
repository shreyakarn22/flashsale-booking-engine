"""The load-test commands. See docs/benchmarks/README.md.

    uv run python -m app.bench reset    # 500 free seats on the benchmark show
    uv run python -m app.bench verify   # judge the last k6 run

`verify` exits 1 when a correctness check fails. Latency and k6's thresholds
are printed but do not change the exit code.
"""

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, fields
from pathlib import Path

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings, get_settings
from app.db import create_engine, create_redis
from app.repositories import bench as repo
from app.repositories.seats import list_seat_availability

SHOW_SEATS = 500
DEFAULT_SUMMARY = Path(__file__).resolve().parent.parent / "k6/results/latest.json"


class BenchError(Exception):
    """Something the person running the command has to fix first."""


@dataclass(frozen=True)
class Summary:
    """What k6 wrote about one run (the fields `handleSummary` sets)."""

    run_id: str
    strategy: str  # a label given to k6; it cannot ask the server
    seats: int
    users_per_seat: int
    created: int  # 201
    conflicts: int  # 409
    errors: dict[str, int]  # anything else, by status ("0" = no response)
    p95_ms: float
    p99_ms: float
    rps: float
    thresholds_failed: list[str]


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class Report:
    show_id: int
    booked: int
    available: int
    double_booked: list[int]
    checks: list[Check]

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)


async def reset(engine: AsyncEngine, redis: Redis) -> int:
    """Put the benchmark show back to 500 free seats; return its id."""
    async with engine.begin() as conn:
        show_id = await repo.ensure_show(conn)
        await repo.clear_show(conn, show_id)
    for pattern in (f"hold:{show_id}:seat:*", f"hold:user:{show_id}:*"):
        async for key in redis.scan_iter(match=pattern, count=500):
            await redis.delete(key)
    return show_id


def load_summary(path: Path) -> Summary:
    if not path.exists():
        raise BenchError(f"{path} does not exist: run k6 first, or use --db-only")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Summary(**{f.name: data[f.name] for f in fields(Summary)})


async def verify(engine: AsyncEngine, summary: Summary | None) -> Report:
    """Compare the database with the rules, and with what k6 was told."""
    async with engine.connect() as conn:
        show_id = await repo.find_show(conn)
        if show_id is None:
            raise BenchError(
                "no benchmark show: run `uv run python -m app.bench reset`"
            )
        seats = await list_seat_availability(conn, show_id)
        doubles = await repo.double_booked_seats(conn, show_id)
        run_rows = None
        if summary is not None:
            prefix = f"{repo.USER_PREFIX}{summary.run_id}-"
            run_rows = await repo.count_bookings_by(conn, show_id, prefix)

    # Sets, because a double-booked seat comes back once per booking.
    booked = {s.id for s in seats if s.booked}
    total = {s.id for s in seats}
    available = total - booked

    checks = [
        _equals("the show has 500 seats", len(total), SHOW_SEATS),
        Check("no seat is booked twice", not doubles, f"{len(doubles)} double booked"),
        _equals("booked + available = 500", len(booked) + len(available), SHOW_SEATS),
    ]
    if summary is not None:
        users = summary.seats * summary.users_per_seat
        errors = sum(summary.errors.values())
        answered = summary.created + summary.conflicts + errors
        checks += [
            _equals("every user is accounted for", answered, users),
            _equals("201s = SEATS", summary.created, summary.seats),
            _equals(
                "409s = SEATS x (USERS_PER_SEAT - 1)",
                summary.conflicts,
                users - summary.seats,
            ),
            _equals("no other errors", errors, 0),
            _equals("every 201 has a booking row", run_rows, summary.created),
            _equals("exactly SEATS seats are booked", len(booked), summary.seats),
        ]
    return Report(show_id, len(booked), len(available), doubles, checks)


def _equals(name: str, actual: int, expected: int) -> Check:
    return Check(name, actual == expected, f"{actual} (expected {expected})")


def format_report(report: Report, summary: Summary | None) -> str:
    lines = [f"Benchmark show {report.show_id}"]
    if summary is not None:
        errors = ", ".join(f"{k}: {v}" for k, v in sorted(summary.errors.items()) if v)
        lines += [
            f"Run {summary.run_id}: strategy {summary.strategy} (as labelled), "
            f"{summary.seats} seats x {summary.users_per_seat} users",
            f"  successful bookings (201)  {summary.created}",
            f"  conflicts (409)            {summary.conflicts}",
            f"  other errors               {sum(summary.errors.values())}"
            + (f"  ({errors})" if errors else ""),
            f"  latency p95 / p99          {summary.p95_ms:.0f} / "
            f"{summary.p99_ms:.0f} ms",
            f"  requests per second        {summary.rps:.0f}",
            "  k6 thresholds failed       "
            + (", ".join(summary.thresholds_failed) or "none"),
        ]
    lines += [
        f"Database: {report.booked} booked, {report.available} available, "
        f"{len(report.double_booked)} double booked",
        *(
            f"  {'PASS' if c.ok else 'FAIL'}  {c.name}: {c.detail}"
            for c in report.checks
        ),
        "RESULT: " + ("PASS" if report.ok else "FAIL"),
    ]
    return "\n".join(lines)


async def run(argv: list[str], settings: Settings) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.bench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("reset", help="500 free seats on the benchmark show")
    check = commands.add_parser("verify", help="judge the last k6 run")
    check.add_argument("summary", nargs="?", type=Path, default=DEFAULT_SUMMARY)
    check.add_argument("--db-only", action="store_true", help="ignore k6's results")
    args = parser.parse_args(argv)

    engine = create_engine(settings)
    redis = create_redis(settings)
    try:
        if args.command == "reset":
            show_id = await reset(engine, redis)
            print(f"Benchmark show {show_id} is reset: {SHOW_SEATS} free seats")
            return 0
        summary = None if args.db_only else load_summary(args.summary)
        report = await verify(engine, summary)
        print(format_report(report, summary))
        return 0 if report.ok else 1
    except BenchError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(run(sys.argv[1:], get_settings())))
