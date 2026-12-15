"""Customer 360: lead pipeline on customers, contact notes, service records (encrypted) and their files.

Existing customers start in the stage their bookings show: a completed visit -> customer, an upcoming booking ->
booked, otherwise new.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

T = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("customers", sa.Column("lead_stage", sa.String(16), nullable=False, server_default="new"))
    op.add_column("customers", sa.Column("assigned_user_id", sa.String(36)))
    op.add_column("customers", sa.Column("follow_up_at", T))
    op.add_column("customers", sa.Column("interest", sa.String(200)))
    op.add_column("customers", sa.Column("lost_reason", sa.String(300)))
    op.add_column("customers", sa.Column("last_contacted_at", T))
    op.add_column("customers", sa.Column("health_consent_at", T))
    op.create_index("ix_customers_stage", "customers", ["organization_id", "lead_stage"])
    op.execute("""UPDATE customers SET lead_stage = 'customer'
                  WHERE id IN (SELECT customer_id FROM bookings WHERE status = 'completed')""")
    op.execute("""UPDATE customers SET lead_stage = 'booked'
                  WHERE lead_stage = 'new'
                    AND id IN (SELECT customer_id FROM bookings WHERE status IN ('held', 'confirmed', 'checked_in'))""")

    op.create_table(
        "customer_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("author_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("created_at", T, nullable=False),
        sa.CheckConstraint("kind IN ('note', 'call', 'message', 'meeting', 'stage')", name="ck_customer_notes_kind"),
    )
    op.create_index("ix_customer_notes_customer", "customer_notes", ["customer_id", "created_at"])
    op.create_table(
        "service_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("booking_id", sa.String(36), sa.ForeignKey("bookings.id")),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("record_day", sa.Date, nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("findings", sa.Text),
        sa.Column("treatment", sa.Text),
        sa.Column("advice", sa.Text),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id")),
        sa.Column("author_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", T, nullable=False),
        sa.Column("updated_at", T),
        sa.CheckConstraint("category IN ('dental', 'aesthetic', 'therapy', 'other')", name="ck_service_records_category"),
    )
    op.create_index("ix_service_records_customer", "service_records", ["customer_id", "record_day"])
    op.create_table(
        "record_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("record_id", sa.String(36), sa.ForeignKey("service_records.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("created_at", T, nullable=False),
    )
    op.create_index("ix_record_files_record", "record_files", ["record_id"])


def downgrade() -> None:
    op.drop_index("ix_record_files_record", "record_files")
    op.drop_table("record_files")
    op.drop_index("ix_service_records_customer", "service_records")
    op.drop_table("service_records")
    op.drop_index("ix_customer_notes_customer", "customer_notes")
    op.drop_table("customer_notes")
    op.drop_index("ix_customers_stage", "customers")
    with op.batch_alter_table("customers") as batch:
        for column in ("health_consent_at", "last_contacted_at", "lost_reason", "interest", "follow_up_at",
                       "assigned_user_id", "lead_stage"):
            batch.drop_column(column)
