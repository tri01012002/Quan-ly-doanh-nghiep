"""Services without a fixed price: the price is entered with each booking.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-30 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0045'
down_revision: Union[str, Sequence[str], None] = '0044'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('services', sa.Column('price_varies', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('services', sa.Column('price_note', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('services', 'price_note')
    op.drop_column('services', 'price_varies')
