from datetime import datetime

from sqlalchemy import BigInteger, DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase

# Every constraint and index gets a predictable name built from this recipe.
# Without it Postgres invents names (bookings_show_id_seat_id_key) and
# migrations cannot drop or alter a constraint by name.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    # %(constraint_name)s is the short name we give each CheckConstraint.
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    # Defaults for every `Mapped[...]` annotation. Without this, Mapped[int]
    # is a 32-bit INTEGER and Mapped[datetime] is a timestamp WITHOUT time zone.
    # With it: every int is BIGINT (ids and paise) and every datetime is
    # timestamptz (Postgres stores UTC; we always pass timezone-aware values).
    type_annotation_map = {
        int: BigInteger,
        datetime: DateTime(timezone=True),
    }
