from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field


class QueueState(StrEnum):
    WAITING = "waiting"
    ADMITTED = "admitted"


class QueueJoin(BaseModel):
    user_id: Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]


class QueueOut(BaseModel):
    status: QueueState
    position: int | None  # 1 = next to be admitted; null once admitted
