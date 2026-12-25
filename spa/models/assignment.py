"""Work by category (hạng mục): who leads each category, and the notifications staff see in the app.

A category lead (trưởng hạng mục, e.g. the head of massage) gets the bookings of their category that
customers made themselves with "ai cũng được" (anyone), checks the person the system picked and keeps or
changes it. Every performer is told when a booking of theirs is made, moved or cancelled, and taps
"Đã nhận việc" (``Booking.accepted_at``) so the lead can see who has not seen their work yet.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id
from spa.models.catalog import SERVICE_CATEGORIES

NOTIFICATION_KINDS = (
    "new_booking",   # a booking was made for you
    "changed",       # your booking moved (time or person)
    "taken_away",    # your booking was moved to someone else
    "cancelled",     # your booking was cancelled
    "to_assign",     # (leads) a customer booked "anyone": check the person picked
    "assigned",      # a lead gave you this booking
    "customer_change",  # (leads) a customer moved or cancelled a booking in your category from the app
    "automation",    # an automation needs a person: a lead given to you, a call-back overdue, a failure
    "lead_assigned",  # a new customer was given to you by a rule
    "care_due",      # a care task of yours is late
    "care_escalated",  # (managers) someone's care task is late for too long
    "approval",      # something waits for your decision, or yours was decided
    "content",       # a piece of content was given to you, sent back or approved
    "comment",       # a new comment on the fanpage
    "security",      # (owner) unusual access to customer data
)


class CategoryLead(Base):
    """A user who leads one service category, in one branch or (branch_id None) all of them."""

    __tablename__ = "category_leads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "category", "user_id", name="uq_category_leads"),
        CheckConstraint(
            "category IN (" + ", ".join(f"'{c}'" for c in SERVICE_CATEGORIES) + ")", name="ck_category_leads_category"
        ),
        Index("ix_category_leads_user", "user_id"),
    )


class StaffNotification(Base):
    """One message in a staff member's bell. Kept NOTIFICATION_RETENTION_DAYS."""

    __tablename__ = "staff_notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    # Where a click goes when it is not about a booking: "crm/<customer id>", "care", "marketing?view=content".
    link: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint(
            "kind IN (" + ", ".join(f"'{k}'" for k in NOTIFICATION_KINDS) + ")", name="ck_staff_notifications_kind"
        ),
        Index("ix_staff_notifications_user", "user_id", "created_at"),
    )
