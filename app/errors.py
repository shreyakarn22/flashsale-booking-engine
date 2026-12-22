import logging
import uuid
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class BookingError(Exception):
    """Base class for domain errors raised by the booking service."""


class SeatAlreadyBooked(BookingError):
    def __init__(self, seat_ids: list[int] | tuple[int, ...]):
        self.seat_ids = tuple(seat_ids)
        super().__init__(f"seats already booked: {list(self.seat_ids)}")


class SeatNotFound(BookingError):
    """A requested seat does not exist in this show."""

    def __init__(self, seat_ids: list[int] | tuple[int, ...]):
        self.seat_ids = tuple(seat_ids)
        super().__init__(f"seats not found in this show: {list(self.seat_ids)}")


class SeatHeld(BookingError):
    """A seat is held in Redis (by somebody else, or by anyone on the direct path)."""

    def __init__(self, seat_ids: list[int] | tuple[int, ...]):
        self.seat_ids = tuple(seat_ids)
        super().__init__(f"seats held: {list(self.seat_ids)}")


class HoldLimitExceeded(BookingError):
    """The user would hold more seats in this show than the limit allows."""


class HoldExpired(BookingError):
    """The hold token is unknown, expired, released or no longer owns its seats."""


class HoldMismatch(BookingError):
    """The token exists, but for another user, show or set of seats."""


class NotAdmitted(BookingError):
    """The waiting room is required and this user has not been admitted."""


class PaymentExists(BookingError):
    """This hold already has a payment under another Idempotency-Key."""

    def __init__(self, payment_id: uuid.UUID):
        self.payment_id = payment_id
        super().__init__(f"payment already exists: {payment_id}")


class UnknownAttempt(BookingError):
    """No payment attempt has this id."""


class AttemptNotPending(BookingError):
    """The attempt already succeeded or failed."""


class RateLimited(Exception):
    """Too many requests for this user and endpoint; retry after N seconds."""

    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = retry_after_seconds
        super().__init__(f"rate limited, retry after {retry_after_seconds} s")


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Every error leaves the API in this one shape."""
    request_id = getattr(request.state, "request_id", None)
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if details is not None:
        error["details"] = details
    # The 500 response is sent outside the request-id middleware, so set the
    # header here as well.
    out_headers = {**(headers or {})}
    if request_id:
        out_headers["X-Request-ID"] = request_id
    return JSONResponse({"error": error}, status_code=status_code, headers=out_headers)


def _code_for_status(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_")
    except ValueError:
        return f"http_{status_code}"


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return error_response(
        request,
        exc.status_code,
        _code_for_status(exc.status_code),
        message,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Only field location, message and type: never echo the submitted input.
    details = [
        {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return error_response(
        request, 422, "validation_error", "Request validation failed", details
    )


async def rate_limited_handler(request: Request, exc: RateLimited) -> JSONResponse:
    return error_response(
        request,
        429,
        "rate_limited",
        "Too many requests",
        headers={"Retry-After": str(exc.retry_after_seconds)},
    )


async def redis_error_handler(request: Request, exc: RedisError) -> JSONResponse:
    logger.error("redis unavailable", exc_info=exc)
    return error_response(
        request, 503, "redis_unavailable", "A required service is unavailable"
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full traceback goes to the logs only; the client gets a generic message.
    logger.error("unhandled exception", exc_info=exc)
    return error_response(request, 500, "internal_error", "Internal server error")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(RateLimited, rate_limited_handler)
    app.add_exception_handler(RedisError, redis_error_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
