"""CRM: lead status, value tier, interest, assigned staff, home branch and follow-up date on customers;
care history (customer_activities); owner-editable role permissions; the "assistant" (phụ tá) role.

Columns on customers are added with plain ALTER TABLE (customers is referenced by many tables, a batch
rebuild would drop and recreate it). As in 0009, the new reference columns carry no database foreign key
on existing tables; the application checks them. memberships is rebuilt (nothing references it) to widen
the role check.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-18 13:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0025'
down_revision: Union[str, Sequence[str], None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ROLES = "'owner', 'manager', 'receptionist', 'telesale', 'technician', 'doctor', 'marketing', 'accountant'"
NEW_ROLES = OLD_ROLES + ", 'assistant'"


def upgrade() -> None:
    op.add_column('customers', sa.Column('lead_status', sa.String(length=16), server_default='new', nullable=False))
    op.add_column('customers', sa.Column('tier', sa.String(length=16), server_default='normal', nullable=False))
    op.add_column('customers', sa.Column('branch_id', sa.String(length=36), nullable=True))
    op.add_column('customers', sa.Column('next_follow_up_on', sa.Date(), nullable=True))
    op.add_column('customers', sa.Column('last_activity_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_customers_org_status', 'customers', ['organization_id', 'lead_status'])
    op.create_index('ix_customers_assigned', 'customers', ['assigned_user_id'])
    # Customers who already came are customers, not new leads.
    op.execute(
        "UPDATE customers SET lead_status = 'customer' WHERE id IN "
        "(SELECT customer_id FROM bookings WHERE status = 'completed')"
    )
    # Home branch: where they first booked, else the branch of their first chat.
    op.execute(
        "UPDATE customers SET branch_id = (SELECT b.branch_id FROM bookings b WHERE b.customer_id = customers.id "
        "ORDER BY b.created_at LIMIT 1) WHERE branch_id IS NULL"
    )
    op.execute(
        "UPDATE customers SET branch_id = (SELECT c.branch_id FROM conversations c WHERE c.customer_id = customers.id "
        "ORDER BY c.created_at LIMIT 1) WHERE branch_id IS NULL"
    )
    op.execute(
        "UPDATE customers SET lead_status = 'booked' WHERE lead_status = 'new' AND id IN "
        "(SELECT customer_id FROM bookings WHERE status IN ('held', 'confirmed', 'checked_in'))"
    )
    # Customer 360 (0023) already keeps a stage: start from it, so the two names of the funnel agree.
    op.execute(
        "UPDATE customers SET lead_status = CASE lead_stage WHEN 'consulting' THEN 'follow_up' "
        "WHEN 'lost' THEN 'declined' ELSE lead_stage END"
    )

    op.create_table('customer_activities',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('customer_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=True),
    sa.Column('actor_name', sa.String(length=200), nullable=True),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_customer_activities_customer', 'customer_activities', ['customer_id', 'created_at'])
    # Notes typed before this version become the first history entry, so nothing disappears.
    op.execute(
        "INSERT INTO customer_activities (id, organization_id, customer_id, user_id, actor_name, kind, body, created_at) "
        "SELECT id, organization_id, id, NULL, NULL, 'note', notes, created_at FROM customers "
        "WHERE notes IS NOT NULL AND notes <> ''"
    )

    op.create_table('role_permissions',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('organization_id', sa.String(length=36), nullable=False),
    sa.Column('role', sa.String(length=32), nullable=False),
    sa.Column('permission', sa.String(length=64), nullable=False),
    sa.Column('allowed', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'role', 'permission', name='uq_role_permissions')
    )

    with op.batch_alter_table('memberships', schema=None) as batch_op:
        batch_op.drop_constraint('ck_memberships_role', type_='check')
        batch_op.create_check_constraint('ck_memberships_role', f"role IN ({NEW_ROLES})")


def downgrade() -> None:
    op.execute("UPDATE memberships SET role = 'technician' WHERE role = 'assistant'")
    with op.batch_alter_table('memberships', schema=None) as batch_op:
        batch_op.drop_constraint('ck_memberships_role', type_='check')
        batch_op.create_check_constraint('ck_memberships_role', f"role IN ({OLD_ROLES})")
    op.drop_table('role_permissions')
    op.drop_index('ix_customer_activities_customer', table_name='customer_activities')
    op.drop_table('customer_activities')
    op.drop_index('ix_customers_assigned', table_name='customers')
    op.drop_index('ix_customers_org_status', table_name='customers')
    for column in ('last_activity_at', 'next_follow_up_on', 'branch_id', 'tier',
                   'lead_status'):
        op.drop_column('customers', column)  # plain ALTER (SQLite 3.35+), no table rebuild
