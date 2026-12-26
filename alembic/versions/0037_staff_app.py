"""Staff app: weekly schedule requests, profile photos, the networks staff may check in from,
and the standard workdays of a month.

Only new, empty tables: nothing existing changes, and check-in stays open until a branch enters its addresses.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-26 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0037'
down_revision: Union[str, Sequence[str], None] = '0036'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)


def _ref(name, target, **kwargs):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), **kwargs)


def upgrade() -> None:
    op.create_table(
        'week_requests',
        sa.Column('id', sa.String(36), primary_key=True),
        _ref('organization_id', 'organizations.id', nullable=False),
        _ref('branch_id', 'branches.id', nullable=False),
        _ref('employee_id', 'employees.id', nullable=False),
        sa.Column('week', sa.Date(), nullable=False),
        sa.Column('off_days', sa.String(100), nullable=False),
        sa.Column('half_days', sa.String(120), nullable=False),
        sa.Column('note', sa.String(200)),
        sa.Column('status', sa.String(16), nullable=False),
        _ref('decided_by_user_id', 'users.id'),
        sa.Column('decided_at', T),
        sa.Column('decision_note', sa.String(500)),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('employee_id', 'week', name='uq_week_requests_employee_week'),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name='ck_week_requests_status'))
    op.create_index('ix_week_requests_branch', 'week_requests', ['branch_id', 'status', 'week'])
    op.create_table(
        'employee_photos',
        _ref('employee_id', 'employees.id', primary_key=True),
        _ref('organization_id', 'organizations.id', nullable=False),
        sa.Column('data_url', sa.Text(), nullable=False),
        sa.Column('updated_at', T, nullable=False))
    op.create_table(
        'attendance_networks',
        _ref('branch_id', 'branches.id', primary_key=True),
        _ref('organization_id', 'organizations.id', nullable=False),
        sa.Column('addresses', sa.String(1000), nullable=False),
        _ref('updated_by_user_id', 'users.id'),
        sa.Column('updated_at', T, nullable=False))

    op.create_table(
        'work_months',
        _ref('branch_id', 'branches.id', primary_key=True),
        sa.Column('month', sa.String(7), primary_key=True),
        _ref('organization_id', 'organizations.id', nullable=False),
        sa.Column('workdays', sa.Integer(), nullable=False),
        _ref('updated_by_user_id', 'users.id'),
        sa.Column('updated_at', T, nullable=False),
        sa.CheckConstraint('workdays BETWEEN 1 AND 31', name='ck_work_months_workdays'))


def downgrade() -> None:
    for table in ('work_months', 'attendance_networks', 'employee_photos', 'week_requests'):
        op.drop_table(table)
