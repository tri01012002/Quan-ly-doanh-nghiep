"""Staff who take turns at several branches.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-30 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0046'
down_revision: Union[str, Sequence[str], None] = '0045'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'employee_branches',
        sa.Column('employee_id', sa.String(length=36), nullable=False),
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('employee_id', 'branch_id'),
    )
    op.create_index('ix_employee_branches_branch', 'employee_branches', ['branch_id'])


def downgrade() -> None:
    op.drop_index('ix_employee_branches_branch', table_name='employee_branches')
    op.drop_table('employee_branches')
