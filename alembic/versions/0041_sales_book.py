"""The clinic's monthly sheet: sales written down when they happen, a second doctor on a plan, the customer's address.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-28 10:00:00

"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0041'
down_revision: Union[str, Sequence[str], None] = '0040'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('address', sa.String(length=300), nullable=True))
    with op.batch_alter_table('treatment_plans', schema=None, recreate='never') as batch_op:
        batch_op.add_column(sa.Column('assistant_employee_id', sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column('sales_by_stage', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table('sales_entries',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('branch_id', sa.String(length=36), nullable=False),
    sa.Column('plan_id', sa.String(length=36), nullable=False),
    sa.Column('item_id', sa.String(length=36), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('amount_vnd', sa.BigInteger(), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("kind IN ('sale','changed','cancelled')", name='ck_sales_entries_kind'),
    sa.ForeignKeyConstraint(['branch_id'], ['branches.id'], ),
    sa.ForeignKeyConstraint(['item_id'], ['treatment_plan_items.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['plan_id'], ['treatment_plans.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('sales_entries', schema=None) as batch_op:
        batch_op.create_index('ix_sales_entries_branch', ['branch_id', 'recorded_at'], unique=False)
        batch_op.create_index('ix_sales_entries_plan', ['plan_id'], unique=False)
    _book_what_was_agreed()


def _book_what_was_agreed() -> None:
    """Plans agreed before the book existed: what they are worth now, on the day the customer agreed."""
    bind = op.get_bind()
    plans = sa.table('treatment_plans', sa.column('id'), sa.column('organization_id'), sa.column('branch_id'),
                     sa.column('accepted_at', sa.DateTime(timezone=True)))
    items = sa.table('treatment_plan_items', sa.column('id'), sa.column('plan_id'), sa.column('status'),
                     sa.column('unit_price_vnd'), sa.column('quantity'), sa.column('discount_vnd'))
    book = sa.table('sales_entries', *(sa.column(c) for c in ('id', 'organization_id', 'branch_id', 'plan_id', 'item_id',
                                                             'kind', 'amount_vnd')),
                    sa.column('recorded_at', sa.DateTime(timezone=True)))
    found = bind.execute(
        sa.select(plans.c.organization_id, plans.c.branch_id, items.c.plan_id, items.c.id,
                  items.c.unit_price_vnd * items.c.quantity - items.c.discount_vnd, plans.c.accepted_at)
        .join(plans, plans.c.id == items.c.plan_id)
        .where(plans.c.accepted_at.is_not(None), items.c.status != 'cancelled')).all()
    rows = [{'id': str(uuid.uuid4()), 'organization_id': org, 'branch_id': branch, 'plan_id': plan, 'item_id': item,
             'kind': 'sale', 'amount_vnd': amount, 'recorded_at': at} for org, branch, plan, item, amount, at in found if amount]
    if rows:
        op.bulk_insert(book, rows)


def downgrade() -> None:
    op.drop_table('sales_entries')
    with op.batch_alter_table('treatment_plans', schema=None) as batch_op:
        batch_op.drop_column('sales_by_stage')
        batch_op.drop_column('assistant_employee_id')
    with op.batch_alter_table('customers', schema=None) as batch_op:
        batch_op.drop_column('address')
