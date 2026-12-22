import logging
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_redis, get_session
from app.errors import error_response
from app.repositories import holds as holds_repo
from app.repositories import seats as seats_repo
from app.repositories import shows as shows_repo
from app.schemas.errors import ErrorResponse
from app.schemas.shows import (
    BlockOut,
    SeatMapOut,
    SeatOut,
    SeatStatus,
    ShowDetailOut,
    ShowOut,
)
from app.services import waiting_room
from app.services.catalog import booking_fee, show_status

logger = logging.getLogger("app.shows")
router = APIRouter(tags=["shows"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
ShowId = Annotated[int, Path(ge=1, le=2**63 - 1)]


def _waiting_room_on(show: shows_repo.ShowSummary, settings: Settings) -> bool:
    return settings.waiting_room_required or show.waiting_room_enabled


def _show_out(
    show: shows_repo.ShowSummary,
    settings: Settings,
    now: datetime,
    waiting_counts: dict[int, int],
) -> dict:
    """The fields of ShowOut, as a dict so ShowDetailOut can add to them."""
    fee_bps = settings.booking_fee_bps

    def all_in(price: int | None) -> int | None:
        return None if price is None else price + booking_fee(price, fee_bps)

    on = _waiting_room_on(show, settings)
    return {
        "id": show.id,
        "name": show.name,
        "venue_name": show.venue_name,
        "starts_at": show.starts_at,
        "seats_total": show.seats_total,
        "seats_available": show.seats_available,
        "city": show.city,
        "home_team": show.home_team,
        "away_team": show.away_team,
        "sale_opens_at": show.sale_opens_at,
        "status": show_status(
            now=now,
            sale_opens_at=show.sale_opens_at,
            seats_left=show.seats_available,
            seats_total=show.seats_total,
            waiting_room_on=on,
        ),
        "min_all_in_paise": all_in(show.min_price_paise),
        "max_all_in_paise": all_in(show.max_price_paise),
        "seats_left": show.seats_available,
        "waiting_count": waiting_counts.get(show.id) if on else None,
        "layout_key": show.layout_key,
    }


async def _waiting_counts(
    redis: Redis, shows: list[shows_repo.ShowSummary], settings: Settings
) -> dict[int, int]:
    """Queue sizes for the shows with a waiting room. {} if Redis is down."""
    ids = [s.id for s in shows if _waiting_room_on(s, settings)]
    try:
        return await waiting_room.queue_sizes(redis, ids)
    except (RedisError, OSError):
        logger.warning("could not read queue sizes from redis", exc_info=True)
        return {}


@router.get("/shows", summary="List shows", response_model=list[ShowOut])
async def list_shows(
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    city: Annotated[str | None, Query(max_length=100, description="Venue city")] = None,
    date_: Annotated[
        date | None,
        Query(alias="date", description="Match day in India, YYYY-MM-DD"),
    ] = None,
) -> list[ShowOut]:
    settings: Settings = request.app.state.settings
    shows = await shows_repo.list_shows(db, city=city, on_date=date_)
    counts = await _waiting_counts(redis, shows, settings)
    now = datetime.now(UTC)
    return [ShowOut(**_show_out(s, settings, now, counts)) for s in shows]


@router.get(
    "/shows/{show_id}",
    summary="One show with its blocks",
    response_model=ShowDetailOut,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown show"},
        422: {"model": ErrorResponse, "description": "show_id is not an integer"},
    },
)
async def show_detail(
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    show_id: ShowId,
):
    settings: Settings = request.app.state.settings
    found = await shows_repo.list_shows(db, show_id=show_id)
    if not found:
        return error_response(request, 404, "show_not_found", "Show not found")
    show = found[0]
    fee_bps = settings.booking_fee_bps
    blocks = [
        BlockOut(
            block_code=b.block_code,
            stand_name=b.stand_name,
            level=b.level,
            price_paise=b.price_paise,
            fee_paise=booking_fee(b.price_paise, fee_bps),
            seats_left=b.seats_left,
            best_view_score=b.best_view_score,
            avg_view_score=b.avg_view_score,
        )
        for b in await shows_repo.list_blocks(db, show_id)
    ]
    counts = await _waiting_counts(redis, found, settings)
    return ShowDetailOut(
        **_show_out(show, settings, datetime.now(UTC), counts),
        booking_fee_bps=fee_bps,
        blocks=blocks,
    )


async def build_seat_map(
    db: AsyncSession, redis: Redis, show_id: int, fee_bps: int
) -> SeatMapOut:
    """The seat map of a show that exists. Also the live stream's snapshot."""
    seats = await seats_repo.list_seat_availability(db, show_id)
    # One MGET for the whole show. If Redis is down the map still loads, but it
    # says so, because held seats would wrongly look available.
    held: set[int] = set()
    holds_known = True
    try:
        held = set(
            await holds_repo.held_seat_ids(redis, show_id, [s.id for s in seats])
        )
    except (RedisError, OSError):
        logger.warning("could not read holds from redis", exc_info=True)
        holds_known = False

    def status(s: seats_repo.SeatAvailability) -> SeatStatus:
        if s.booked:
            return SeatStatus.BOOKED
        return SeatStatus.HELD if s.id in held else SeatStatus.AVAILABLE

    return SeatMapOut(
        holds_known=holds_known,
        seats=[
            SeatOut(
                id=s.id,
                seat_no=s.seat_no,
                tier=s.tier,
                price_paise=s.price_paise,
                status=status(s),
                block_code=s.block_code,
                level=s.level,
                row_label=s.row_label,
                seat_number=s.seat_number,
                view_score=s.view_score,
                restricted_view=s.restricted_view,
                fee_paise=booking_fee(s.price_paise, fee_bps),
            )
            for s in seats
        ],
    )


@router.get(
    "/shows/{show_id}/seats",
    summary="Seat map of a show",
    response_model=SeatMapOut,
    responses={
        404: {"model": ErrorResponse, "description": "Unknown show"},
        422: {"model": ErrorResponse, "description": "show_id is not an integer"},
    },
)
async def seat_map(
    db: SessionDep,
    redis: RedisDep,
    request: Request,
    show_id: ShowId,
):
    if not await shows_repo.show_exists(db, show_id):
        return error_response(request, 404, "show_not_found", "Show not found")
    fee_bps = request.app.state.settings.booking_fee_bps
    return await build_seat_map(db, redis, show_id, fee_bps)
