"""Contract features (clauses 2.2, 2.5, 2.9, 4, 5, 6.3, 8.3, 9, 10): companies behind the branches and opening hours, KPI
targets, approval of large discounts, automatic care of leads, call guides, marketing campaigns, content and landing
pages, fanpage comments, the access log of customer data with its alerts, and the internal assistant's questions.

Only adds: no row is changed or removed. branches and customers are referenced by many tables, so their columns are
added with plain ALTER TABLE; staff_notifications (small) is rebuilt for its longer list of kinds.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-25 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0035'
down_revision: Union[str, Sequence[str], None] = '0034'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)
OLD_KINDS = ('new_booking', 'changed', 'taken_away', 'cancelled', 'to_assign', 'assigned', 'customer_change')
NEW_KINDS = OLD_KINDS + ('lead_assigned', 'care_due', 'care_escalated', 'approval', 'content', 'comment', 'security')
COLUMNS = (('branches', 'email', 'VARCHAR(254)'), ('branches', 'opening_hours', 'TEXT'),
           ('branches', 'company_id', 'VARCHAR(36)'), ('customers', 'campaign_id', 'VARCHAR(36)'))


def _kinds(values) -> str:
    return "kind IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    if op.get_bind().dialect.name == 'sqlite':
        op.execute('PRAGMA foreign_keys=OFF')
    for table, column, kind in COLUMNS:
        op.execute(f'ALTER TABLE {table} ADD COLUMN {column} {kind}')
    with op.batch_alter_table('staff_notifications') as batch:
        batch.drop_constraint('ck_staff_notifications_kind', type_='check')
        batch.add_column(sa.Column('link', sa.String(200), nullable=True))
        batch.create_check_constraint('ck_staff_notifications_kind', _kinds(NEW_KINDS))

    op.create_table(
        'assistant_queries',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('question', sa.String(1000), nullable=False),
        sa.Column('topic', sa.String(32), nullable=True),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('sources_json', sa.Text(), nullable=False),
        sa.Column('used_ai', sa.Boolean(), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.CheckConstraint("status IN ('answered', 'refused', 'no_data')", name='ck_assistant_queries_status'),
    )
    op.create_index('ix_assistant_queries_user', 'assistant_queries', ['user_id', 'created_at'])

    op.create_table(
        'call_guides',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('stage', sa.String(16), nullable=True),
        sa.Column('category', sa.String(32), nullable=True),
        sa.Column('language', sa.String(8), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('approved_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('approved_at', T, nullable=True),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.CheckConstraint("kind IN ('stage', 'tip', 'faq', 'objection', 'notice')", name='ck_call_guides_kind'),
        sa.CheckConstraint("language IN ('vi', 'en', 'ko', 'ja', 'zh')", name='ck_call_guides_language'),
        sa.CheckConstraint(
            "stage IS NULL OR stage IN ('opening', 'discovery', 'consulting', 'objection', 'closing', "
            "'follow_up')",
            name='ck_call_guides_stage'),
    )
    op.create_index('ix_call_guides_org', 'call_guides', ['organization_id', 'kind'])

    op.create_table(
        'care_settings',
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), primary_key=True),
        sa.Column('auto_assign', sa.Boolean(), nullable=False),
        sa.Column('auto_tasks', sa.Boolean(), nullable=False),
        sa.Column('alerts', sa.Boolean(), nullable=False),
        sa.Column('reassign', sa.Boolean(), nullable=False),
        sa.Column('first_contact_minutes', sa.Integer(), nullable=False),
        sa.Column('escalate_after_minutes', sa.Integer(), nullable=False),
        sa.Column('retry_hours', sa.Integer(), nullable=False),
        sa.Column('max_attempts', sa.Integer(), nullable=False),
        sa.Column('no_reply_days', sa.Integer(), nullable=False),
        sa.Column('after_visit_days', sa.Integer(), nullable=False),
        sa.Column('at_risk_days', sa.Integer(), nullable=False),
        sa.Column('scoring_json', sa.Text(), nullable=True),
        sa.Column('scoring_approved_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('scoring_approved_at', T, nullable=True),
        sa.Column('started_at', T, nullable=True),
    )

    op.create_table(
        'companies',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('brand', sa.String(200), nullable=True),
        sa.Column('tax_code', sa.String(20), nullable=True),
        sa.Column('address', sa.String(500), nullable=True),
        sa.Column('phone', sa.String(32), nullable=True),
        sa.Column('email', sa.String(254), nullable=True),
        sa.Column('website', sa.String(300), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'name', name='uq_companies_name'),
    )

    op.create_table(
        'data_access_logs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('action', sa.String(32), nullable=False),
        sa.Column('entity_id', sa.String(64), nullable=True),
        sa.Column('label', sa.String(300), nullable=True),
        sa.Column('rows', sa.Integer(), nullable=True),
        sa.Column('ip', sa.String(64), nullable=True),
        sa.Column('created_at', T, nullable=False),
    )
    op.create_index('ix_data_access_logs_org', 'data_access_logs', ['organization_id', 'created_at'])
    op.create_index('ix_data_access_logs_user', 'data_access_logs', ['user_id', 'created_at'])

    op.create_table(
        'metric_approvals',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('definitions_hash', sa.String(64), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('note', sa.String(500), nullable=True),
        sa.Column('approved_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('approved_at', T, nullable=False),
    )
    op.create_index('ix_metric_approvals_org', 'metric_approvals', ['organization_id', 'approved_at'])

    op.create_table(
        'security_alerts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('kind', sa.String(32), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('dedupe_key', sa.String(200), nullable=False),
        sa.Column('detail', sa.String(500), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.Column('resolved_at', T, nullable=True),
        sa.Column('resolved_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('resolution', sa.String(500), nullable=True),
        sa.CheckConstraint(
            "kind IN ('many_customers', 'off_hours', 'big_export', 'failed_logins')",
            name='ck_security_alerts_kind'),
        sa.UniqueConstraint('organization_id', 'dedupe_key', name='uq_security_alerts_dedupe'),
    )
    op.create_index('ix_security_alerts_org', 'security_alerts', ['organization_id', 'created_at'])

    op.create_table(
        'security_settings',
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), primary_key=True),
        sa.Column('alerts_enabled', sa.Boolean(), nullable=False),
        sa.Column('max_customers_per_hour', sa.Integer(), nullable=False),
        sa.Column('max_export_rows', sa.Integer(), nullable=False),
        sa.Column('max_failed_logins', sa.Integer(), nullable=False),
        sa.Column('work_start_hour', sa.Integer(), nullable=False),
        sa.Column('work_end_hour', sa.Integer(), nullable=False),
    )

    op.create_table(
        'assignment_rules',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('source', sa.String(32), nullable=True),
        sa.Column('interest_words', sa.String(500), nullable=True),
        sa.Column('method', sa.String(16), nullable=False),
        sa.Column('user_ids', sa.Text(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', T, nullable=False),
        sa.CheckConstraint("method IN ('round_robin', 'least_loaded')", name='ck_assignment_rules_method'),
    )
    op.create_index('ix_assignment_rules_org', 'assignment_rules', ['organization_id', 'priority'])

    op.create_table(
        'marketing_campaigns',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('code', sa.String(32), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('company_id', sa.String(36), sa.ForeignKey('companies.id'), nullable=True),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('objective', sa.Text(), nullable=True),
        sa.Column('audience', sa.Text(), nullable=True),
        sa.Column('positioning', sa.Text(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('platforms', sa.String(200), nullable=False),
        sa.Column('start_day', sa.Date(), nullable=False),
        sa.Column('end_day', sa.Date(), nullable=False),
        sa.Column('budget_vnd', sa.BigInteger(), nullable=False),
        sa.Column('resources', sa.Text(), nullable=True),
        sa.Column('target_leads', sa.Integer(), nullable=True),
        sa.Column('target_bookings', sa.Integer(), nullable=True),
        sa.Column('target_revenue_vnd', sa.BigInteger(), nullable=True),
        sa.Column('owner_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('decided_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('decided_at', T, nullable=True),
        sa.Column('decision_note', sa.String(500), nullable=True),
        sa.CheckConstraint('budget_vnd >= 0', name='ck_marketing_campaigns_budget'),
        sa.CheckConstraint('end_day >= start_day', name='ck_marketing_campaigns_days'),
        sa.CheckConstraint(
            "status IN ('draft', 'pending', 'approved', 'running', 'done', 'cancelled')",
            name='ck_marketing_campaigns_status'),
        sa.UniqueConstraint('organization_id', 'code', name='uq_marketing_campaigns_code'),
    )

    op.create_table(
        'content_items',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('code', sa.String(32), nullable=False),
        sa.Column('campaign_id', sa.String(36), sa.ForeignKey('marketing_campaigns.id'), nullable=True),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('platforms', sa.String(200), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('idea', sa.Text(), nullable=True),
        sa.Column('script', sa.Text(), nullable=True),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('visual_brief', sa.Text(), nullable=True),
        sa.Column('files', sa.Text(), nullable=True),
        sa.Column('file_format', sa.String(200), nullable=True),
        sa.Column('ai_tools', sa.String(300), nullable=True),
        sa.Column('licence_note', sa.String(500), nullable=True),
        sa.Column('is_medical', sa.Boolean(), nullable=False),
        sa.Column('shows_patient', sa.Boolean(), nullable=False),
        sa.Column('patient_consent_ref', sa.String(300), nullable=True),
        sa.Column('owner_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('due_on', sa.Date(), nullable=True),
        sa.Column('publish_on', sa.Date(), nullable=True),
        sa.Column('reviewed_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('reviewed_at', T, nullable=True),
        sa.Column('approved_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('approved_at', T, nullable=True),
        sa.Column('published_at', T, nullable=True),
        sa.Column('published_url', sa.String(500), nullable=True),
        sa.Column('reusable', sa.Boolean(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('updated_at', T, nullable=False),
        sa.CheckConstraint(
            "kind IN ('article', 'image', 'short_video', 'video', 'ad', 'landing_page', 'other')",
            name='ck_content_items_kind'),
        sa.CheckConstraint(
            "status IN ('idea', 'in_progress', 'review', 'approval', 'approved', 'published', 'revise')",
            name='ck_content_items_status'),
        sa.UniqueConstraint('organization_id', 'code', name='uq_content_items_code'),
    )
    op.create_index('ix_content_items_org', 'content_items', ['organization_id', 'status'])
    op.create_index('ix_content_items_publish', 'content_items', ['organization_id', 'publish_on'])

    op.create_table(
        'kpi_targets',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('month', sa.String(7), nullable=False),
        sa.Column('metric', sa.String(32), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('department', sa.String(32), nullable=True),
        sa.Column('employee_id', sa.String(36), sa.ForeignKey('employees.id'), nullable=True),
        sa.Column('target_value', sa.BigInteger(), nullable=False),
        sa.Column('note', sa.String(500), nullable=True),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('decided_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('decided_at', T, nullable=True),
        sa.Column('decision_note', sa.String(500), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name='ck_kpi_targets_status'),
        sa.CheckConstraint('target_value >= 0', name='ck_kpi_targets_value'),
    )
    op.create_index('ix_kpi_targets_month', 'kpi_targets', ['organization_id', 'month'])

    op.create_table(
        'landing_pages',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('slug', sa.String(80), unique=True, nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('brand', sa.String(200), nullable=True),
        sa.Column('intro', sa.Text(), nullable=True),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('theme', sa.String(16), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('company_id', sa.String(36), sa.ForeignKey('companies.id'), nullable=True),
        sa.Column('campaign_id', sa.String(36), sa.ForeignKey('marketing_campaigns.id'), nullable=True),
        sa.Column('service_ids', sa.Text(), nullable=False),
        sa.Column('show_prices', sa.Boolean(), nullable=False),
        sa.Column('show_team', sa.Boolean(), nullable=False),
        sa.Column('legal_text', sa.Text(), nullable=True),
        sa.Column('privacy_text', sa.Text(), nullable=False),
        sa.Column('button_label', sa.String(60), nullable=False),
        sa.Column('thank_you', sa.String(500), nullable=False),
        sa.Column('is_published', sa.Boolean(), nullable=False),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
    )
    op.create_index('ix_landing_pages_org', 'landing_pages', ['organization_id'])

    op.create_table(
        'content_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('content_id', sa.String(36), sa.ForeignKey('content_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('action', sa.String(32), nullable=False),
        sa.Column('note', sa.String(1000), nullable=True),
        sa.Column('snapshot', sa.Text(), nullable=True),
        sa.Column('created_at', T, nullable=False),
    )
    op.create_index('ix_content_events_content', 'content_events', ['content_id', 'created_at'])

    op.create_table(
        'content_metrics',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('content_id', sa.String(36), sa.ForeignKey('content_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('platform', sa.String(16), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('reach', sa.BigInteger(), nullable=False),
        sa.Column('impressions', sa.BigInteger(), nullable=False),
        sa.Column('interactions', sa.BigInteger(), nullable=False),
        sa.Column('video_views', sa.BigInteger(), nullable=False),
        sa.Column('visits', sa.BigInteger(), nullable=False),
        sa.Column('cost_vnd', sa.BigInteger(), nullable=False),
        sa.Column('entered_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('entered_at', T, nullable=False),
        sa.UniqueConstraint('content_id', 'platform', 'day', name='uq_content_metrics_day'),
    )

    op.create_table(
        'content_steps',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('content_id', sa.String(36), sa.ForeignKey('content_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('step', sa.String(16), nullable=False),
        sa.Column('owner_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('due_on', sa.Date(), nullable=True),
        sa.Column('output', sa.String(1000), nullable=True),
        sa.Column('done_at', T, nullable=True),
        sa.Column('done_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.CheckConstraint(
            "step IN ('research', 'idea', 'plan', 'writing', 'design', 'production', 'editing', 'review',"
            " 'approval', 'publish', 'measure', 'optimise')",
            name='ck_content_steps_step'),
        sa.UniqueConstraint('content_id', 'step', name='uq_content_steps_step'),
    )

    op.create_table(
        'landing_visits',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('page_id', sa.String(36), sa.ForeignKey('landing_pages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('source', sa.String(64), nullable=False),
        sa.Column('views', sa.Integer(), nullable=False),
        sa.Column('leads', sa.Integer(), nullable=False),
        sa.UniqueConstraint('page_id', 'day', 'source', name='uq_landing_visits_day'),
    )

    op.create_table(
        'lead_submissions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('page_id', sa.String(36), sa.ForeignKey('landing_pages.id'), nullable=False),
        sa.Column('campaign_id', sa.String(36), sa.ForeignKey('marketing_campaigns.id'), nullable=True),
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id'), nullable=False),
        sa.Column('is_new_customer', sa.Boolean(), nullable=False),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('utm_source', sa.String(100), nullable=True),
        sa.Column('utm_medium', sa.String(100), nullable=True),
        sa.Column('utm_campaign', sa.String(100), nullable=True),
        sa.Column('consent_text', sa.Text(), nullable=False),
        sa.Column('created_at', T, nullable=False),
    )
    op.create_index('ix_lead_submissions_customer', 'lead_submissions', ['customer_id'])
    op.create_index('ix_lead_submissions_page', 'lead_submissions', ['page_id', 'created_at'])

    op.create_table(
        'page_comments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=False),
        sa.Column('channel_account_id', sa.String(36), sa.ForeignKey('channel_accounts.id'), nullable=False),
        sa.Column('external_id', sa.String(128), nullable=False),
        sa.Column('post_id', sa.String(128), nullable=True),
        sa.Column('author_name', sa.String(200), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('assigned_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('handled_at', T, nullable=True),
        sa.Column('handled_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('note', sa.String(500), nullable=True),
        sa.CheckConstraint("status IN ('new', 'replied', 'ignored')", name='ck_page_comments_status'),
        sa.UniqueConstraint('channel_account_id', 'external_id', name='uq_page_comments_external'),
    )
    op.create_index('ix_page_comments_status', 'page_comments', ['organization_id', 'status'])

    op.create_table(
        'care_tasks',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('customer_id', sa.String(36), sa.ForeignKey('customers.id'), nullable=False),
        sa.Column('booking_id', sa.String(36), sa.ForeignKey('bookings.id'), nullable=True),
        sa.Column('assigned_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('due_at', T, nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('dedupe_key', sa.String(120), nullable=True),
        sa.Column('created_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', T, nullable=False),
        sa.Column('alerted_at', T, nullable=True),
        sa.Column('escalated_at', T, nullable=True),
        sa.Column('done_at', T, nullable=True),
        sa.Column('done_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('result', sa.String(16), nullable=True),
        sa.Column('result_note', sa.String(1000), nullable=True),
        sa.CheckConstraint(
            "kind IN ('first_contact', 'call_back', 'consult', 'confirm_booking', 'no_reply', "
            "'after_visit', 'at_risk', 'other')",
            name='ck_care_tasks_kind'),
        sa.CheckConstraint(
            "result IS NULL OR result IN ('reached', 'no_answer', 'wrong_number', 'refused', 'stop', "
            "'booked', 'other')",
            name='ck_care_tasks_result'),
        sa.CheckConstraint("status IN ('open', 'done', 'cancelled')", name='ck_care_tasks_status'),
        sa.UniqueConstraint('organization_id', 'dedupe_key', name='uq_care_tasks_dedupe'),
    )
    op.create_index('ix_care_tasks_customer', 'care_tasks', ['customer_id'])
    op.create_index('ix_care_tasks_due', 'care_tasks', ['organization_id', 'status', 'due_at'])
    op.create_index('ix_care_tasks_user', 'care_tasks', ['assigned_user_id', 'status'])

    op.create_table(
        'discount_requests',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id'), nullable=False),
        sa.Column('branch_id', sa.String(36), sa.ForeignKey('branches.id'), nullable=False),
        sa.Column('plan_id', sa.String(36), sa.ForeignKey('treatment_plans.id'), nullable=False),
        sa.Column('item_id', sa.String(36), sa.ForeignKey('treatment_plan_items.id'), nullable=False),
        sa.Column('gross_vnd', sa.BigInteger(), nullable=False),
        sa.Column('discount_vnd', sa.BigInteger(), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('requested_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('requested_at', T, nullable=False),
        sa.Column('decided_by_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('decided_at', T, nullable=True),
        sa.Column('decision_note', sa.String(500), nullable=True),
        sa.CheckConstraint('discount_vnd > 0 AND discount_vnd <= gross_vnd', name='ck_discount_requests_amount'),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name='ck_discount_requests_status'),
    )
    op.create_index('ix_discount_requests_plan', 'discount_requests', ['plan_id'])
    op.create_index('ix_discount_requests_status', 'discount_requests', ['organization_id', 'status'])

def downgrade() -> None:
    if op.get_bind().dialect.name == 'sqlite':
        op.execute('PRAGMA foreign_keys=OFF')
    op.drop_table('discount_requests')
    op.drop_table('care_tasks')
    op.drop_table('page_comments')
    op.drop_table('lead_submissions')
    op.drop_table('landing_visits')
    op.drop_table('content_steps')
    op.drop_table('content_metrics')
    op.drop_table('content_events')
    op.drop_table('landing_pages')
    op.drop_table('kpi_targets')
    op.drop_table('content_items')
    op.drop_table('marketing_campaigns')
    op.drop_table('assignment_rules')
    op.drop_table('security_settings')
    op.drop_table('security_alerts')
    op.drop_table('metric_approvals')
    op.drop_table('data_access_logs')
    op.drop_table('companies')
    op.drop_table('care_settings')
    op.drop_table('call_guides')
    op.drop_table('assistant_queries')
    op.execute("DELETE FROM staff_notifications WHERE NOT (" + _kinds(OLD_KINDS) + ")")
    with op.batch_alter_table('staff_notifications') as batch:
        batch.drop_constraint('ck_staff_notifications_kind', type_='check')
        batch.drop_column('link')
        batch.create_check_constraint('ck_staff_notifications_kind', _kinds(OLD_KINDS))
    for table, column, _ in reversed(COLUMNS):
        op.execute(f'ALTER TABLE {table} DROP COLUMN {column}')
