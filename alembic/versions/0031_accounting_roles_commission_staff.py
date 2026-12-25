"""Accounting module per the Excel "Nghiệp vụ kế toán": cashier and chief accountant roles; who took part in a
service and for which part (booking_staff); referrer and collaborator commission roles; commission policies with
an effective day; the CTV on a customer; what a payment is for (service, deposit, advance); the service a refund
is for; commission adjustment lines for later refunds.

Spas that exist keep what their staff could already do: the new accounting permissions start from the Excel
defaults, so the grants listed in spa.services.permissions.LEGACY_GRANTS are stored for them as overrides.

customers, payments and bookings are referenced by many tables: columns are added with plain ALTER TABLE.
memberships and commission_rules are rebuilt to change their checks and unique key.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-20 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from spa.db import new_id


revision: str = '0031'
down_revision: Union[str, Sequence[str], None] = '0030'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ROLES = ("owner", "manager", "receptionist", "telesale", "technician", "doctor", "marketing", "accountant",
             "assistant")
NEW_ROLES = OLD_ROLES + ("cashier", "chief_accountant")
OLD_COMMISSION = ("performer", "assistant", "seller")
NEW_COMMISSION = OLD_COMMISSION + ("referrer", "collaborator")
# Same as spa.services.permissions.LEGACY_GRANTS (copied: a migration must not change when the app does).
LEGACY_GRANTS = (("manager", "payments.collect"), ("receptionist", "payments.collect"),
                 ("manager", "audit.view"), ("accountant", "refunds.approve"))
T = sa.DateTime(timezone=True)


def _in(values) -> str:
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


def _foreign_keys_off() -> None:
    # Rebuilding commission_rules / memberships: SQLite allows dropping a referenced table only with foreign keys
    # off, and the pragma works only before the first write.
    if op.get_bind().dialect.name == "sqlite":
        op.execute("PRAGMA foreign_keys=OFF")


def _add(table: str, ddl_sqlite: str, column: sa.Column, fk: tuple | None = None) -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute(f"ALTER TABLE {table} ADD COLUMN {ddl_sqlite}")
    else:
        op.add_column(table, column)
        if fk:
            op.create_foreign_key(None, table, fk[0], [column.name], [fk[1]])


def _rebuild() -> str:
    """SQLite changes a constraint by rebuilding the table; PostgreSQL alters it in place (and refuses to drop a
    table other tables point to)."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade() -> None:
    _foreign_keys_off()
    with op.batch_alter_table('memberships', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_memberships_role', type_='check')
        batch.create_check_constraint('ck_memberships_role', f"role IN {_in(NEW_ROLES)}")

    with op.batch_alter_table('commission_rules', recreate=_rebuild()) as batch:
        batch.add_column(sa.Column('effective_from', sa.Date(), nullable=False, server_default='2000-01-01'))
        batch.drop_constraint('ck_commission_rules_role', type_='check')
        batch.create_check_constraint('ck_commission_rules_role', f"role IN {_in(NEW_COMMISSION)}")
        batch.drop_constraint('uq_commission_rules_scope', type_='unique')
        batch.create_unique_constraint('uq_commission_rules_scope', ['organization_id', 'scope_key', 'effective_from'])

    op.create_table(
        'booking_staff',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('booking_id', sa.String(36), sa.ForeignKey('bookings.id', ondelete='CASCADE'), nullable=False),
        sa.Column('employee_id', sa.String(36), sa.ForeignKey('employees.id'), nullable=False),
        sa.Column('role', sa.String(16), nullable=False),
        sa.Column('share_bp', sa.Integer(), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('booking_id', 'role', 'employee_id', name='uq_booking_staff'),
        sa.CheckConstraint(f"role IN {_in(NEW_COMMISSION)}", name='ck_booking_staff_role'),
        sa.CheckConstraint('share_bp BETWEEN 1 AND 10000', name='ck_booking_staff_share'),
    )
    op.create_index('ix_booking_staff_booking', 'booking_staff', ['booking_id'])
    op.create_index('ix_booking_staff_employee', 'booking_staff', ['employee_id'])

    with op.batch_alter_table('commission_lines') as batch:
        batch.add_column(sa.Column('share_bp', sa.Integer(), nullable=False, server_default='10000'))
        batch.add_column(sa.Column('refund_payment_id', sa.String(36), sa.ForeignKey(
            'payments.id', name='fk_commission_lines_refund_payment'), nullable=True))

    _add('customers', 'collaborator_id VARCHAR(36) REFERENCES employees (id)',
         sa.Column('collaborator_id', sa.String(36), nullable=True), ('employees', 'id'))
    _add('payments', "purpose VARCHAR(16) NOT NULL DEFAULT 'service' "
                     "CONSTRAINT ck_payments_purpose CHECK (purpose IN ('service','deposit','advance'))",
         sa.Column('purpose', sa.String(16), nullable=False, server_default='service'))
    if op.get_bind().dialect.name != "sqlite":
        op.create_check_constraint('ck_payments_purpose', 'payments', "purpose IN ('service','deposit','advance')")
    _add('refund_requests', 'booking_id VARCHAR(36) REFERENCES bookings (id)',
         sa.Column('booking_id', sa.String(36), nullable=True), ('bookings', 'id'))

    conn = op.get_bind()
    for (org_id,) in conn.execute(sa.text("SELECT id FROM organizations")).fetchall():
        for role, key in LEGACY_GRANTS:
            exists = conn.execute(sa.text(
                "SELECT 1 FROM role_permissions WHERE organization_id = :o AND role = :r AND permission = :p"),
                {"o": org_id, "r": role, "p": key}).first()
            if not exists:
                conn.execute(sa.text(
                    "INSERT INTO role_permissions (id, organization_id, role, permission, allowed) "
                    "VALUES (:id, :o, :r, :p, :a)"), {"id": new_id(), "o": org_id, "r": role, "p": key, "a": True})


def downgrade() -> None:
    _foreign_keys_off()
    keys = ("customers.collaborator", "revenue.record", "payments.collect", "refunds.request", "refunds.approve",
            "commissions.configure", "reports.accounting", "books.lock", "audit.view", "commissions.close")
    op.execute(f"DELETE FROM role_permissions WHERE permission IN {_in(keys)} OR role IN ('cashier', 'chief_accountant')")
    op.execute("UPDATE memberships SET role = 'accountant' WHERE role IN ('cashier', 'chief_accountant')")
    op.execute("DELETE FROM commission_lines WHERE refund_payment_id IS NOT NULL OR role IN ('referrer', 'collaborator')")
    op.execute("DELETE FROM commission_rules WHERE role IN ('referrer', 'collaborator')")
    # Only the latest version of each policy survives (the old key allows one per scope).
    op.execute("DELETE FROM commission_rules WHERE EXISTS (SELECT 1 FROM commission_rules newer "
               "WHERE newer.organization_id = commission_rules.organization_id "
               "AND newer.scope_key = commission_rules.scope_key "
               "AND newer.effective_from > commission_rules.effective_from)")
    op.drop_column('refund_requests', 'booking_id')
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint('ck_payments_purpose', 'payments', type_='check')
    op.drop_column('payments', 'purpose')
    op.drop_column('customers', 'collaborator_id')
    with op.batch_alter_table('commission_lines') as batch:
        batch.drop_constraint('fk_commission_lines_refund_payment', type_='foreignkey')
        batch.drop_column('refund_payment_id')
        batch.drop_column('share_bp')
    op.drop_index('ix_booking_staff_employee', 'booking_staff')
    op.drop_index('ix_booking_staff_booking', 'booking_staff')
    op.drop_table('booking_staff')
    with op.batch_alter_table('commission_rules', recreate=_rebuild()) as batch:
        batch.drop_constraint('uq_commission_rules_scope', type_='unique')
        batch.create_unique_constraint('uq_commission_rules_scope', ['organization_id', 'scope_key'])
        batch.drop_constraint('ck_commission_rules_role', type_='check')
        batch.create_check_constraint('ck_commission_rules_role', f"role IN {_in(OLD_COMMISSION)}")
        batch.drop_column('effective_from')
    with op.batch_alter_table('memberships', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_memberships_role', type_='check')
        batch.create_check_constraint('ck_memberships_role', f"role IN {_in(OLD_ROLES)}")
