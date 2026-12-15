"""Commission: rates, and months frozen once closed."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# performer: did the service (doctor, technician); assistant: helped them (booking.assistant_employee_id);
# seller: customer care or collaborator who brought / looked after the customer (booking.sales_employee_id)
COMMISSION_ROLES = ("performer", "assistant", "seller")
RULE_KINDS = ("percent", "fixed")
# Most specific first: a rate for this employee on this service beats one for the employee on any
# service, which beats the service's rate for everyone, which beats the spa-wide default.
RULE_SCOPES = ("employee_service", "employee", "service", "default")


class CommissionRule(Base):
    """One rate: a percentage of the amount charged, or a fixed amount per service done or sold."""

    __tablename__ = "commission_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    service_id: Mapped[str | None] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    # The employee's branch for employee rates (who may see and change them); None for shared rates.
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    # "role:service_id|*:employee_id|*": one rate per scope (NULLs would defeat a plain unique key).
    scope_key: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # Percent in basis points (1050 = 10.5%), for kind "percent".
    rate_bp: Mapped[int | None] = mapped_column(Integer)
    # For kind "fixed".
    amount_vnd: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "scope_key", name="uq_commission_rules_scope"),
        CheckConstraint("role IN ('performer', 'assistant', 'seller')", name="ck_commission_rules_role"),
        CheckConstraint(
            "(kind = 'percent' AND rate_bp BETWEEN 0 AND 10000 AND amount_vnd IS NULL)"
            " OR (kind = 'fixed' AND amount_vnd >= 0 AND rate_bp IS NULL)",
            name="ck_commission_rules_value",
        ),
    )


class CommissionPeriod(Base):
    """A closed month for one branch: its commission lines are frozen and no longer follow rate changes."""

    __tablename__ = "commission_periods"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)  # "2027-01", in the branch's time zone
    total_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    closed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("branch_id", "month", name="uq_commission_periods_month"),)


class CommissionLine(Base):
    """What one employee earned on one booking in a closed month, with the rate used."""

    __tablename__ = "commission_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    period_id: Mapped[str] = mapped_column(ForeignKey("commission_periods.id", ondelete="CASCADE"), nullable=False)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    base_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rule_scope: Mapped[str | None] = mapped_column(String(16))  # None: no rate applied
    kind: Mapped[str | None] = mapped_column(String(16))
    rate_bp: Mapped[int | None] = mapped_column(Integer)
    amount_vnd: Mapped[int | None] = mapped_column(BigInteger)
    commission_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (Index("ix_commission_lines_period_employee", "period_id", "employee_id"),)
