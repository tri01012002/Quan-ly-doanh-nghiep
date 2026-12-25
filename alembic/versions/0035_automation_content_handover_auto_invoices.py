"""Automatic e-invoices, automation rules with a pause switch, website leads, marketing cost, content production,
acceptance and handover tickets, the internal assistant, backup runs; opening hours, brand and deletion of a branch;
country, language, time zone and campaign of a customer; call summaries; knowledge with dates and audience.

Nothing starts by itself: automatic invoicing is off until the owner turns it on, automations keep running as before.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-25 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0035'
down_revision: Union[str, Sequence[str], None] = '0034'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)
OLD_KINDS = ("new_booking", "changed", "taken_away", "cancelled", "to_assign", "assigned", "customer_change")

PLAIN_COLUMNS = {
    'invoices': [sa.Column('is_auto', sa.Boolean(), nullable=False, server_default=sa.false()),
                 sa.Column('next_send_at', T)],
    'branches': [sa.Column('brand', sa.String(200)), sa.Column('opening_hours', sa.String(400)),
                 sa.Column('deleted_at', T), sa.Column('delete_reason', sa.String(300))],
    'customers': [sa.Column('country', sa.String(2)), sa.Column('language', sa.String(5)),
                  sa.Column('timezone', sa.String(64)), sa.Column('campaign', sa.String(120))],
    'calls': [sa.Column('summary', sa.Text()), sa.Column('summary_source', sa.String(16)),
              sa.Column('summary_by_user_id', sa.String(36))],
    'knowledge_articles': [sa.Column('effective_from', sa.Date()), sa.Column('effective_to', sa.Date()),
                           sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
                           sa.Column('audience', sa.String(16), nullable=False, server_default='public'),
                           sa.Column('roles', sa.String(200), nullable=False, server_default='')],
}


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _kinds(values) -> str:
    return "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _id(*args, **kwargs):
    return sa.Column('id', sa.String(36), primary_key=True)


def _org():
    return sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False)


def _user(name):
    return sa.Column(name, sa.String(36), sa.ForeignKey('users.id'))


def upgrade() -> None:
    if _sqlite():
        op.execute("PRAGMA foreign_keys=OFF")
    for table, columns in PLAIN_COLUMNS.items():
        for column in columns:
            op.add_column(table, column._copy())
    if not _sqlite():
        op.create_foreign_key('fk_calls_summary_by', 'calls', 'users', ['summary_by_user_id'], ['id'])
        # "ledger_DT" has nine letters. SQLite does not enforce lengths; PostgreSQL refused the first accounting sync.
        op.alter_column('document_counters', 'doc_type', type_=sa.String(16), existing_type=sa.String(8),
                        existing_nullable=False)

    with op.batch_alter_table('invoice_settings') as batch:
        batch.drop_constraint('ck_invoice_settings_gateway', type_='check')
        batch.add_column(sa.Column('api_url', sa.String(300)))
        batch.add_column(sa.Column('api_token', sa.Text()))
        batch.add_column(sa.Column('auto_issue', sa.String(16), nullable=False, server_default='off'))
        batch.add_column(sa.Column('auto_summary', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('auto_summary_time', sa.String(5), nullable=False, server_default='21:30'))
        batch.add_column(sa.Column('auto_lock_until', T))
        batch.create_check_constraint('ck_invoice_settings_gateway', "gateway IN ('manual', 'demo', 'sandbox', 'api')")
        batch.create_check_constraint('ck_invoice_settings_auto', "auto_issue IN ('off', 'paid', 'completed')")
    with op.batch_alter_table('staff_notifications') as batch:
        batch.drop_constraint('ck_staff_notifications_kind', type_='check')
        batch.create_check_constraint('ck_staff_notifications_kind', _kinds((*OLD_KINDS, 'automation')))

    op.create_table(
        'automation_rules', _id(), _org(),
        sa.Column('key', sa.String(32), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('config_json', sa.Text(), nullable=False),
        sa.Column('pause_reason', sa.String(300)),
        _user('changed_by_user_id'),
        sa.Column('changed_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'key', name='uq_automation_rules'))
    op.create_table(
        'automation_runs', _id(), _org(),
        sa.Column('key', sa.String(32), nullable=False),
        sa.Column('event_key', sa.String(160), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('detail', sa.String(500)),
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id')),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'key', 'event_key', name='uq_automation_runs_event'),
        sa.CheckConstraint("status IN ('done', 'skipped', 'failed')", name='ck_automation_runs_status'))
    op.create_index('ix_automation_runs_org', 'automation_runs', ['organization_id', 'created_at'])
    op.create_table(
        'web_leads', _id(), _org(),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id')),
        sa.Column('submission_key', sa.String(80), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id')),
        sa.Column('full_name', sa.String(200), nullable=False),
        sa.Column('phone', sa.String(32), nullable=False),
        sa.Column('email', sa.String(254)),
        sa.Column('country', sa.String(2)),
        sa.Column('language', sa.String(5), nullable=False),
        sa.Column('interest', sa.String(200)),
        sa.Column('message', sa.Text()),
        sa.Column('source', sa.String(32), nullable=False),
        sa.Column('campaign', sa.String(120)),
        sa.Column('page', sa.String(300)),
        sa.Column('spam_reason', sa.String(64)),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'submission_key', name='uq_web_leads_submission'),
        sa.CheckConstraint("status IN ('accepted', 'existing', 'spam')", name='ck_web_leads_status'))
    op.create_index('ix_web_leads_org', 'web_leads', ['organization_id', 'created_at'])
    op.create_table(
        'channel_metrics', _id(), _org(),
        sa.Column('month', sa.String(7), nullable=False),
        sa.Column('source', sa.String(32), nullable=False),
        sa.Column('reach', sa.Integer(), nullable=False),
        sa.Column('visits', sa.Integer(), nullable=False),
        sa.Column('cost_vnd', sa.BigInteger(), nullable=False),
        _user('updated_by_user_id'),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'month', 'source', name='uq_channel_metrics'))
    op.create_table(
        'content_items', _id(), _org(),
        sa.Column('code', sa.String(16), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('channel', sa.String(32)),
        sa.Column('language', sa.String(5), nullable=False),
        sa.Column('brief', sa.Text()),
        sa.Column('kpi', sa.String(500)),
        sa.Column('body', sa.Text(), nullable=False),
        _user('owner_user_id'),
        sa.Column('deadline', sa.Date()),
        sa.Column('stage', sa.String(16), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('approved_version', sa.Integer()),
        _user('first_approver_id'),
        _user('final_approver_id'),
        sa.Column('is_medical', sa.Boolean(), nullable=False),
        sa.Column('medical_version', sa.Integer()),
        _user('medical_approver_id'),
        sa.Column('uses_ai', sa.Boolean(), nullable=False),
        sa.Column('license_note', sa.Text()),
        sa.Column('file_id', sa.String(36), sa.ForeignKey('drive_files.id', ondelete='SET NULL')),
        sa.Column('source_item_id', sa.String(36), sa.ForeignKey('content_items.id')),
        sa.Column('source_version', sa.Integer()),
        sa.Column('show_on_site', sa.Boolean(), nullable=False),
        sa.Column('published_at', T),
        sa.Column('published_version', sa.Integer()),
        sa.Column('published_title', sa.String(300)),
        sa.Column('published_body', sa.Text()),
        _user('created_by_user_id'),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'code', name='uq_content_items_code'),
        sa.CheckConstraint("kind IN ('article', 'image', 'banner', 'infographic', 'video', 'translation')",
                           name='ck_content_items_kind'),
        sa.CheckConstraint("stage IN ('idea', 'planned', 'producing', 'review1', 'review2', 'approved', 'published', "
                           "'archived')", name='ck_content_items_stage'))
    op.create_index('ix_content_items_stage', 'content_items', ['organization_id', 'stage'])
    op.create_table(
        'content_events', _id(),
        sa.Column('item_id', sa.String(36), sa.ForeignKey('content_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(32), nullable=False),
        sa.Column('note', sa.String(500)),
        sa.Column('title', sa.String(300)),
        sa.Column('body', sa.Text()),
        _user('user_id'),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('item_id', 'seq', name='uq_content_events_seq'))
    op.create_table(
        'tickets', _id(), _org(),
        sa.Column('code', sa.String(16), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('module', sa.String(100)),
        sa.Column('clause', sa.String(32)),
        sa.Column('severity', sa.String(16)),
        sa.Column('status', sa.String(16), nullable=False),
        _user('owner_user_id'),
        sa.Column('deadline', sa.Date()),
        sa.Column('details_json', sa.Text(), nullable=False),
        sa.Column('reopened', sa.Integer(), nullable=False),
        _user('created_by_user_id'),
        _user('approved_by_user_id'),
        sa.Column('approved_at', T),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'code', name='uq_tickets_code'),
        sa.CheckConstraint("kind IN ('bug', 'change', 'handover', 'incident', 'acceptance')", name='ck_tickets_kind'))
    op.create_index('ix_tickets_kind', 'tickets', ['organization_id', 'kind', 'status'])
    op.create_table(
        'ticket_events', _id(),
        sa.Column('ticket_id', sa.String(36), sa.ForeignKey('tickets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('from_status', sa.String(16)),
        sa.Column('to_status', sa.String(16)),
        sa.Column('note', sa.String(1000)),
        _user('user_id'),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('ticket_id', 'seq', name='uq_ticket_events_seq'))
    op.create_table(
        'assistant_questions', _id(), _org(),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('question', sa.String(1000), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('found', sa.Boolean(), nullable=False),
        sa.Column('sources_json', sa.Text(), nullable=False),
        sa.Column('created_at', T, nullable=False))
    op.create_index('ix_assistant_questions_user', 'assistant_questions', ['user_id', 'created_at'])
    op.create_table(
        'backup_runs', _id(),
        sa.Column('ok', sa.Boolean(), nullable=False),
        sa.Column('file', sa.String(200)),
        sa.Column('size_bytes', sa.BigInteger()),
        sa.Column('message', sa.String(500)),
        sa.Column('seconds', sa.Integer(), nullable=False),
        sa.Column('created_at', T, nullable=False))
    op.create_index('ix_backup_runs_at', 'backup_runs', ['created_at'])
    op.create_table(
        'customer_invoice_profiles',
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id'), primary_key=True), _org(),
        sa.Column('buyer_name', sa.String(200)),
        sa.Column('buyer_company', sa.String(400)),
        sa.Column('buyer_tax_code', sa.String(14)),
        sa.Column('buyer_address', sa.String(400)),
        sa.Column('buyer_email', sa.String(200)),
        sa.Column('auto_invoice', sa.Boolean(), nullable=False),
        sa.Column('updated_at', T, nullable=False))


def downgrade() -> None:
    if _sqlite():
        op.execute("PRAGMA foreign_keys=OFF")
    for table in ('customer_invoice_profiles', 'backup_runs', 'assistant_questions', 'ticket_events', 'tickets',
                  'content_events', 'content_items', 'channel_metrics', 'web_leads', 'automation_runs',
                  'automation_rules'):
        op.drop_table(table)
    op.execute("DELETE FROM staff_notifications WHERE kind = 'automation'")
    with op.batch_alter_table('staff_notifications') as batch:
        batch.drop_constraint('ck_staff_notifications_kind', type_='check')
        batch.create_check_constraint('ck_staff_notifications_kind', _kinds(OLD_KINDS))
    op.execute("UPDATE invoice_settings SET gateway = 'manual' WHERE gateway = 'api'")
    with op.batch_alter_table('invoice_settings') as batch:
        batch.drop_constraint('ck_invoice_settings_auto', type_='check')
        batch.drop_constraint('ck_invoice_settings_gateway', type_='check')
        for name in ('auto_lock_until', 'auto_summary_time', 'auto_summary', 'auto_issue', 'api_token', 'api_url'):
            batch.drop_column(name)
        batch.create_check_constraint('ck_invoice_settings_gateway', "gateway IN ('manual', 'demo', 'sandbox')")
    if not _sqlite():
        op.drop_constraint('fk_calls_summary_by', 'calls', type_='foreignkey')
    for table, columns in PLAIN_COLUMNS.items():
        for column in reversed(columns):
            op.drop_column(table, column.name)
