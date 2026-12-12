from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

UuidPk = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
CreatedAt = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
]
UpdatedAt = Annotated[
    datetime,
    mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    ),
]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]


def enum_type(enum: type[StrEnum], name: str) -> Enum:
    """Text plus a CHECK constraint: as strict as a PostgreSQL enum, easier to migrate."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=lambda members: [member.value for member in members],
    )


class WorkspaceOwned:
    """Mixin for tenant data. Pair it with `same_workspace_fk` for every reference."""

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))


def workspace_key() -> UniqueConstraint:
    """Lets other tables reference (workspace_id, id) together."""
    return UniqueConstraint("workspace_id", "id")


def same_workspace_fk(column: str, table: str) -> ForeignKeyConstraint:
    """A foreign key the database rejects if the target is in another workspace."""
    return ForeignKeyConstraint(["workspace_id", column], [f"{table}.workspace_id", f"{table}.id"])
