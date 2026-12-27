"""Protection of customer data on screen: masked phone numbers in lists, the user's name over the page, no copying,
and a screen that locks itself.

Going back drops the four settings; nothing else changes.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-27 14:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0039'
down_revision: Union[str, Sequence[str], None] = '0038'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('security_settings') as table:
        for name in ('hide_phones', 'watermark', 'block_copy'):
            table.add_column(sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.true()))
        table.add_column(sa.Column('lock_minutes', sa.Integer(), nullable=False, server_default='15'))


def downgrade() -> None:
    with op.batch_alter_table('security_settings') as table:
        for name in ('lock_minutes', 'block_copy', 'watermark', 'hide_phones'):
            table.drop_column(name)
