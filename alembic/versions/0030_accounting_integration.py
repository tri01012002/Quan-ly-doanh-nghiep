"""Accounting integration: connection and field mapping, sync queue and attempts, the sandbox accounting ledger,
tax figures approved in steps (frozen once approved), e-invoice send attempts and the "sandbox" e-invoice provider.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-19 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0030'
down_revision: Union[str, Sequence[str], None] = '0029'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)


def _rebuild() -> str:
    """SQLite changes a constraint by rebuilding the table; PostgreSQL alters it in place (and refuses to drop a
    table other tables point to)."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade() -> None:
    op.create_table(
        'accounting_connections',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False, unique=True),
        sa.Column('provider', sa.String(16), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('start_day', sa.Date(), nullable=False),
        sa.Column('simulate_outage', sa.Boolean(), nullable=False),
        sa.Column('field_map_json', sa.Text()),
        sa.Column('sync_lock_until', T),
        sa.Column('last_run_at', T),
        sa.Column('updated_at', T, nullable=False),
        sa.CheckConstraint("provider IN ('sandbox')", name='ck_accounting_connections_provider'),
    )
    op.create_table(
        'accounting_sync_items',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('entity', sa.String(16), nullable=False),
        sa.Column('source_id', sa.String(36), nullable=False),
        sa.Column('source_ref', sa.String(64), nullable=False),
        sa.Column('source_day', sa.Date()),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('payload_hash', sa.String(64), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('next_attempt_at', T),
        sa.Column('last_error_code', sa.String(48)),
        sa.Column('last_error', sa.String(500)),
        sa.Column('remote_id', sa.String(40)),
        sa.Column('created_at', T, nullable=False),
        sa.Column('sent_at', T),
        sa.UniqueConstraint('organization_id', 'entity', 'source_id', 'revision', name='uq_accounting_sync_revision'),
        sa.CheckConstraint("status IN ('pending','sent','failed','blocked','superseded')", name='ck_accounting_sync_status'),
    )
    op.create_index('ix_accounting_sync_status', 'accounting_sync_items', ['organization_id', 'status'])
    op.create_index('ix_accounting_sync_source', 'accounting_sync_items', ['organization_id', 'entity', 'source_id'])
    op.create_table(
        'accounting_sync_attempts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('item_id', sa.String(36), sa.ForeignKey('accounting_sync_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('at', T, nullable=False),
        sa.Column('ok', sa.Boolean(), nullable=False),
        sa.Column('error_code', sa.String(48)),
        sa.Column('message', sa.String(500)),
        sa.UniqueConstraint('item_id', 'attempt', name='uq_accounting_attempt'),
    )
    op.create_table(
        'accounting_ledger',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('entity', sa.String(16), nullable=False),
        sa.Column('external_key', sa.String(80), nullable=False),
        sa.Column('remote_id', sa.String(40), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('lines_json', sa.Text()),
        sa.Column('history_json', sa.Text(), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'external_key', name='uq_accounting_ledger_key'),
        sa.UniqueConstraint('organization_id', 'remote_id', name='uq_accounting_ledger_remote'),
    )
    op.create_table(
        'tax_periods',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('period', sa.String(7), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('figures_json', sa.Text()),
        sa.Column('prepared_by_user_id', sa.String(36), sa.ForeignKey('users.id')),
        sa.Column('prepared_at', T),
        sa.Column('checked_by_user_id', sa.String(36), sa.ForeignKey('users.id')),
        sa.Column('checked_at', T),
        sa.Column('approved_by_user_id', sa.String(36), sa.ForeignKey('users.id')),
        sa.Column('approved_at', T),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'period', name='uq_tax_periods_period'),
        sa.CheckConstraint("status IN ('draft','prepared','checked','approved')", name='ck_tax_periods_status'),
    )
    op.create_table(
        'tax_period_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('tax_period_id', sa.String(36), sa.ForeignKey('tax_periods.id'), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(24), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id')),
        sa.Column('reason', sa.String(500)),
        sa.Column('at', T, nullable=False),
        sa.UniqueConstraint('tax_period_id', 'seq', name='uq_tax_period_event_seq'),
    )
    op.create_table(
        'invoice_send_attempts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('invoice_id', sa.String(36), sa.ForeignKey('invoices.id'), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('at', T, nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id')),
        sa.Column('gateway', sa.String(16), nullable=False),
        sa.Column('outcome', sa.String(16), nullable=False),
        sa.Column('error_code', sa.String(48)),
        sa.Column('message', sa.String(500)),
        sa.Column('authority_code', sa.String(64)),
        sa.UniqueConstraint('invoice_id', 'attempt', name='uq_invoice_send_attempt'),
    )
    op.add_column('invoices', sa.Column('gateway_error_code', sa.String(48), nullable=True))
    with op.batch_alter_table('invoice_settings', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_invoice_settings_gateway', type_='check')
        batch.create_check_constraint('ck_invoice_settings_gateway', "gateway IN ('manual', 'demo', 'sandbox')")


def downgrade() -> None:
    op.execute("UPDATE invoice_settings SET gateway = 'demo' WHERE gateway = 'sandbox'")
    with op.batch_alter_table('invoice_settings', recreate=_rebuild()) as batch:
        batch.drop_constraint('ck_invoice_settings_gateway', type_='check')
        batch.create_check_constraint('ck_invoice_settings_gateway', "gateway IN ('manual', 'demo')")
    op.drop_column('invoices', 'gateway_error_code')
    op.drop_table('invoice_send_attempts')
    op.drop_table('tax_period_events')
    op.drop_table('tax_periods')
    op.drop_table('accounting_ledger')
    op.drop_table('accounting_sync_attempts')
    op.drop_index('ix_accounting_sync_source', 'accounting_sync_items')
    op.drop_index('ix_accounting_sync_status', 'accounting_sync_items')
    op.drop_table('accounting_sync_items')
    op.drop_table('accounting_connections')
