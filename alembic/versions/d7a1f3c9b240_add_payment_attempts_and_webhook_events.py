"""add payment attempts, webhook events and new payment states

Revision ID: d7a1f3c9b240
Revises: c5d2e8f1a370
Create Date: 2026-12-22 10:00:00.000000

Two new tables, a wider payments status CHECK and lookup indexes. Existing rows
stay valid. Downgrade maps the two new payment states back to old ones.

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7a1f3c9b240"
down_revision: str | Sequence[str] | None = "c5d2e8f1a370"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_CHECK = "ck_payments_status_allowed"
OLD_STATUSES = "status IN ('created', 'pending', 'succeeded', 'failed')"
NEW_STATUSES = (
    "status IN ('created', 'pending', 'awaiting_retry', "
    "'succeeded', 'failed', 'needs_refund')"
)


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(op.f(STATUS_CHECK), "payments", type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), "payments", NEW_STATUSES)

    op.create_table(
        "payment_attempts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name=op.f("ck_payment_attempts_status_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_payment_attempts_payment_id_payments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_attempts")),
    )
    op.create_index(
        op.f("ix_payment_attempts_payment_id"), "payment_attempts", ["payment_id"]
    )
    for state in ("pending", "succeeded"):
        op.create_index(
            f"uq_payment_attempts_one_{state}",
            "payment_attempts",
            ["payment_id"],
            unique=True,
            postgresql_where=sa.text(f"status = '{state}'"),
        )

    op.create_table(
        "processed_webhook_events",
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_processed_webhook_events")),
    )

    op.create_index(op.f("ix_payments_hold_id"), "payments", ["hold_id"])
    op.create_index(op.f("ix_bookings_payment_id"), "bookings", ["payment_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_bookings_payment_id"), table_name="bookings")
    op.drop_index(op.f("ix_payments_hold_id"), table_name="payments")
    op.drop_table("processed_webhook_events")
    # Dropping the table drops its indexes too.
    op.drop_table("payment_attempts")
    op.execute("UPDATE payments SET status = 'pending' WHERE status = 'awaiting_retry'")
    op.execute("UPDATE payments SET status = 'failed' WHERE status = 'needs_refund'")
    op.drop_constraint(op.f(STATUS_CHECK), "payments", type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), "payments", OLD_STATUSES)
