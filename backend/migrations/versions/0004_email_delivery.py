"""email delivery: retry time, claim and route

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outbox_messages",
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
    )
    op.add_column("outbox_messages", sa.Column("locked_until", sa.DateTime(timezone=True)))
    op.add_column("outbox_messages", sa.Column("delivered_via", sa.String(length=40)))
    op.drop_index("ix_outbox_messages_status", table_name="outbox_messages")
    op.create_index(
        "ix_outbox_messages_status_available_at", "outbox_messages", ["status", "available_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_messages_status_available_at", table_name="outbox_messages")
    op.create_index("ix_outbox_messages_status", "outbox_messages", ["status"])
    op.drop_column("outbox_messages", "delivered_via")
    op.drop_column("outbox_messages", "locked_until")
    op.drop_column("outbox_messages", "available_at")
