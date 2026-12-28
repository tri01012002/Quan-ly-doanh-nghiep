"""The sales book keeps the quantity and unit price of a line as they were when it was sold.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-28 17:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0042'
down_revision: Union[str, Sequence[str], None] = '0041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('sales_entries', schema=None) as batch_op:
        batch_op.add_column(sa.Column('quantity', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('unit_price_vnd', sa.BigInteger(), nullable=True))
    # Entries written before: the line as it is now.
    op.execute(sa.text(
        "UPDATE sales_entries SET "
        "quantity = (SELECT i.quantity FROM treatment_plan_items i WHERE i.id = sales_entries.item_id), "
        "unit_price_vnd = (SELECT i.unit_price_vnd FROM treatment_plan_items i WHERE i.id = sales_entries.item_id)"))


def downgrade() -> None:
    with op.batch_alter_table('sales_entries', schema=None) as batch_op:
        batch_op.drop_column('unit_price_vnd')
        batch_op.drop_column('quantity')
