"""Bookings and their time reservations (adapted from interview scheduling)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

BOOKING_STATUSES = ("held", "confirmed", "checked_in", "completed", "cancelled", "no_show", "expired")
# Statuses whose reservations block the calendar.
ACTIVE_STATUSES = ("held", "confirmed", "checked_in")
BOOKING_CHANNELS = ("phone", "messenger", "zalo", "webchat", "instagram", "tiktok", "website", "walk_in", "ai_agent", "app", "other")


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    # end_at + service buffer: staff and resources stay blocked until then.
    block_end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    hold_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    channel: Mapped[str] = mapped_column(String(16), nullable=False, default="other")
    # Employee credited for bringing or caring for the customer (telesale, customer care, collaborator).
    sales_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    # Assistant (phụ tá) who helped the doctor or technician; earns the assistant commission.
    assistant_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # What the customer actually paid (after discounts), entered at completion; commission is
    # calculated on it. None: the list price above was charged.
    charged_vnd: Mapped[int | None] = mapped_column(BigInteger)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    note: Mapped[str | None] = mapped_column(Text)
    # Written by whoever does the service: what to know while doing it, and how it went.
    work_note: Mapped[str | None] = mapped_column(Text)
    result_note: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    # The customer booked "anyone" themselves (app, AI chat): the system picked the person and the
    # category lead should check it (keep or change). Cleared once a lead has done so.
    needs_assignment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # When the performer tapped "Đã nhận việc"; cleared when the time or the person changes.
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    # Set when the chat assistant made the booking (AI KPI).
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL", name="fk_bookings_conversation_id")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_bookings_idempotency"),
        CheckConstraint("end_at > start_at AND block_end_at >= end_at", name="ck_bookings_interval"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in BOOKING_STATUSES) + ")", name="ck_bookings_status"
        ),
        Index("ix_bookings_branch_time", "branch_id", "start_at"),
        Index("ix_bookings_employee_time", "employee_id", "start_at"),
        Index("ix_bookings_customer", "customer_id", "start_at"),
        Index("ix_bookings_hold_expiry", "status", "hold_expires_at"),
    )


class BookingReservation(Base):
    """A time interval a booking occupies on one employee, customer or resource.

    Rows exist only while the booking is active; conflict checks look for
    overlapping rows with the same (kind, key) under the branch schedule lock.
    """

    __tablename__ = "booking_reservations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    key: Mapped[str] = mapped_column(String(36), nullable=False)
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    __table_args__ = (
        CheckConstraint("kind IN ('employee', 'customer', 'resource')", name="ck_booking_reservations_kind"),
        CheckConstraint("end_at > start_at", name="ck_booking_reservations_interval"),
        UniqueConstraint("booking_id", "kind", "key", name="uq_booking_reservations"),
        Index("ix_booking_reservations_overlap", "organization_id", "kind", "key", "start_at", "end_at"),
    )


class BookingEvent(Base):
    """Append-only history of what happened to a booking and who did it."""

    __tablename__ = "booking_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_booking_events_booking", "booking_id", "created_at"),)
