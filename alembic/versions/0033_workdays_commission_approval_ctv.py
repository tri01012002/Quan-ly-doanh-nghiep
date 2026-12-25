"""Workdays and commission for the accountant: the staff member who referred a customer, the timesheet corrected
by hand, commission months sent for approval and approved, commission adjustments and payouts.

Nothing is removed or recalculated: months closed before this revision keep their lines and count as approved
(they were final when closed); customers have no referrer until someone sets one.

customers is referenced by many tables: its column is added with plain ALTER TABLE (without REFERENCES on SQLite,
so that the column can be dropped again). commission_periods is rebuilt (small table) to add its status check.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-22 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0033'
down_revision: Union[str, Sequence[str], None] = '0032'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _rebuild() -> str:
    """SQLite changes a constraint by rebuilding the table; PostgreSQL alters it in place (and refuses to drop a
    table other tables point to)."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade() -> None:
    if _sqlite():
        # Rebuilding commission_periods (referenced by commission_lines): foreign keys off, before the first write.
        op.execute("PRAGMA foreign_keys=OFF")
        op.execute("ALTER TABLE customers ADD COLUMN referrer_employee_id VARCHAR(36)")
    else:
        op.add_column('customers', sa.Column('referrer_employee_id', sa.String(36), nullable=True))
        op.create_foreign_key('fk_customers_referrer_employee', 'customers', 'employees',
                              ['referrer_employee_id'], ['id'])

    with op.batch_alter_table('commission_periods', recreate=_rebuild()) as batch:
        batch.add_column(sa.Column('status', sa.String(16), nullable=False, server_default='pending'))
        batch.add_column(sa.Column('approved_by_user_id', sa.String(36), nullable=True))
        batch.add_column(sa.Column('approved_at', T, nullable=True))
        batch.add_column(sa.Column('approval_note', sa.String(500), nullable=True))
        batch.create_foreign_key('fk_commission_periods_approved_by', 'users', ['approved_by_user_id'], ['id'])
        batch.create_check_constraint('ck_commission_periods_status', "status IN ('pending', 'approved')")
    # Months closed before approvals existed were final: they stay as they are, approved.
    op.execute("UPDATE commission_periods SET status = 'approved'")

    op.create_table(
        'commission_adjustments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=False),
        sa.Column('month', sa.String(7), nullable=False),
        sa.Column('employee_id', sa.String(36), sa.ForeignKey('employees.id'), nullable=False),
        sa.Column('role', sa.String(16), nullable=True),
        sa.Column('amount_vnd', sa.BigInteger(), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.CheckConstraint('amount_vnd <> 0', name='ck_commission_adjustments_amount'),
        sa.CheckConstraint("role IS NULL OR role IN ('performer', 'assistant', 'seller', 'referrer', 'collaborator')",
                           name='ck_commission_adjustments_role'),
    )
    op.create_index('ix_commission_adjustments_month', 'commission_adjustments', ['branch_id', 'month'])

    op.create_table(
        'commission_payouts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=False),
        sa.Column('period_id', sa.String(36), sa.ForeignKey('commission_periods.id'), nullable=False),
        sa.Column('month', sa.String(7), nullable=False),
        sa.Column('employee_id', sa.String(36), sa.ForeignKey('employees.id'), nullable=False),
        sa.Column('amount_vnd', sa.BigInteger(), nullable=False),
        sa.Column('method', sa.String(16), nullable=False),
        sa.Column('paid_on', sa.Date(), nullable=False),
        sa.Column('reference', sa.String(100), nullable=True),
        sa.Column('note', sa.String(500), nullable=True),
        sa.Column('payroll_adjustment_id', sa.String(36), nullable=True),
        sa.Column('paid_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('voided_at', T, nullable=True),
        sa.Column('voided_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('void_reason', sa.String(500), nullable=True),
        sa.CheckConstraint('amount_vnd > 0', name='ck_commission_payouts_amount'),
        sa.CheckConstraint("method IN ('salary', 'cash', 'bank_transfer')", name='ck_commission_payouts_method'),
    )
    op.create_index('ix_commission_payouts_period', 'commission_payouts', ['period_id', 'employee_id'])

    op.create_table(
        'timesheet_adjustments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=False),
        sa.Column('employee_id', sa.String(36), sa.ForeignKey('employees.id'), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('code', sa.String(16), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('employee_id', 'day', name='uq_timesheet_adjustments_day'),
        sa.CheckConstraint("code IN ('work', 'half', 'absent', 'annual', 'personal', 'sick', 'unpaid', 'holiday')",
                           name='ck_timesheet_adjustments_code'),
    )
    op.create_index('ix_timesheet_adjustments_branch_day', 'timesheet_adjustments', ['branch_id', 'day'])


def downgrade() -> None:
    if _sqlite():
        op.execute("PRAGMA foreign_keys=OFF")
    op.drop_index('ix_timesheet_adjustments_branch_day', 'timesheet_adjustments')
    op.drop_table('timesheet_adjustments')
    op.drop_index('ix_commission_payouts_period', 'commission_payouts')
    op.drop_table('commission_payouts')
    op.drop_index('ix_commission_adjustments_month', 'commission_adjustments')
    op.drop_table('commission_adjustments')
    with op.batch_alter_table('commission_periods', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_commission_periods_status', type_='check')
        batch.drop_constraint('fk_commission_periods_approved_by', type_='foreignkey')
        batch.drop_column('approval_note')
        batch.drop_column('approved_at')
        batch.drop_column('approved_by_user_id')
        batch.drop_column('status')
    if not _sqlite():
        op.drop_constraint('fk_customers_referrer_employee', 'customers', type_='foreignkey')
    op.drop_column('customers', 'referrer_employee_id')
