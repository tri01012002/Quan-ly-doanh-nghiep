"""Service packages (gói dịch vụ): templates in the price list; sold packages are treatment plans.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_packages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_vnd", sa.BigInteger(), nullable=False),
        sa.Column("valid_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_service_packages_org_code"),
        sa.CheckConstraint("price_vnd >= 0", name="ck_service_packages_price"),
        sa.CheckConstraint("valid_days IS NULL OR valid_days BETWEEN 1 AND 3650", name="ck_service_packages_valid_days"),
    )
    op.create_table(
        "service_package_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("package_id", sa.String(36), sa.ForeignKey("service_packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_id", sa.String(36), sa.ForeignKey("services.id"), nullable=False),
        sa.Column("sessions", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("package_id", "service_id", name="uq_service_package_items"),
        sa.CheckConstraint("sessions BETWEEN 1 AND 50", name="ck_service_package_items_sessions"),
    )
    with op.batch_alter_table("treatment_plans") as batch:
        batch.add_column(sa.Column("package_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("expires_on", sa.Date(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("PRAGMA foreign_keys=OFF")
    with op.batch_alter_table("treatment_plans") as batch:
        batch.drop_column("expires_on")
        batch.drop_column("package_id")
    op.drop_table("service_package_items")
    op.drop_table("service_packages")
