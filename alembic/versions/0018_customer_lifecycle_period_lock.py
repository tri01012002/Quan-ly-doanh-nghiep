"""Customer codes, hidden and merged customers, merge requests; closed accounting periods.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-19 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('customers') as batch:
        batch.add_column(sa.Column('code', sa.String(length=16), nullable=True))
        batch.add_column(sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column('deleted_by_user_id', sa.String(length=36), nullable=True))
        batch.add_column(sa.Column('delete_reason', sa.String(length=500), nullable=True))
        batch.add_column(sa.Column('merged_into_id', sa.String(length=36), nullable=True))
    # Existing customers get their codes in the order they were created, per spa.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, organization_id FROM customers ORDER BY created_at, id")).fetchall()
    counters: dict[str, int] = {}
    for customer_id, org_id in rows:
        counters[org_id] = counters.get(org_id, 0) + 1
        conn.execute(sa.text("UPDATE customers SET code = :code WHERE id = :id"),
                     {"code": f"KH{counters[org_id]:06d}", "id": customer_id})
    for org_id, last in counters.items():
        conn.execute(sa.text(
            "INSERT INTO document_counters (organization_id, doc_type, year, last_number) "
            "VALUES (:org, 'KH', 0, :n)"), {"org": org_id, "n": last})
    op.create_index('uq_customers_org_code', 'customers', ['organization_id', 'code'], unique=True)

    op.create_table(
        'customer_merge_requests',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('keep_id', sa.String(length=36), nullable=False),
        sa.Column('merge_id', sa.String(length=36), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('requested_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('decided_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_note', sa.String(length=500), nullable=True),
        sa.Column('moved_json', sa.Text(), nullable=True),
        sa.Column('snapshot_json', sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name='ck_customer_merge_status'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['keep_id'], ['customers.id']),
        sa.ForeignKeyConstraint(['merge_id'], ['customers.id']),
        sa.ForeignKeyConstraint(['requested_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['decided_by_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_customer_merge_org_status', 'customer_merge_requests', ['organization_id', 'status'])

    op.add_column('organizations', sa.Column('books_locked_through', sa.Date(), nullable=True))
    op.create_table(
        'period_lock_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('action', sa.String(length=8), nullable=False),
        sa.Column('locked_through_before', sa.Date(), nullable=True),
        sa.Column('locked_through_after', sa.Date(), nullable=True),
        sa.Column('reason', sa.String(length=500), nullable=True),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_period_lock_events_org', 'period_lock_events', ['organization_id', 'created_at'])


def downgrade() -> None:
    sqlite = op.get_bind().dialect.name == 'sqlite'
    if sqlite:
        # Rebuilding organizations / customers (batch mode) would trip the many tables that point at them.
        op.execute('PRAGMA foreign_keys=OFF')
    op.drop_index('ix_period_lock_events_org', table_name='period_lock_events')
    op.drop_table('period_lock_events')
    with op.batch_alter_table('organizations') as batch:
        batch.drop_column('books_locked_through')
    op.drop_index('ix_customer_merge_org_status', table_name='customer_merge_requests')
    op.drop_table('customer_merge_requests')
    op.execute("DELETE FROM document_counters WHERE doc_type = 'KH'")
    op.drop_index('uq_customers_org_code', table_name='customers')
    with op.batch_alter_table('customers') as batch:
        batch.drop_column('merged_into_id')
        batch.drop_column('delete_reason')
        batch.drop_column('deleted_by_user_id')
        batch.drop_column('deleted_at')
        batch.drop_column('code')
    if sqlite:
        op.execute('PRAGMA foreign_keys=ON')
