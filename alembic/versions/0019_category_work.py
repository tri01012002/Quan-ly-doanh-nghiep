"""Work by category: category leads, staff notifications, and the assignment / accepted marks on bookings.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

CATEGORIES = ("spa", "massage", "therapy", "medical", "aesthetic", "dental", "other")
KINDS = ("new_booking", "changed", "taken_away", "cancelled", "to_assign", "assigned", "customer_change")


def upgrade() -> None:
    op.create_table(
        "category_leads",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "category", "user_id", name="uq_category_leads"),
        sa.CheckConstraint("category IN (" + ", ".join(f"'{c}'" for c in CATEGORIES) + ")",
                           name="ck_category_leads_category"),
    )
    op.create_index("ix_category_leads_user", "category_leads", ["user_id"])
    op.create_table(
        "staff_notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("booking_id", sa.String(36), sa.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in KINDS) + ")", name="ck_staff_notifications_kind"),
    )
    op.create_index("ix_staff_notifications_user", "staff_notifications", ["user_id", "created_at"])
    with op.batch_alter_table("bookings") as batch:
        batch.add_column(sa.Column("needs_assignment", sa.Boolean(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("bookings") as batch:
        batch.drop_column("accepted_at")
        batch.drop_column("needs_assignment")
    op.drop_index("ix_staff_notifications_user", table_name="staff_notifications")
    op.drop_table("staff_notifications")
    op.drop_index("ix_category_leads_user", table_name="category_leads")
    op.drop_table("category_leads")
