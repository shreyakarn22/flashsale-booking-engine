from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import error_response
from app.repositories import seats as seats_repo
from app.repositories import shows as shows_repo
from app.schemas.errors import ErrorResponse
from app.schemas.shows import SeatOut, SeatStatus, ShowOut

router = APIRouter(tags=["shows"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/shows", summary="List shows", response_model=list[ShowOut])
async def list_shows(db: SessionDep) -> list[ShowOut]:
    return [ShowOut(**vars(s)) for s in await shows_repo.list_shows(db)]


@router.get(
    "/shows/{show_id}/seats",
    summary="Seat map of a show",
    response_model=list[SeatOut],
    responses={
        404: {"model": ErrorResponse, "description": "Unknown show"},
        422: {"model": ErrorResponse, "description": "show_id is not an integer"},
    },
)
async def seat_map(
    db: SessionDep, request: Request, show_id: Annotated[int, Path(ge=1, le=2**63 - 1)]
):
    if not await shows_repo.show_exists(db, show_id):
        return error_response(request, 404, "show_not_found", "Show not found")
    seats = await seats_repo.list_seat_availability(db, show_id)
    return [
        SeatOut(
            id=s.id,
            seat_no=s.seat_no,
            tier=s.tier,
            price_paise=s.price_paise,
            status=SeatStatus.BOOKED if s.booked else SeatStatus.AVAILABLE,
        )
        for s in seats
    ]
