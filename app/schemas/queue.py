from datetime import datetime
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
    admitted_until: datetime | None  # UTC; null while waiting


class QueueStatsOut(BaseModel):
    waiting_count: int  # people in the waiting room right now
    admit_per_second: int  # how many are let in every second
