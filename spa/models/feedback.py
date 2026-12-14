"""Customer feedback after a visit: one request (link) per customer per visit day, one rating per booking."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id


class FeedbackRequest(Base):
    """The link a customer gets a few hours after their visit. ``token`` is the secret in the link:
    whoever has it can rate this visit, once, until ``expires_at``. ``skip_reason`` is set when no
    message went out (customer asked not to be contacted, ZNS template or public address not set)."""

    __tablename__ = "feedback_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    visit_day: Mapped[date] = mapped_column(Date, nullable=False)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    skip_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        UniqueConstraint("customer_id", "branch_id", "visit_day", name="uq_feedback_requests_visit"),
        Index("ix_feedback_requests_branch", "branch_id", "visit_day"),
    )


class BookingRating(Base):
    """The customer's score for one service and the person who did it. Scores of 3 or less ask a
    manager to call the customer back; ``followed_up_*`` records that someone did."""

    __tablename__ = "booking_ratings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(ForeignKey("feedback_requests.id"), nullable=False)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id"), nullable=False, unique=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), nullable=False)
    rating: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    needs_follow_up: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    followed_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    followed_up_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    follow_up_note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="ck_booking_ratings_rating"),
        Index("ix_booking_ratings_branch", "branch_id", "rated_at"),
        Index("ix_booking_ratings_employee", "employee_id", "rated_at"),
    )
