"""Commission: rates, closed months and their lines; amount charged on bookings

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('charged_vnd', sa.BigInteger(), nullable=True))

    op.create_table('commission_rules',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('service_id', sa.String(length=36), nullable=True),
    sa.Column('employee_id', sa.String(length=36), nullable=True),
    sa.Column('branch_id', sa.String(length=36), nullable=True),
    sa.Column('scope_key', sa.String(length=100), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('rate_bp', sa.Integer(), nullable=True),
    sa.Column('amount_vnd', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("role IN ('performer', 'seller')", name='ck_commission_rules_role'),
    sa.CheckConstraint("(kind = 'percent' AND rate_bp BETWEEN 0 AND 10000 AND amount_vnd IS NULL)"
                       " OR (kind = 'fixed' AND amount_vnd >= 0 AND rate_bp IS NULL)",
                       name='ck_commission_rules_value'),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.ForeignKeyConstraint(['service_id'], ['services.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'scope_key', name='uq_commission_rules_scope')
    )
    op.create_table('commission_periods',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('branch_id', sa.String(length=36), nullable=False),
    sa.Column('month', sa.String(length=7), nullable=False),
    sa.Column('total_vnd', sa.BigInteger(), nullable=False),
    sa.Column('line_count', sa.Integer(), nullable=False),
    sa.Column('closed_by_user_id', sa.String(length=36), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
    sa.ForeignKeyConstraint(['closed_by_user_id'], ['users.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('branch_id', 'month', name='uq_commission_periods_month')
    )
    op.create_table('commission_lines',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('period_id', sa.String(length=36), nullable=False),
    sa.Column('booking_id', sa.String(length=36), nullable=False),
    sa.Column('employee_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('base_vnd', sa.BigInteger(), nullable=False),
    sa.Column('rule_scope', sa.String(length=16), nullable=True),
    sa.Column('kind', sa.String(length=16), nullable=True),
    sa.Column('rate_bp', sa.Integer(), nullable=True),
    sa.Column('amount_vnd', sa.BigInteger(), nullable=True),
    sa.Column('commission_vnd', sa.BigInteger(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.ForeignKeyConstraint(['period_id'], ['commission_periods.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id']),
    sa.ForeignKeyConstraint(['employee_id'], ['employees.id']),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('commission_lines', schema=None) as batch_op:
        batch_op.create_index('ix_commission_lines_period_employee', ['period_id', 'employee_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('commission_lines', schema=None) as batch_op:
        batch_op.drop_index('ix_commission_lines_period_employee')
    op.drop_table('commission_lines')
    op.drop_table('commission_periods')
    op.drop_table('commission_rules')
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.drop_column('charged_vnd')
