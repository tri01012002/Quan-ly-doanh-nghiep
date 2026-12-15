"""Per-trade charts on service records: tooth chart for dental, pain scale and body areas for therapy, skin type and
concerns for aesthetic. Stored as encrypted JSON (health data, Nghị định 13/2023).

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("service_records", sa.Column("chart", sa.Text))


def downgrade() -> None:
    with op.batch_alter_table("service_records") as batch:
        batch.drop_column("chart")
