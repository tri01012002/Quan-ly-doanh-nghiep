"""Commission: rates, and months frozen once closed."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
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
# percent: of the base; fixed: an amount per service; tiered: a percent of the base that depends on the person's
# total base in the month (e.g. the referrer: under 100 million 2.5%, from 100 million 4% ...), the reached tier's
# percent applying to the whole month.
RULE_KINDS = ("percent", "fixed", "tiered")
KIND_LABELS = {"percent": "%", "fixed": "số tiền cố định", "tiered": "bậc thang theo tổng doanh thu tháng"}
# What the percent is of: the revenue of the service, or the revenue less its cost (materials used and lab work).
RULE_BASES = ("revenue", "margin")
BASE_LABELS = {"revenue": "doanh thu", "margin": "doanh thu − chi phí"}
# A rate may apply only to staff on probation (thử việc) or only to official staff (chính thức), on the day of
# the service (Employee.probation_until).
STAFF_STATUSES = ("probation", "official")
STATUS_LABELS = {"probation": "Thử việc", "official": "Chính thức"}
# Most specific first: a rate for this employee on this service beats one for the employee on any
# service, then the service's rate for everyone, then its commission group's, then the spa-wide default.
RULE_SCOPES = ("employee_service", "employee", "service", "group", "default")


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
    # A commission group of services (Service.commission_group) instead of one service.
    service_group: Mapped[str | None] = mapped_column(String(64))
    # Only staff on probation / only official staff on the service day; None: everyone.
    staff_status: Mapped[str | None] = mapped_column(String(16))
    # Only staff of one job title (Employee.department: doctor, technician, assistant ...); None: every title.
    department: Mapped[str | None] = mapped_column(String(32))
    # "role:service_id|g=group|*:employee_id|*[:status][:t=department]": one rate per scope (NULLs would defeat a
    # plain unique key).
    scope_key: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # Percent in basis points (1050 = 10.5%), for kind "percent".
    rate_bp: Mapped[int | None] = mapped_column(Integer)
    # For kind "fixed".
    amount_vnd: Mapped[int | None] = mapped_column(BigInteger)
    # For kind "tiered": JSON [[from_vnd, rate_bp], ...], ascending, the first from 0.
    tiers: Mapped[str | None] = mapped_column(Text)
    # What the percent is of: "revenue" or "margin" (revenue less materials and lab cost, never below 0).
    base: Mapped[str] = mapped_column(String(16), nullable=False, default="revenue", server_default="revenue")
    # The policy applies to services done from this day (in the branch's time zone); an older version of the
    # same scope keeps applying before it.
    effective_from: Mapped[date] = mapped_column(Date, nullable=False, default=ALWAYS)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "scope_key", "effective_from", name="uq_commission_rules_scope"),
        CheckConstraint("role IN " + ROLES_SQL, name="ck_commission_rules_role"),
        CheckConstraint(
            "(kind = 'percent' AND rate_bp BETWEEN 0 AND 10000 AND amount_vnd IS NULL AND tiers IS NULL)"
            " OR (kind = 'fixed' AND amount_vnd >= 0 AND rate_bp IS NULL AND tiers IS NULL)"
            " OR (kind = 'tiered' AND tiers IS NOT NULL AND rate_bp IS NULL AND amount_vnd IS NULL)",
            name="ck_commission_rules_value",
        ),
        CheckConstraint("base IN ('revenue', 'margin')", name="ck_commission_rules_base"),
        CheckConstraint("staff_status IS NULL OR staff_status IN ('probation', 'official')",
                        name="ck_commission_rules_status"),
        CheckConstraint("service_id IS NULL OR service_group IS NULL", name="ck_commission_rules_one_service_scope"),
    )


# A closed month: the accountant closes (chốt) and sends it for approval (pending, "Chờ duyệt"); the chief
# accountant, a manager or the owner approves it (approved, "Đã duyệt"); then each person's commission is paid
# (CommissionPayout, "Đã thanh toán"). Months closed before this workflow existed count as approved.
PERIOD_STATUSES = ("pending", "approved")
PERIOD_STATUS_LABELS = {"open": "Chưa chốt", "pending": "Chờ duyệt", "approved": "Đã duyệt", "paid": "Đã thanh toán",
                        "partly_paid": "Đã trả một phần"}
# How commission is paid: with the month's salary (payroll already has it), or apart (cash, bank transfer), in
# which case the payroll gets an "advance" adjustment so it is not paid twice.
PAYOUT_METHODS = ("salary", "cash", "bank_transfer")
PAYOUT_METHOD_LABELS = {"salary": "Trả cùng lương tháng", "cash": "Tiền mặt", "bank_transfer": "Chuyển khoản"}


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
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    approval_note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("branch_id", "month", name="uq_commission_periods_month"),
        CheckConstraint("status IN ('pending', 'approved')", name="ck_commission_periods_status"),
    )


class CommissionAdjustment(Base):
    """A correction to one person's commission in a month (plus or minus), with its reason. Only while the month
    is open; a closed month is corrected by reopening it or by an adjustment in a later month."""

    __tablename__ = "commission_adjustments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    role: Mapped[str | None] = mapped_column(String(16))  # the role it corrects, if any
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("amount_vnd <> 0", name="ck_commission_adjustments_amount"),
        CheckConstraint("role IS NULL OR role IN " + ROLES_SQL, name="ck_commission_adjustments_role"),
        Index("ix_commission_adjustments_month", "branch_id", "month"),
    )


class CommissionPayout(Base):
    """Commission of an approved month paid to one person (all of it or a part). Cancelled payouts stay, marked."""

    __tablename__ = "commission_payouts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    period_id: Mapped[str] = mapped_column(ForeignKey("commission_periods.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    paid_on: Mapped[date] = mapped_column(Date, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(500))
    payroll_adjustment_id: Mapped[str | None] = mapped_column(String(36))  # the "advance" put on the payroll
    paid_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    voided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    voided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_commission_payouts_amount"),
        CheckConstraint("method IN ('salary', 'cash', 'bank_transfer')", name="ck_commission_payouts_method"),
        Index("ix_commission_payouts_period", "period_id", "employee_id"),
    )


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
    # How the base was found: "revenue" or "margin" (None on lines closed before this was kept).
    basis: Mapped[str | None] = mapped_column(String(16))
    # The service's revenue and cost (materials, lab), and what the customer paid toward it in the month
    # (commission on payment: trả bao nhiêu trích bấy nhiêu). Job figures, not this person's part.
    revenue_vnd: Mapped[int | None] = mapped_column(BigInteger)
    cost_vnd: Mapped[int | None] = mapped_column(BigInteger)
    paid_vnd: Mapped[int | None] = mapped_column(BigInteger)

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
