"""Daily report: settings on the spa, Zalo recipients, link codes, reports made

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plain ADD COLUMN (no table rebuild): every other table references organizations.
    op.add_column('organizations', sa.Column('daily_report_enabled', sa.Boolean(), nullable=False,
                                             server_default=sa.true()))
    op.add_column('organizations', sa.Column('daily_report_time', sa.String(length=5), nullable=False,
                                             server_default='21:00'))

    op.create_table('report_recipients',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('channel_account_id', sa.String(length=36), nullable=False),
    sa.Column('external_user_id', sa.String(length=128), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.ForeignKeyConstraint(['user_id'], ['users.id']),
    sa.ForeignKeyConstraint(['channel_account_id'], ['channel_accounts.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'user_id', name='uq_report_recipients_user')
    )
    with op.batch_alter_table('report_recipients', schema=None) as batch_op:
        batch_op.create_index('ix_report_recipients_external', ['channel_account_id', 'external_user_id'], unique=False)

    op.create_table('report_link_codes',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('code', sa.String(length=12), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.ForeignKeyConstraint(['user_id'], ['users.id']),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('report_link_codes', schema=None) as batch_op:
        batch_op.create_index('ix_report_link_codes_code', ['code'], unique=False)

    op.create_table('daily_reports',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('facts_json', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('comment_source', sa.String(length=16), nullable=False),
    sa.Column('comment_note', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'day', name='uq_daily_reports_day')
    )


def downgrade() -> None:
    op.drop_table('daily_reports')
    with op.batch_alter_table('report_link_codes', schema=None) as batch_op:
        batch_op.drop_index('ix_report_link_codes_code')
    op.drop_table('report_link_codes')
    with op.batch_alter_table('report_recipients', schema=None) as batch_op:
        batch_op.drop_index('ix_report_recipients_external')
    op.drop_table('report_recipients')
    op.drop_column('organizations', 'daily_report_time')
    op.drop_column('organizations', 'daily_report_enabled')
