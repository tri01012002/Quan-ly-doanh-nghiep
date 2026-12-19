"""Monthly payroll: pay terms per employee, spa-wide insurance / tax amounts, bonuses and deductions, closed months.

Pay terms live apart from ``employees`` on purpose: many roles read employee records (the calendar,
skills, leave), only the owner and the accountant may see what anyone earns.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# monthly: base salary for a full month of standard workdays, paid by days worked + paid days off.
# hourly: rate x hours actually worked (from check-in / check-out), paid days off at hours_per_day.
# none: no salary (collaborators): only commission and bonuses.
PAY_TYPES = ("monthly", "hourly", "none")
# progressive: resident on a labour contract of 3 months or more (5-bracket table, family deductions).
# flat10: casual work / contract under 3 months: 10% withheld when a month's pay reaches the threshold.
# none: no tax withheld (the employee gave a commitment form 08/CK-TNCN, or the accountant handles it).
TAX_MODES = ("progressive", "flat10", "none")
# bonus / allowance: added to taxable pay. deduction (damage compensation, art. 129) / advance: taken from net pay.
ADJUSTMENT_KINDS = ("bonus", "allowance", "deduction", "advance")


class PayrollSetting(Base):
    """The amounts set by law that change every year or two, so the accountant can update them without a release."""

    __tablename__ = "payroll_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True)
    standard_workdays: Mapped[int] = mapped_column(Integer, nullable=False, default=26)
    hours_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    # 20 x mức lương cơ sở (2,530,000 from 1/7/2026).
    insurance_cap_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=50_600_000)
    # 20 x regional minimum wage (region I 5,310,000 from 1/1/2026).
    unemployment_cap_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=106_200_000)
    personal_deduction_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=15_500_000)
    dependent_deduction_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=6_200_000)
    flat_tax_threshold_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=2_000_000)
    # Public holidays (paid, art. 112), JSON list of "YYYY-MM-DD".
    holidays_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class EmployeePay(Base):
    __tablename__ = "employee_pay"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, unique=True)
    pay_type: Mapped[str] = mapped_column(String(16), nullable=False, default="monthly")
    base_salary_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    hourly_rate_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # Fixed monthly allowances (meals, phone, travel...), paid in full for any month with work or paid days.
    allowance_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # Salary declared for social insurance; 0 = not insured here (casual work, collaborator).
    insurance_salary_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="progressive")
    dependents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("pay_type IN (" + ", ".join(f"'{t}'" for t in PAY_TYPES) + ")", name="ck_employee_pay_type"),
        CheckConstraint("tax_mode IN (" + ", ".join(f"'{t}'" for t in TAX_MODES) + ")", name="ck_employee_pay_tax"),
        CheckConstraint("base_salary_vnd >= 0 AND hourly_rate_vnd >= 0 AND allowance_vnd >= 0 "
                        "AND insurance_salary_vnd >= 0 AND dependents >= 0", name="ck_employee_pay_amounts"),
    )


class PayrollAdjustment(Base):
    """A one-off line on one month's payslip: a bonus, an extra allowance, a deduction or an advance already paid."""

    __tablename__ = "payroll_adjustments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("kind IN (" + ", ".join(f"'{t}'" for t in ADJUSTMENT_KINDS) + ")",
                        name="ck_payroll_adjustments_kind"),
        CheckConstraint("amount_vnd > 0", name="ck_payroll_adjustments_amount"),
        Index("ix_payroll_adjustments_month", "branch_id", "month"),
    )


class PayrollPeriod(Base):
    """A closed month: its payslips are frozen in ``payroll_slips``."""

    __tablename__ = "payroll_periods"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    total_net_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    closed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    # The salary expense recorded for this month (no DB foreign key: expenses are voided, never deleted).
    expense_id: Mapped[str | None] = mapped_column(String(36))

    __table_args__ = (UniqueConstraint("branch_id", "month", name="uq_payroll_periods_month"),)


class PayrollSlip(Base):
    __tablename__ = "payroll_slips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    period_id: Mapped[str] = mapped_column(ForeignKey("payroll_periods.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    net_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # The whole payslip as computed when the month was closed.
    data_json: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint("period_id", "employee_id", name="uq_payroll_slips_employee"),
        Index("ix_payroll_slips_employee", "employee_id"),
    )
