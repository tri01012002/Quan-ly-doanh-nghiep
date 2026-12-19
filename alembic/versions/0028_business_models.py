"""Business models per branch and per employee, the spa's own record fields per model.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-18 23:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0028'
down_revision: Union[str, Sequence[str], None] = '0027'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing branches keep doing everything they could do before.
    op.add_column('branches', sa.Column('business_models', sa.String(length=64), nullable=False,
                                        server_default='dental,aesthetic,therapy'))
    op.add_column('employees', sa.Column('business_models', sa.String(length=64), nullable=True))
    op.create_table(
        'business_model_configs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('model', sa.String(length=16), nullable=False),
        sa.Column('fields_json', sa.Text(), nullable=False),
        sa.Column('updated_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['updated_by_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('uq_business_model_configs', 'business_model_configs', ['organization_id', 'model'], unique=True)


def downgrade() -> None:
    op.drop_index('uq_business_model_configs', table_name='business_model_configs')
    op.drop_table('business_model_configs')
    with op.batch_alter_table('employees') as batch:
        batch.drop_column('business_models')
    with op.batch_alter_table('branches') as batch:
        batch.drop_column('business_models')
