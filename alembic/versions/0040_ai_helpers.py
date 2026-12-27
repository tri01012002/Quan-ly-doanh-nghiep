"""AI helpers for staff: which are on and with whose key, rounds of calls made by the system, work the owner hands out.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-27 19:09:57.855433

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0040'
down_revision: Union[str, Sequence[str], None] = '0039'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('owner_tasks',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('detail', sa.String(length=1000), nullable=True),
    sa.Column('link', sa.String(length=200), nullable=True),
    sa.Column('assigned_user_id', sa.String(length=36), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=False),
    sa.Column('created_by_user_id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('done_note', sa.String(length=1000), nullable=True),
    sa.ForeignKeyConstraint(['assigned_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('owner_tasks', schema=None) as batch_op:
        batch_op.create_index('ix_owner_tasks_org', ['organization_id', 'created_at'], unique=False)
        batch_op.create_index('ix_owner_tasks_user', ['assigned_user_id', 'done_at'], unique=False)
    op.create_table('ai_campaigns',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('branch_id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('purpose', sa.String(length=24), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('daily', sa.Boolean(), nullable=False),
    sa.Column('start_hour', sa.Integer(), nullable=False),
    sa.Column('end_hour', sa.Integer(), nullable=False),
    sa.Column('max_attempts', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('created_by_user_id', sa.String(length=36), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('started_by_user_id', sa.String(length=36), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("purpose IN ('confirm_booking', 'after_visit', 'recall', 'new_lead')", name='ck_ai_campaigns_purpose'),
    sa.CheckConstraint("status IN ('draft', 'running', 'paused', 'done')", name='ck_ai_campaigns_status'),
    sa.ForeignKeyConstraint(['branch_id'], ['branches.id'], ),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['started_by_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('ai_campaigns', schema=None) as batch_op:
        batch_op.create_index('ix_ai_campaigns_org', ['organization_id', 'status'], unique=False)
    op.create_table('ai_settings',
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('api_key', sa.Text(), nullable=True),
    sa.Column('model', sa.String(length=64), nullable=False),
    sa.Column('uses', sa.String(length=200), nullable=False),
    sa.Column('daily_limit', sa.Integer(), nullable=False),
    sa.Column('used_on', sa.Date(), nullable=True),
    sa.Column('used_count', sa.Integer(), nullable=False),
    sa.Column('call_account_id', sa.String(length=36), nullable=True),
    sa.Column('caller_number', sa.String(length=32), nullable=True),
    sa.Column('staff_number', sa.String(length=32), nullable=True),
    sa.Column('voice', sa.String(length=48), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['call_account_id'], ['call_accounts.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('organization_id')
    )
    op.create_table('ai_calls',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('campaign_id', sa.String(length=36), nullable=False),
    sa.Column('customer_id', sa.String(length=36), nullable=False),
    sa.Column('booking_id', sa.String(length=36), nullable=True),
    sa.Column('dedupe_key', sa.String(length=80), nullable=False),
    sa.Column('token', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.String(length=300), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('next_try_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('dialed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('provider_call_id', sa.String(length=128), nullable=True),
    sa.Column('key_pressed', sa.String(length=8), nullable=True),
    sa.Column('result', sa.String(length=16), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("result IS NULL OR result IN ('confirmed', 'reschedule', 'satisfied', 'problem', 'interested', 'not_now', 'staff', 'stop', 'no_key')", name='ck_ai_calls_result'),
    sa.CheckConstraint("status IN ('queued', 'dialing', 'answered', 'no_answer', 'failed', 'skipped')", name='ck_ai_calls_status'),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ),
    sa.ForeignKeyConstraint(['campaign_id'], ['ai_campaigns.id'], ),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('campaign_id', 'dedupe_key', name='uq_ai_calls_once'),
    sa.UniqueConstraint('token')
    )
    with op.batch_alter_table('ai_calls', schema=None) as batch_op:
        batch_op.create_index('ix_ai_calls_customer', ['customer_id', 'dialed_at'], unique=False)
        batch_op.create_index('ix_ai_calls_due', ['status', 'next_try_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('ai_calls', schema=None) as batch_op:
        batch_op.drop_index('ix_ai_calls_due')
        batch_op.drop_index('ix_ai_calls_customer')
    op.drop_table('ai_calls')
    op.drop_table('ai_settings')
    with op.batch_alter_table('ai_campaigns', schema=None) as batch_op:
        batch_op.drop_index('ix_ai_campaigns_org')
    op.drop_table('ai_campaigns')
    with op.batch_alter_table('owner_tasks', schema=None) as batch_op:
        batch_op.drop_index('ix_owner_tasks_user')
        batch_op.drop_index('ix_owner_tasks_org')
    op.drop_table('owner_tasks')
