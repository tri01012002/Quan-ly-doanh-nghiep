"""Roles, permissions one by one, data scopes, exceptions per account, staff teams, permission log;
leave: half days, drafts, corrections with history, attachments; notes on the services a customer uses.

Nothing is deleted and no account is changed: every stored choice of the owner is copied to the permissions its old
checkbox covered, accounts without a branch keep "every branch" (now written down, so new ones no longer get it by
being left empty), and each category lead gets a team made of the technicians with a skill in those categories.

Going back: the added tables and columns are dropped; a leave draft becomes cancelled, one sent back becomes waiting,
half a day counts as one. Restore the backup instead to get back exactly what there was.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-26 18:00:00

"""
from datetime import UTC, datetime
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = '0038'
down_revision: Union[str, Sequence[str], None] = '0037'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

T = sa.DateTime(timezone=True)
OLD_STATUSES = "status IN ('pending', 'approved', 'rejected', 'cancelled')"
NEW_STATUSES = "status IN ('draft', 'pending', 'returned', 'approved', 'rejected', 'cancelled')"
ROLES = {'manager': ('manager', 'manager_spa', 'manager_dental'), 'technician': ('technician', 'team_lead')}
SPLIT = {
    'customers.edit': ('customers.add', 'customers.edit', 'customers.notes_add', 'customers.notes_edit', 'customers.status', 'customers.merge_request', 'leads.view', 'leads.handle', 'care.add'),
    'customers.assign': ('customers.assign', 'customers.transfer'),
    'customers.merge': ('customers.merge', 'customers.merge_approve', 'customers.merge_reject'),
    'customers.delete': ('customers.delete', 'customers.restore'),
    'reports.export': ('reports.export', 'dashboard.export'),
    'payments.collect': ('payments.collect', 'payments.view', 'payments.confirm', 'payments.print', 'payments.close_drawer'),
    'refunds.approve': ('refunds.approve', 'refunds.reject'),
    'reports.accounting': ('reports.accounting', 'debts.view', 'profit.view', 'commissions.view_all', 'commissions.policy_view', 'timesheet.view'),
    'books.lock': ('books.lock', 'books.unlock'),
    'commissions.approve': ('commissions.approve', 'commissions.reject'),
    'timesheet.manage': ('timesheet.manage', 'timesheet.view'),
    'collaborators.manage': ('collaborators.view', 'collaborators.add', 'collaborators.edit', 'collaborators.lock', 'collaborators.unlock'),
    'staff.manage': ('staff.view', 'staff.add', 'staff.edit', 'staff.lock', 'staff.unlock', 'staff.title', 'staff.department', 'staff.skills', 'accounts.view', 'accounts.create', 'accounts.edit', 'accounts.lock', 'accounts.unlock', 'accounts.password', 'accounts.role'),
    'automation.manage': ('automation.manage', 'automation.view'),
    'tickets.manage': ('tickets.manage', 'tickets.view'),
    'care.view_all': ('care.assign',),
    'marketing.manage': ('marketing.manage', 'marketing.view', 'marketing.add', 'marketing.publish', 'landing.edit', 'comments.handle', 'sources.edit'),
    'marketing.approve': ('marketing.approve', 'marketing.reject', 'landing.publish'),
    'records.view': ('records.view', 'follow_ups.view'),
    'records.edit': ('records.edit', 'records.add', 'records.assign', 'records.notes_add', 'sessions.add', 'follow_ups.add', 'follow_ups.edit'),
    'records.files': ('records.files', 'records.files_add', 'records.files_delete'),
}
SPLIT_SCOPES = {
    'customers.everyone': (('customers', 'branch', 'assigned'), ('records', 'branch', 'assigned')),
    'customers.money': (('customers', 'financial', 'assigned'),),
    'care.view_all': (('care', 'branch', 'assigned'),),
}
OLD_KEYS = (
    'assistant.use',
    'audit.view',
    'automation.manage',
    'books.lock',
    'care.view_all',
    'collaborators.manage',
    'commissions.adjust',
    'commissions.approve',
    'commissions.close',
    'commissions.configure',
    'commissions.pay',
    'commissions.reopen',
    'customers.all_branches',
    'customers.assign',
    'customers.collaborator',
    'customers.contact',
    'customers.delete',
    'customers.edit',
    'customers.everyone',
    'customers.export',
    'customers.merge',
    'customers.money',
    'customers.view',
    'kpi.propose',
    'marketing.approve',
    'marketing.manage',
    'marketing.review',
    'payments.collect',
    'records.clinical',
    'records.edit',
    'records.files',
    'records.view',
    'refunds.approve',
    'refunds.request',
    'reports.accounting',
    'reports.export',
    'revenue.record',
    'security.view',
    'staff.manage',
    'stock.value',
    'tickets.approve',
    'tickets.manage',
    'timesheet.manage',
)
CATEGORY_LABELS = {'massage': 'Massage', 'therapy': 'Trị liệu', 'dental': 'Nha khoa', 'aesthetic': 'Thẩm mỹ', 'spa': 'Spa',
                   'other': 'Khác'}
