import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_redis, get_session
from app.errors import error_response
from app.repositories import holds as holds_repo
from app.repositories import seats as seats_repo
from app.repositories import shows as shows_repo
from app.schemas.errors import ErrorResponse
from app.schemas.shows import SeatMapOut, SeatOut, SeatStatus, ShowOut

logger = logging.getLogger("app.shows")
router = APIRouter(tags=["shows"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/shows", summary="List shows", response_model=list[ShowOut])
async def list_shows(db: SessionDep) -> list[ShowOut]:
    return [ShowOut(**vars(s)) for s in await shows_repo.list_shows(db)]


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
    redis: Annotated[Redis, Depends(get_redis)],
    request: Request,
    show_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
):
    if not await shows_repo.show_exists(db, show_id):
        return error_response(request, 404, "show_not_found", "Show not found")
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
            )
            for s in seats
        ],
    )
