"""Articles of the massage website that visitors found helpful.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-29 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

import spa.db


revision: str = '0044'
down_revision: Union[str, Sequence[str], None] = '0043'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'web_post_likes',
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('slug', sa.String(length=160), nullable=False),
        sa.Column('visitor', sa.String(length=64), nullable=False),
        sa.Column('created_at', spa.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.PrimaryKeyConstraint('organization_id', 'slug', 'visitor'),
    )


def downgrade() -> None:
    op.drop_table('web_post_likes')
