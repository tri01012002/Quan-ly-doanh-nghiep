"""Attendance by the company Wi-Fi: scanners, registered phones, days.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-29 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

import spa.db


revision: str = '0043'
down_revision: Union[str, Sequence[str], None] = '0042'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'wifi_sites',
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('key_hash', sa.String(length=64), nullable=False),
        sa.Column('url', sa.String(length=200), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('last_seen_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('created_at', spa.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.PrimaryKeyConstraint('branch_id'),
        sa.UniqueConstraint('key_hash'),
    )
    op.create_table(
        'wifi_phones',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.Column('employee_id', sa.String(length=36), nullable=False),
        sa.Column('consent_at', spa.db.UTCDateTime(), nullable=False),
        sa.Column('last_seen_at', spa.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('employee_id', 'branch_id', name='uq_wifi_phones_employee_branch'),
    )
    op.create_table(
        'wifi_days',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.Column('employee_id', sa.String(length=36), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('first_seen_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('last_seen_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('gap_minutes', sa.Integer(), nullable=False),
        sa.Column('other_phone', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('asked_in_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('asked_out_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('reason', sa.String(length=300), nullable=True),
        sa.Column('half', sa.Boolean(), nullable=False),
        sa.Column('attendance_id', sa.String(length=36), nullable=True),
        sa.Column('decided_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('decided_at', spa.db.UTCDateTime(), nullable=True),
        sa.Column('decision_note', sa.String(length=300), nullable=True),
        sa.CheckConstraint("status IN ('open', 'auto', 'check', 'sent', 'approved', 'rejected')", name='ck_wifi_days_status'),
        sa.ForeignKeyConstraint(['attendance_id'], ['attendance.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
        sa.ForeignKeyConstraint(['decided_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('employee_id', 'day', name='uq_wifi_days_employee_day'),
    )
    op.create_index('ix_wifi_days_status', 'wifi_days', ['organization_id', 'status', 'day'])


def downgrade() -> None:
    op.drop_table('wifi_days')
    op.drop_table('wifi_phones')
    op.drop_table('wifi_sites')
