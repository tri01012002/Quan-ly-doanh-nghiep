"""Dental commission policy: commission on what the customer paid, on revenue or on revenue less cost, by
commission group of services, for staff on probation or official staff, and tiered by the month's total.

The policy: "khách thanh toán bao nhiêu trích bấy nhiêu"; groups Trụ, niềng / Nha tổng quát, sứ; the referrer
(dẫn khách) tiered by the month's total.

organizations, services and employees are referenced by many tables: columns are added with plain ALTER TABLE.
commission_rules is rebuilt to change its checks and widen its scope key. Spas that exist get commission on payment
(the policy asked for); Cấu hình > Hoa hồng can set it back to "when the service is done".

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-21 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0032'
down_revision: Union[str, Sequence[str], None] = '0031'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_VALUE = ("(kind = 'percent' AND rate_bp BETWEEN 0 AND 10000 AND amount_vnd IS NULL)"
             " OR (kind = 'fixed' AND amount_vnd >= 0 AND rate_bp IS NULL)")
NEW_VALUE = ("(kind = 'percent' AND rate_bp BETWEEN 0 AND 10000 AND amount_vnd IS NULL AND tiers IS NULL)"
             " OR (kind = 'fixed' AND amount_vnd >= 0 AND rate_bp IS NULL AND tiers IS NULL)"
             " OR (kind = 'tiered' AND tiers IS NOT NULL AND rate_bp IS NULL AND amount_vnd IS NULL)")


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _add(table: str, ddl_sqlite: str, column: sa.Column) -> None:
    if _sqlite():
        op.execute(f"ALTER TABLE {table} ADD COLUMN {ddl_sqlite}")
    else:
        op.add_column(table, column)


def _rebuild() -> str:
    """SQLite changes a constraint by rebuilding the table; PostgreSQL alters it in place (and refuses to drop a
    table other tables point to)."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade() -> None:
    if _sqlite():
        # Rebuilding commission_rules: SQLite allows it only with foreign keys off, set before the first write.
        op.execute("PRAGMA foreign_keys=OFF")
    with op.batch_alter_table('commission_rules', recreate=_rebuild()) as batch:
        batch.alter_column('scope_key', existing_type=sa.String(100), type_=sa.String(200), existing_nullable=False)
        batch.add_column(sa.Column('service_group', sa.String(64), nullable=True))
        batch.add_column(sa.Column('staff_status', sa.String(16), nullable=True))
        batch.add_column(sa.Column('tiers', sa.Text(), nullable=True))
        batch.add_column(sa.Column('base', sa.String(16), nullable=False, server_default='revenue'))
        batch.drop_constraint('ck_commission_rules_value', type_='check')
        batch.create_check_constraint('ck_commission_rules_value', NEW_VALUE)
        batch.create_check_constraint('ck_commission_rules_base', "base IN ('revenue', 'margin')")
        batch.create_check_constraint('ck_commission_rules_status',
                                      "staff_status IS NULL OR staff_status IN ('probation', 'official')")
        batch.create_check_constraint('ck_commission_rules_one_service_scope',
                                      "service_id IS NULL OR service_group IS NULL")

    with op.batch_alter_table('commission_lines') as batch:
        batch.add_column(sa.Column('basis', sa.String(16), nullable=True))
        batch.add_column(sa.Column('revenue_vnd', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('cost_vnd', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('paid_vnd', sa.BigInteger(), nullable=True))

    _add('organizations', "commission_basis VARCHAR(8) NOT NULL DEFAULT 'paid'",
         sa.Column('commission_basis', sa.String(8), nullable=False, server_default='paid'))
    _add('services', 'commission_group VARCHAR(64)', sa.Column('commission_group', sa.String(64), nullable=True))
    _add('employees', 'probation_until DATE', sa.Column('probation_until', sa.Date(), nullable=True))


def downgrade() -> None:
    if _sqlite():
        op.execute("PRAGMA foreign_keys=OFF")
    op.drop_column('employees', 'probation_until')
    op.drop_column('services', 'commission_group')
    op.drop_column('organizations', 'commission_basis')
    with op.batch_alter_table('commission_lines') as batch:
        batch.drop_column('paid_vnd')
        batch.drop_column('cost_vnd')
        batch.drop_column('revenue_vnd')
        batch.drop_column('basis')
    # Rates the old table cannot hold (tiered, by group, by staff status) go.
    op.execute("DELETE FROM commission_rules WHERE kind = 'tiered' OR service_group IS NOT NULL "
               "OR staff_status IS NOT NULL")
    with op.batch_alter_table('commission_rules', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_commission_rules_one_service_scope', type_='check')
        batch.drop_constraint('ck_commission_rules_status', type_='check')
        batch.drop_constraint('ck_commission_rules_base', type_='check')
        batch.drop_constraint('ck_commission_rules_value', type_='check')
        batch.create_check_constraint('ck_commission_rules_value', OLD_VALUE)
        batch.drop_column('base')
        batch.drop_column('tiers')
        batch.drop_column('staff_status')
        batch.drop_column('service_group')
        batch.alter_column('scope_key', existing_type=sa.String(200), type_=sa.String(100), existing_nullable=False)
