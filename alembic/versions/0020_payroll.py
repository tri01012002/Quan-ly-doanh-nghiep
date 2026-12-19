"""Monthly payroll: pay terms, payroll settings, bonuses / deductions, closed months and payslips.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

PAY_TYPES = ("monthly", "hourly", "none")
TAX_MODES = ("progressive", "flat10", "none")
ADJUSTMENT_KINDS = ("bonus", "allowance", "deduction", "advance")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.create_table(
        "payroll_settings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False, unique=True),
        sa.Column("standard_workdays", sa.Integer, nullable=False),
        sa.Column("hours_per_day", sa.Integer, nullable=False),
        sa.Column("insurance_cap_vnd", sa.BigInteger, nullable=False),
        sa.Column("unemployment_cap_vnd", sa.BigInteger, nullable=False),
        sa.Column("personal_deduction_vnd", sa.BigInteger, nullable=False),
        sa.Column("dependent_deduction_vnd", sa.BigInteger, nullable=False),
        sa.Column("flat_tax_threshold_vnd", sa.BigInteger, nullable=False),
        sa.Column("holidays_json", sa.Text, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "employee_pay",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False,
                  unique=True),
        sa.Column("pay_type", sa.String(16), nullable=False),
        sa.Column("base_salary_vnd", sa.BigInteger, nullable=False),
        sa.Column("hourly_rate_vnd", sa.BigInteger, nullable=False),
        sa.Column("allowance_vnd", sa.BigInteger, nullable=False),
        sa.Column("insurance_salary_vnd", sa.BigInteger, nullable=False),
        sa.Column("tax_mode", sa.String(16), nullable=False),
        sa.Column("dependents", sa.Integer, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("pay_type", PAY_TYPES), name="ck_employee_pay_type"),
        sa.CheckConstraint(_in("tax_mode", TAX_MODES), name="ck_employee_pay_tax"),
        sa.CheckConstraint("base_salary_vnd >= 0 AND hourly_rate_vnd >= 0 AND allowance_vnd >= 0 "
                           "AND insurance_salary_vnd >= 0 AND dependents >= 0", name="ck_employee_pay_amounts"),
    )
    op.create_table(
        "payroll_adjustments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount_vnd", sa.BigInteger, nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("kind", ADJUSTMENT_KINDS), name="ck_payroll_adjustments_kind"),
        sa.CheckConstraint("amount_vnd > 0", name="ck_payroll_adjustments_amount"),
    )
    op.create_index("ix_payroll_adjustments_month", "payroll_adjustments", ["branch_id", "month"])
    op.create_table(
        "payroll_periods",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("total_net_vnd", sa.BigInteger, nullable=False),
        sa.Column("total_cost_vnd", sa.BigInteger, nullable=False),
        sa.Column("closed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expense_id", sa.String(36), nullable=True),
        sa.UniqueConstraint("branch_id", "month", name="uq_payroll_periods_month"),
    )
    op.create_table(
        "payroll_slips",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("period_id", sa.String(36), sa.ForeignKey("payroll_periods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("net_vnd", sa.BigInteger, nullable=False),
        sa.Column("data_json", sa.Text, nullable=False),
        sa.UniqueConstraint("period_id", "employee_id", name="uq_payroll_slips_employee"),
    )
    op.create_index("ix_payroll_slips_employee", "payroll_slips", ["employee_id"])


def downgrade() -> None:
    op.drop_index("ix_payroll_slips_employee", table_name="payroll_slips")
    op.drop_table("payroll_slips")
    op.drop_table("payroll_periods")
    op.drop_index("ix_payroll_adjustments_month", table_name="payroll_adjustments")
    op.drop_table("payroll_adjustments")
    op.drop_table("employee_pay")
    op.drop_table("payroll_settings")