APPEND_ONLY = ('permission_changes', 'leave_events')


def _ref(name, target, **kwargs):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), **kwargs)


def _id():
    return sa.Column('id', sa.String(36), primary_key=True)


def _org():
    return _ref('organization_id', 'organizations.id', nullable=False)


def _tables() -> None:
    op.create_table(
        'access_roles', _id(), _org(),
        sa.Column('key', sa.String(32), nullable=False), sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.String(300)), sa.Column('base_role', sa.String(32), nullable=False),
        sa.Column('defaults_from', sa.String(32), nullable=False), sa.Column('business_model', sa.String(16)),
        sa.Column('is_active', sa.Boolean(), nullable=False), _ref('created_by_user_id', 'users.id'),
        sa.Column('created_at', T, nullable=False), sa.Column('updated_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'key', name='uq_access_roles_key'))
    op.create_table(
        'user_permissions', _id(), _org(), _ref('user_id', 'users.id', nullable=False),
        sa.Column('permission', sa.String(64), nullable=False), sa.Column('allowed', sa.Boolean(), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False), _ref('created_by_user_id', 'users.id'),
        sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('organization_id', 'user_id', 'permission', name='uq_user_permissions'))
    op.create_table(
        'data_scopes', _id(), _org(), sa.Column('subject_type', sa.String(8), nullable=False),
        sa.Column('subject_id', sa.String(36), nullable=False), sa.Column('resource', sa.String(32), nullable=False),
        sa.Column('action', sa.String(16), nullable=False), sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('branch_ids', sa.Text()),
        sa.UniqueConstraint('organization_id', 'subject_type', 'subject_id', 'resource', 'action', name='uq_data_scopes'),
        sa.CheckConstraint("subject_type IN ('role', 'user')", name='ck_data_scopes_subject'))
    op.create_table(
        'membership_branches', _ref('membership_id', 'memberships.id', primary_key=True),
        _ref('branch_id', 'branches.id', primary_key=True))
    op.create_table(
        'staff_teams', _id(), _org(), _ref('branch_id', 'branches.id', nullable=False),
        sa.Column('name', sa.String(100), nullable=False), _ref('lead_employee_id', 'employees.id'),
        sa.Column('is_active', sa.Boolean(), nullable=False), sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('branch_id', 'name', name='uq_staff_teams_name'))
    op.create_index('ix_staff_teams_lead', 'staff_teams', ['lead_employee_id'])
    op.create_table(
        'staff_team_members', _ref('team_id', 'staff_teams.id', primary_key=True),
        _ref('employee_id', 'employees.id', primary_key=True))
    op.create_table(
        'permission_changes', _id(), sa.Column('organization_id', sa.String(36), nullable=False),
        sa.Column('at', T, nullable=False), sa.Column('actor_user_id', sa.String(36)),
        sa.Column('actor_name', sa.String(200)), sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('role', sa.String(32)), sa.Column('role_name', sa.String(100)), sa.Column('user_id', sa.String(36)),
        sa.Column('user_name', sa.String(200)), sa.Column('target', sa.String(64), nullable=False),
        sa.Column('label', sa.String(300), nullable=False), sa.Column('before', sa.String(300)),
        sa.Column('after', sa.String(300)), sa.Column('reason', sa.String(500)),
        sa.Column('status', sa.String(16), nullable=False))
    op.create_index('ix_permission_changes_org', 'permission_changes', ['organization_id', 'at'])


def _leave() -> None:
    # Two steps on purpose: SQLite rebuilds the table (nothing points at it yet), PostgreSQL alters it.
    with op.batch_alter_table('leave_requests') as batch:
        batch.drop_constraint('ck_leave_requests_status', type_='check')
        batch.alter_column('days', existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=False)
        batch.add_column(sa.Column('day_part', sa.String(2)))
        batch.add_column(sa.Column('edited_by_user_id', sa.String(36)))
        batch.add_column(sa.Column('updated_at', T))
        batch.create_check_constraint('ck_leave_requests_status', NEW_STATUSES)
    op.create_table(
        'leave_events', _id(), _ref('request_id', 'leave_requests.id', nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False), sa.Column('action', sa.String(16), nullable=False),
        _ref('user_id', 'users.id'), sa.Column('actor_name', sa.String(200)), sa.Column('changes_json', sa.Text()),
        sa.Column('note', sa.Text()), sa.Column('created_at', T, nullable=False),
        sa.UniqueConstraint('request_id', 'seq', name='uq_leave_events_seq'))
    op.create_table(
        'leave_files', _id(), _ref('request_id', 'leave_requests.id', nullable=False),
        sa.Column('filename', sa.String(200), nullable=False), sa.Column('content_type', sa.String(100), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False), sa.Column('storage_key', sa.String(200), nullable=False),
        _ref('uploaded_by_user_id', 'users.id'), sa.Column('uploaded_at', T, nullable=False))
    op.create_index('ix_leave_files_request', 'leave_files', ['request_id'])
    op.create_table(
        'leave_policies', _ref('organization_id', 'organizations.id', primary_key=True),
        sa.Column('independent_approval', sa.Boolean(), nullable=False), _ref('updated_by_user_id', 'users.id'),
        sa.Column('updated_at', T, nullable=False))


def _copy_choices(conn) -> None:
    table = sa.table('role_permissions', *(sa.column(c) for c in ('id', 'organization_id', 'role', 'permission', 'allowed')))
    scopes = sa.table('data_scopes', *(sa.column(c) for c in (
        'id', 'organization_id', 'subject_type', 'subject_id', 'resource', 'action', 'scope', 'branch_ids')))
    rows = conn.execute(sa.text('SELECT organization_id, role, permission, allowed FROM role_permissions')).all()
    have = {(o, r, p) for o, r, p, _ in rows}
    placed = set()
    # An owner who opened every customer of the branch to a role meant that more than the one about money.
    for org, role, key, allowed in sorted(rows, key=lambda r: r[2] == 'customers.money'):
        for new_role in ROLES.get(role, (role,)):
            for new_key in SPLIT.get(key, (key,)):
                if (org, new_role, new_key) not in have:
                    have.add((org, new_role, new_key))
                    conn.execute(table.insert().values(id=str(uuid4()), organization_id=org, role=new_role,
                                                       permission=new_key, allowed=bool(allowed)))
            for resource, granted, withdrawn in SPLIT_SCOPES.get(key, ()):
                if (org, new_role, resource) not in placed:
                    placed.add((org, new_role, resource))
                    conn.execute(scopes.insert().values(
                        id=str(uuid4()), organization_id=org, subject_type='role', subject_id=new_role, resource=resource,
                        action='', scope=granted if allowed else withdrawn, branch_ids=None))


def _teams(conn) -> None:
    now = datetime.now(UTC)
    teams = sa.table('staff_teams', *(sa.column(c) for c in ('id', 'organization_id', 'branch_id', 'name', 'lead_employee_id',
                                                             'is_active')), sa.column('created_at', T))
    members = sa.table('staff_team_members', sa.column('team_id'), sa.column('employee_id'))
    leads: dict[tuple, list[str]] = {}
    for org, user, category in conn.execute(sa.text(
            'SELECT organization_id, user_id, category FROM category_leads ORDER BY category')).all():
        leads.setdefault((org, user), []).append(category)
    names = set()
    for (org, user), categories in leads.items():
        lead = conn.execute(sa.text(
            "SELECT id, branch_id, full_name FROM employees WHERE organization_id = :o AND user_id = :u "
            "AND department = 'technician'"), {'o': org, 'u': user}).first()
        if lead is None:
            continue
        name = 'Nhóm ' + ', '.join(CATEGORY_LABELS.get(c, c) for c in categories)
        if (lead.branch_id, name) in names:
            name = f'{name} ({lead.full_name})'[:100]
        names.add((lead.branch_id, name))
        team = str(uuid4())
        conn.execute(teams.insert().values(id=team, organization_id=org, branch_id=lead.branch_id, name=name,
                                           lead_employee_id=lead.id, is_active=True, created_at=now))
        found = conn.execute(sa.text(
            "SELECT DISTINCT e.id FROM employees e JOIN employee_skills k ON k.employee_id = e.id "
            "JOIN services s ON s.id = k.service_id WHERE e.branch_id = :b AND e.department = 'technician' "
            "AND e.is_active AND s.category IN :c").bindparams(sa.bindparam('c', expanding=True)),
            {'b': lead.branch_id, 'c': categories}).all()
        for employee in {r[0] for r in found} | {lead.id}:
            conn.execute(members.insert().values(team_id=team, employee_id=employee))


def _guard(conn, on: bool) -> None:
    """The logs refuse to be changed in the database too."""
    for table in APPEND_ONLY:
        if conn.dialect.name == 'sqlite':
            for verb in ('UPDATE', 'DELETE'):
                name = f'{table}_no_{verb.lower()}'
                conn.execute(sa.text(
                    f"CREATE TRIGGER {name} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT, 'append only'); END"
                    if on else f'DROP TRIGGER IF EXISTS {name}'))
        elif conn.dialect.name == 'postgresql':
            if on:
                conn.execute(sa.text(
                    f"CREATE FUNCTION {table}_append_only() RETURNS trigger AS $$ BEGIN "
                    f"RAISE EXCEPTION 'append only'; END $$ LANGUAGE plpgsql"))
                conn.execute(sa.text(f'CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} '
                                     f'FOR EACH ROW EXECUTE FUNCTION {table}_append_only()'))
            else:
                conn.execute(sa.text(f'DROP TRIGGER IF EXISTS {table}_append_only ON {table}'))
                conn.execute(sa.text(f'DROP FUNCTION IF EXISTS {table}_append_only()'))


COLUMNS = {
    'memberships': [sa.Column('org_scope', sa.String(16), nullable=False, server_default='branches'),
                    sa.Column('scope_ref', sa.String(200)), sa.Column('access_role', sa.String(32))],
    'treatment_plan_items': [sa.Column('work_note', sa.Text()), sa.Column('result_note', sa.Text()),
                             sa.Column('started_at', T)],
    'bookings': [sa.Column('work_note', sa.Text()), sa.Column('result_note', sa.Text())],
    'customer_activities': [sa.Column('edited_at', T)],
}


def upgrade() -> None:
    conn = op.get_bind()
    for table, columns in COLUMNS.items():
        for column in columns:
            op.add_column(table, column._copy())
    _tables()
    _leave()
    conn.execute(sa.text("UPDATE memberships SET org_scope = 'all' WHERE branch_id IS NULL"))
    _copy_choices(conn)
    _teams(conn)
    _guard(conn, True)


def downgrade() -> None:
    conn = op.get_bind()
    _guard(conn, False)
    keys = sa.bindparam('k', expanding=True)
    conn.execute(sa.text('DELETE FROM role_permissions WHERE permission NOT IN :k').bindparams(keys), {'k': list(OLD_KEYS)})
    conn.execute(sa.text("DELETE FROM role_permissions WHERE role IN ('manager_spa', 'manager_dental', 'team_lead')"))
    conn.execute(sa.text("DELETE FROM role_permissions WHERE role IN (SELECT key FROM access_roles)"))
    for table in ('leave_policies', 'leave_files', 'leave_events', 'permission_changes', 'staff_team_members', 'staff_teams',
                  'membership_branches', 'data_scopes', 'user_permissions', 'access_roles'):
        op.drop_table(table)
    conn.execute(sa.text("UPDATE leave_requests SET status = 'cancelled' WHERE status = 'draft'"))
    conn.execute(sa.text("UPDATE leave_requests SET status = 'pending' WHERE status = 'returned'"))
    conn.execute(sa.text('UPDATE leave_requests SET days = 1 WHERE days < 1'))
    with op.batch_alter_table('leave_requests') as batch:
        batch.drop_constraint('ck_leave_requests_status', type_='check')
        batch.alter_column('days', existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=False)
        for name in ('day_part', 'edited_by_user_id', 'updated_at'):
            batch.drop_column(name)
        batch.create_check_constraint('ck_leave_requests_status', OLD_STATUSES)
    for table, columns in COLUMNS.items():
        for column in columns:
            op.drop_column(table, column.name)
