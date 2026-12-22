from datetime import datetime

from sqlalchemy import Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProcessedWebhookEvent(Base):
    """Gateway event ids already handled. The primary key is the replay guard.

    The row is inserted in the same transaction as the event's effects, so an
    event that failed half way is not remembered and can be delivered again.
    """

    __tablename__ = "processed_webhook_events"

    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
