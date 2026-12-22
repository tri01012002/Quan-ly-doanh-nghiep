"""Commission rates by job title: a rate can apply only to staff of one title (Employee.department: doctor,
technician, assistant ...), between the service / group level and the rate of one person.

Adds a nullable column: every existing rate keeps its scope key and applies to every title, as before.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-22 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0034'
down_revision: Union[str, Sequence[str], None] = '0033'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("commission_rules", sa.Column("department", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("commission_rules") as batch:
        batch.drop_column("department")
