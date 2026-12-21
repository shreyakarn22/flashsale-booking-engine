"""add matches and stadium seating columns

Revision ID: c5d2e8f1a370
Revises: b3f8a2c6d914
Create Date: 2026-12-21 10:00:00.000000

Additive only. Every new column is nullable or has a server default, so old
inserts (and old rows) keep working. Existing rows are not touched.

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5d2e8f1a370"
down_revision: str | Sequence[str] | None = "b3f8a2c6d914"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("venues", sa.Column("city", sa.Text(), nullable=True))
    op.add_column("venues", sa.Column("layout_key", sa.Text(), nullable=True))

    op.add_column("shows", sa.Column("home_team", sa.Text(), nullable=True))
    op.add_column("shows", sa.Column("away_team", sa.Text(), nullable=True))
    op.add_column(
        "shows", sa.Column("sale_opens_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "shows",
        sa.Column(
            "waiting_room_enabled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.add_column("seats", sa.Column("block_code", sa.Text(), nullable=True))
    op.add_column("seats", sa.Column("stand_name", sa.Text(), nullable=True))
    op.add_column("seats", sa.Column("level", sa.Text(), nullable=True))
    op.add_column("seats", sa.Column("row_label", sa.Text(), nullable=True))
    op.add_column("seats", sa.Column("seat_number", sa.Integer(), nullable=True))
    op.add_column("seats", sa.Column("view_score", sa.SmallInteger(), nullable=True))
    op.add_column(
        "seats",
        sa.Column(
            "restricted_view",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_seats_level_allowed", "seats", "level IN ('lower', 'upper')"
    )
    op.create_check_constraint(
        "ck_seats_view_score_range", "seats", "view_score BETWEEN 0 AND 100"
    )
    # Rows with a NULL block_code (old flat seats) never collide: in Postgres a
    # UNIQUE treats NULLs as different from each other.
    op.create_unique_constraint(
        "uq_seats_show_id_block_code_row_label_seat_number",
        "seats",
        ["show_id", "block_code", "row_label", "seat_number"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "uq_seats_show_id_block_code_row_label_seat_number", "seats", type_="unique"
    )
    op.drop_constraint("ck_seats_view_score_range", "seats", type_="check")
    op.drop_constraint("ck_seats_level_allowed", "seats", type_="check")
    for column in (
        "restricted_view",
        "view_score",
        "seat_number",
        "row_label",
        "level",
        "stand_name",
        "block_code",
    ):
        op.drop_column("seats", column)
    for column in ("waiting_room_enabled", "sale_opens_at", "away_team", "home_team"):
        op.drop_column("shows", column)
    op.drop_column("venues", "layout_key")
    op.drop_column("venues", "city")
