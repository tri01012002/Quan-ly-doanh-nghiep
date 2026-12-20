"""Commission: rates, and months frozen once closed."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# Who earns on a service (Excel "Nghiệp vụ kế toán", sheet Quy tắc hoa hồng):
# performer: did the service (doctor, technician); assistant: helped them; seller: consulted / sold it (tư vấn,
# booking.sales_employee_id); referrer: the staff member who brought the customer (giới thiệu); collaborator:
# the CTV whose code is on the customer. Several people may share one role (BookingStaff.share_bp), and one person
# may hold several roles, each paid by that role's rate.
COMMISSION_ROLES = ("performer", "assistant", "seller", "referrer", "collaborator")
ROLE_LABELS = {"performer": "Thực hiện", "assistant": "Phụ tá", "seller": "Tư vấn", "referrer": "Giới thiệu",
               "collaborator": "CTV"}
ROLES_SQL = "(" + ", ".join(f"'{r}'" for r in COMMISSION_ROLES) + ")"
# A rate applies from this day on; rates without a day (before policies had dates) apply from always.
ALWAYS = date(2000, 1, 1)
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
    # The policy applies to services done from this day (in the branch's time zone); an older version of the
    # same scope keeps applying before it.
    effective_from: Mapped[date] = mapped_column(Date, nullable=False, default=ALWAYS)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "scope_key", "effective_from", name="uq_commission_rules_scope"),
        CheckConstraint("role IN " + ROLES_SQL, name="ck_commission_rules_role"),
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
    # This person's part of the role when several share it (10000 = all of it).
    share_bp: Mapped[int] = mapped_column(Integer, nullable=False, default=10000)
    # Set on an adjustment for money given back later: the refund receipt (base and commission negative).
    refund_payment_id: Mapped[str | None] = mapped_column(ForeignKey("payments.id"))

    __table_args__ = (Index("ix_commission_lines_period_employee", "period_id", "employee_id"),)


class BookingStaff(Base):
    """Who took part in a service, in which role and for which part (Excel KT-004…KT-008).

    When a booking has rows for a role they replace its single fields for that role (employee_id for the
    performer, assistant_employee_id, sales_employee_id, the customer's CTV)."""

    __tablename__ = "booking_staff"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    share_bp: Mapped[int] = mapped_column(Integer, nullable=False)  # the parts of one role add up to 10000
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("booking_id", "role", "employee_id", name="uq_booking_staff"),
        CheckConstraint("role IN " + ROLES_SQL, name="ck_booking_staff_role"),
        CheckConstraint("share_bp BETWEEN 1 AND 10000", name="ck_booking_staff_share"),
        Index("ix_booking_staff_booking", "booking_id"),
        Index("ix_booking_staff_employee", "employee_id"),
    )
