"""follow-up email proposals, one pending draft per enquiry, normalised phones

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = "kind IN ('send_reply', 'create_follow_up_task', 'update_lead_status')"
NEW_KINDS = (
    "kind IN ('send_reply', 'send_follow_up', 'create_follow_up_task', 'update_lead_status')"
)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_proposals_kind"), "proposals", type_="check")
    op.create_check_constraint(op.f("ck_proposals_kind"), "proposals", NEW_KINDS)
    op.create_index(
        "uq_proposals_pending_enquiry_kind",
        "proposals",
        ["enquiry_id", "kind"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    # Leads now store phones in one format, so duplicates can be matched exactly.
    op.execute(r"UPDATE leads SET phone = regexp_replace(phone, '[^0-9+]', '', 'g')")


def downgrade() -> None:
    op.drop_index("uq_proposals_pending_enquiry_kind", table_name="proposals")
    op.drop_constraint(op.f("ck_proposals_kind"), "proposals", type_="check")
    op.create_check_constraint(op.f("ck_proposals_kind"), "proposals", OLD_KINDS)
