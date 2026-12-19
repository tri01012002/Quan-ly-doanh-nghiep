"""Quotes: versions sent to the customer (treatment_plan_versions), sent / valid-until / accepted version on
treatment_plans. Refunds that need approval (refund_requests).

treatment_plans is referenced by payments and items, so its new columns are plain ALTER TABLE without a
database foreign key (as in 0009 and 0014); the application checks sent_by_user_id. Quotes already
accepted get a version 1 copy of their lines, so every accepted quote has the version it was agreed on.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-18 21:00:00

"""
import json
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('treatment_plans', sa.Column('version', sa.Integer(), server_default='1', nullable=False))
    op.add_column('treatment_plans', sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('treatment_plans', sa.Column('sent_by_user_id', sa.String(length=36), nullable=True))
    op.add_column('treatment_plans', sa.Column('valid_until', sa.Date(), nullable=True))
    op.add_column('treatment_plans', sa.Column('accepted_version', sa.Integer(), nullable=True))

    op.create_table(
        'treatment_plan_versions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('plan_id', sa.String(length=36), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=16), nullable=False),
        sa.Column('total_vnd', sa.BigInteger(), nullable=False),
        sa.Column('valid_until', sa.Date(), nullable=True),
        sa.Column('snapshot', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by_user_id', sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['plan_id'], ['treatment_plans.id']),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('plan_id', 'version', name='uq_treatment_plan_versions'),
    )
    op.create_table(
        'refund_requests',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organization_id', sa.String(length=36), nullable=False),
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.Column('customer_id', sa.String(length=36), nullable=False),
        sa.Column('plan_id', sa.String(length=36), nullable=True),
        sa.Column('method', sa.String(length=16), nullable=False),
        sa.Column('amount_vnd', sa.BigInteger(), nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('reference', sa.String(length=100), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('requested_by_user_id', sa.String(length=36), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decided_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('decision_note', sa.String(length=500), nullable=True),
        sa.Column('payment_id', sa.String(length=36), nullable=True),
        sa.CheckConstraint('amount_vnd > 0', name='ck_refund_requests_amount'),
        sa.CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name='ck_refund_requests_status'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['branch_id'], ['branches.id']),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id']),
        sa.ForeignKeyConstraint(['plan_id'], ['treatment_plans.id']),
        sa.ForeignKeyConstraint(['requested_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['decided_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['payment_id'], ['payments.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_refund_requests_branch', 'refund_requests', ['branch_id', 'status'])
    op.create_index('ix_refund_requests_customer', 'refund_requests', ['customer_id'])

    # Accepted quotes get the copy they were agreed on.
    bind = op.get_bind()
    plans = bind.execute(sa.text(
        "SELECT id, organization_id, title, accepted_at, created_by_user_id FROM treatment_plans "
        "WHERE status IN ('accepted','completed') AND accepted_at IS NOT NULL")).all()
    for plan_id, org_id, title, accepted_at, user_id in plans:
        rows = bind.execute(sa.text(
            "SELECT i.service_id, s.name, i.description, i.tooth, i.quantity, i.unit_price_vnd, i.discount_vnd "
            "FROM treatment_plan_items i JOIN services s ON s.id = i.service_id "
            "WHERE i.plan_id = :p ORDER BY i.sort_order"), {"p": plan_id}).all()
        lines = [{"service_id": r[0], "service_name": r[1], "description": r[2], "tooth": r[3], "quantity": r[4],
                  "unit_price_vnd": r[5], "discount_vnd": r[6], "amount_vnd": r[5] * r[4] - r[6]} for r in rows]
        total = sum(line["amount_vnd"] for line in lines)
        bind.execute(sa.text(
            "INSERT INTO treatment_plan_versions (id, organization_id, plan_id, version, reason, total_vnd, snapshot, "
            "created_at, created_by_user_id) VALUES (:id, :org, :plan, 1, 'accepted', :total, :snap, :at, :user)"),
            {"id": str(uuid.uuid4()), "org": org_id, "plan": plan_id, "total": total,
             "snap": json.dumps({"title": title, "lines": lines, "total_vnd": total}, ensure_ascii=False),
             "at": accepted_at, "user": user_id})
        bind.execute(sa.text("UPDATE treatment_plans SET accepted_version = 1 WHERE id = :p"), {"p": plan_id})


def downgrade() -> None:
    op.drop_index('ix_refund_requests_customer', table_name='refund_requests')
    op.drop_index('ix_refund_requests_branch', table_name='refund_requests')
    op.drop_table('refund_requests')
    op.drop_table('treatment_plan_versions')
    for column in ('accepted_version', 'valid_until', 'sent_by_user_id', 'sent_at', 'version'):
        op.drop_column('treatment_plans', column)
