"""Money coming in: treatment plans (quotes the customer accepts), payments and refunds, cash drawer closings.

What a customer owes is computed, never stored: completed bookings (not part of a plan) plus plan items
marked done, minus payments, plus refunds. Payments are never deleted: a mistake the same shift is voided
(with a reason); after the drawer is closed it is corrected with a refund, so a closed drawer stays right.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

PAYMENT_METHODS = ("cash", "bank_transfer", "card", "ewallet")
PAYMENT_KINDS = ("payment", "refund")
# What money in is for: a service (owed or being paid), a deposit for a booked service or a plan (đặt cọc), or
# an advance the customer leaves to be used later (tạm ứng). Deposits and advances are used up against what the
# customer owes as services are done (the balance is one account).
PAYMENT_PURPOSES = ("service", "deposit", "advance")
PURPOSE_LABELS = {"service": "Thu tiền dịch vụ", "deposit": "Thu tiền đặt cọc", "advance": "Thu tiền tạm ứng"}
PLAN_STATUSES = ("draft", "accepted", "completed", "cancelled")
ITEM_STATUSES = ("planned", "done", "cancelled")


class TreatmentPlan(Base):
    """A quote for a course of treatment (braces, implants, several fillings). ``draft`` is the quote;
    ``accepted`` when the customer agrees: then they can pay against it and items get done; ``completed``
    when no item is left planned. Its value is the sum of its items that are not cancelled."""

    __tablename__ = "treatment_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    doctor_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    note: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    # Quote versions: ``version`` is the one being edited. Sending it stores a copy (TreatmentPlanVersion);
    # editing a sent quote starts the next version, which has to be sent again. The prices of what the
    # customer was sent never change afterwards, whatever happens to the price list.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    sent_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    valid_until: Mapped[date | None] = mapped_column(Date)
    accepted_version: Mapped[int | None] = mapped_column(Integer)
    # Set when the plan is a sold service package (gói dịch vụ). No database foreign key, like
    # shifts.leave_request_id: adding one means rebuilding a table others point at on SQLite.
    package_id: Mapped[str | None] = mapped_column(String(36))
    # Last day its sessions can be used (packages with a validity); None: no limit.
    expires_on: Mapped[date | None] = mapped_column(Date)
    # The second doctor (bác sĩ phụ) next to ``doctor_employee_id``. No database foreign key, like package_id.
    assistant_employee_id: Mapped[str | None] = mapped_column(String(36))
    # Long treatments (braces, implants): the sale (doanh số) of each line is booked when that line is started or
    # done, not all of it on the day the customer agrees. See SalesEntry.
    sales_by_stage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())

    __table_args__ = (
        CheckConstraint("status IN ('draft','accepted','completed','cancelled')", name="ck_treatment_plans_status"),
        Index("ix_treatment_plans_customer", "customer_id"),
        Index("ix_treatment_plans_branch", "branch_id", "status"),
    )


class TreatmentPlanItem(Base):
    """One line of a plan: a service, which teeth, how many, at what price. Marked ``done`` when the
    work is performed: from then on it is owed. ``booking_id`` links the appointment it was done in, so
    that booking is not charged a second time (and its commission follows the plan price)."""

    __tablename__ = "treatment_plan_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(ForeignKey("treatment_plans.id"), nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))
    tooth: Mapped[str | None] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="planned")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    added_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"), unique=True)
    # The linked booking's amount before it took the item's price; put back if the item is undone.
    booking_charge_before_vnd: Mapped[int | None] = mapped_column(BigInteger)
    # While planned, ``employee_id`` is who looks after the line. Their notes, when they started, and how it went.
    work_note: Mapped[str | None] = mapped_column(Text)
    result_note: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("status IN ('planned','done','cancelled')", name="ck_treatment_plan_items_status"),
        CheckConstraint("quantity >= 1", name="ck_treatment_plan_items_quantity"),
        CheckConstraint("unit_price_vnd >= 0", name="ck_treatment_plan_items_price"),
        CheckConstraint("discount_vnd >= 0 AND discount_vnd <= unit_price_vnd * quantity",
                        name="ck_treatment_plan_items_discount"),
        Index("ix_treatment_plan_items_plan", "plan_id"),
    )

    @property
    def amount_vnd(self) -> int:
        return self.unit_price_vnd * self.quantity - self.discount_vnd


SALES_KINDS = ("sale", "changed", "cancelled")


class SalesEntry(Base):
    """One line of the sales book (doanh số) of a plan line: plus on the day it is sold, plus or minus on the day its
    price changes, minus on the day it is cancelled. Written by spa.services.sales_book, never changed afterwards:
    the entries of a line add up to what it is sold for now, and past months keep their figures."""

    __tablename__ = "sales_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("treatment_plans.id"), nullable=False)
    item_id: Mapped[str] = mapped_column(ForeignKey("treatment_plan_items.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    # The line as it was at that moment (it may change later).
    quantity: Mapped[int | None] = mapped_column(Integer)
    unit_price_vnd: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        CheckConstraint("kind IN ('sale','changed','cancelled')", name="ck_sales_entries_kind"),
        Index("ix_sales_entries_branch", "branch_id", "recorded_at"),
        Index("ix_sales_entries_plan", "plan_id"),
    )


class TreatmentPlanVersion(Base):
    """A copy of a quote as the customer saw it: made when it is sent, or when it is accepted at the desk
    without having been sent. ``snapshot`` (JSON) has the title, lines with their prices and the total."""

    __tablename__ = "treatment_plan_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("treatment_plans.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)  # sent | accepted
    total_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("plan_id", "version", name="uq_treatment_plan_versions"),
    )


class RefundRequest(Base):
    """Giving money back needs two people: someone asks (front desk, accountant, manager) with a reason,
    someone else approves (owner, manager, chief accountant; the owner may approve their own). Approval
    makes the refund receipt (Payment kind ``refund``); until then nothing changes in balances or the drawer."""

    __tablename__ = "refund_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plans.id"))
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    requested_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decision_note: Mapped[str | None] = mapped_column(String(500))
    payment_id: Mapped[str | None] = mapped_column(ForeignKey("payments.id"))
    # The service the money is given back for, if any: its commission is reduced accordingly.
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))

    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_refund_requests_amount"),
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="ck_refund_requests_status"),
        Index("ix_refund_requests_branch", "branch_id", "status"),
        Index("ix_refund_requests_customer", "customer_id"),
    )


class PlanInstallment(Base):
    """Agreed payment schedule of a plan (deposit, then monthly). The amounts add up to the plan value;
    what is due by a day and not paid is overdue."""

    __tablename__ = "plan_installments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(ForeignKey("treatment_plans.id"), nullable=False)
    due_day: Mapped[date] = mapped_column(Date, nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("plan_id", "due_day", name="uq_plan_installments_day"),
        CheckConstraint("amount_vnd > 0", name="ck_plan_installments_amount"),
    )


class CashClosing(Base):
    """Counting the drawer at the end of a shift or day. Covers every payment since the previous
    closing; ``kept_cash_vnd`` stays in the drawer as the next opening cash, the rest is handed over."""

    __tablename__ = "cash_closings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    closed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    closed_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    period_start: Mapped[datetime | None] = mapped_column(UTCDateTime)
    opening_cash_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cash_in_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cash_out_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # Expenses paid in cash from the drawer (phase 2); part of what left the drawer besides refunds.
    cash_expenses_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    expected_cash_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    counted_cash_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    kept_cash_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    transfer_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    card_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    ewallet_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    payment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unconfirmed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint("counted_cash_vnd >= 0 AND kept_cash_vnd >= 0 AND kept_cash_vnd <= counted_cash_vnd",
                        name="ck_cash_closings_cash"),
        Index("ix_cash_closings_branch", "branch_id", "closed_at"),
    )

    @property
    def difference_vnd(self) -> int:
        return self.counted_cash_vnd - self.expected_cash_vnd


class Payment(Base):
    """Money received from (``payment``) or given back to (``refund``) a customer, with its receipt number.
    Optionally against a plan (deposit, installment) or a booking. Transfers, cards and e-wallets are
    ``confirmed`` once someone has seen them on the bank statement."""

    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plans.id"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="payment")
    purpose: Mapped[str] = mapped_column(String(16), nullable=False, default="service")
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    receipt_no: Mapped[str] = mapped_column(String(32), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(500))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    received_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    confirmed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    cash_closing_id: Mapped[str | None] = mapped_column(ForeignKey("cash_closings.id"))
    voided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    voided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("organization_id", "receipt_no", name="uq_payments_receipt_no"),
        CheckConstraint("amount_vnd > 0", name="ck_payments_amount"),
        CheckConstraint("kind IN ('payment','refund')", name="ck_payments_kind"),
        CheckConstraint("purpose IN ('service','deposit','advance')", name="ck_payments_purpose"),
        CheckConstraint("method IN ('cash','bank_transfer','card','ewallet')", name="ck_payments_method"),
        Index("ix_payments_branch", "branch_id", "received_at"),
        Index("ix_payments_customer", "customer_id"),
        Index("ix_payments_plan", "plan_id"),
    )


class DocumentCounter(Base):
    """Last number used for a document type in a year: receipts PT2026-00001, refunds PC2026-00001."""

    __tablename__ = "document_counters"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    doc_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
