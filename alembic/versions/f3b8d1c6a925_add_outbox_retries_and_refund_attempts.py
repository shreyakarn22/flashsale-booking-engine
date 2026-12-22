"""add outbox retry columns and the needs_refund attempt state

Revision ID: f3b8d1c6a925
Revises: d7a1f3c9b240
Create Date: 2026-12-22 12:00:00.000000

Additive: existing rows stay valid. Downgrade maps needs_refund attempts to
failed (only one succeeded attempt per payment is allowed).

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3b8d1c6a925"
down_revision: str | Sequence[str] | None = "d7a1f3c9b240"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_CHECK = "ck_payment_attempts_status_allowed"
OLD_STATUSES = "status IN ('pending', 'succeeded', 'failed')"
NEW_STATUSES = "status IN ('pending', 'succeeded', 'failed', 'needs_refund')"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "outbox",
        sa.Column("attempts", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.add_column("outbox", sa.Column("next_attempt_at", sa.DateTime(timezone=True)))
    op.add_column("outbox", sa.Column("last_error", sa.Text()))
    op.add_column("outbox", sa.Column("dead_lettered_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_outbox_waiting",
        "outbox",
        ["id"],
        postgresql_where=sa.text("published_at IS NULL AND dead_lettered_at IS NULL"),
    )

    op.drop_constraint(op.f(STATUS_CHECK), "payment_attempts", type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), "payment_attempts", NEW_STATUSES)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "UPDATE payment_attempts SET status = 'failed' WHERE status = 'needs_refund'"
    )
    op.drop_constraint(op.f(STATUS_CHECK), "payment_attempts", type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), "payment_attempts", OLD_STATUSES)

    op.drop_index("ix_outbox_waiting", table_name="outbox")
    for column in ("dead_lettered_at", "last_error", "next_attempt_at", "attempts"):
        op.drop_column("outbox", column)
