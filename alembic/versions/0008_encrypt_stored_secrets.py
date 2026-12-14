"""encrypt secrets stored in plain text: channel tokens, call centre keys

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-14

Data only, no schema change: the columns stay TEXT and now hold "enc1:" + a Fernet token, encrypted with
the first key in DATA_ENCRYPTION_KEYS (set it in .env before running this in production).
"""
from typing import Sequence, Union

from alembic import op

from spa import crypto

revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    crypto.reencrypt_all(op.get_bind(), rotate=False)


def downgrade() -> None:
    crypto.decrypt_all(op.get_bind())
