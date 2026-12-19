"""Customers, with lead source and marketing consent (required for outbound contact)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

LEAD_SOURCES = ("facebook", "instagram", "tiktok", "zalo", "google", "website", "referral", "walk_in", "phone", "other")
# Where the customer is in the sales funnel. "follow_up" = undecided, call back on next_follow_up_on.
LEAD_STATUSES = ("new", "contacted", "follow_up", "booked", "customer", "declined")
# Value tier, set by staff (not computed): who to look after first.
TIERS = ("normal", "potential", "vip")
ACTIVITY_KINDS = ("note", "call", "message", "visit", "status", "assign", "tier", "branch", "merge", "quote")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254))
    gender: Mapped[str | None] = mapped_column(String(16))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    # Outbound marketing (calls, ZNS, SMS) is only allowed when this is true.
    marketing_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    # Classification and hand-over (CRM).
    lead_status: Mapped[str] = mapped_column(String(16), nullable=False, default="new")
    tier: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    interest: Mapped[str | None] = mapped_column(String(200))  # what they want: "niềng răng", "triệt lông"...
    # The staff account looking after this customer; None = nobody yet.
    assigned_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    # Home branch. Accounts limited to a branch see their branch's customers and unassigned ones.
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    next_follow_up_on: Mapped[date | None] = mapped_column(Date)
    last_activity_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Customer code (KH000001): unique in the spa, never reused, shown and searchable.
    code: Mapped[str | None] = mapped_column(String(16))
    # Hidden (soft-deleted) or merged into another record: kept with all its history, out of every list.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    deleted_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    delete_reason: Mapped[str | None] = mapped_column(String(500))
    merged_into_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "phone", name="uq_customers_org_phone"),
        Index("uq_customers_org_code", "organization_id", "code", unique=True),
        CheckConstraint(
            "source IN (" + ", ".join(f"'{s}'" for s in LEAD_SOURCES) + ")", name="ck_customers_source"
        ),
        Index("ix_customers_org_name", "organization_id", "full_name"),
        Index("ix_customers_org_status", "organization_id", "lead_status"),
        Index("ix_customers_assigned", "assigned_user_id"),
    )


class CustomerActivity(Base):
    """Care history: notes, calls, and automatic entries for status / owner / tier changes.

    Entries are never edited or deleted, so the history can be trusted. ``actor_name`` is a snapshot.
    """

    __tablename__ = "customer_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_customer_activities_customer", "customer_id", "created_at"),)


MERGE_STATUSES = ("pending", "approved", "rejected", "cancelled")


class CustomerMergeRequest(Base):
    """Two records of one person: someone asks, a manager approves, then the duplicate's history moves to the
    record kept and the duplicate is hidden (never deleted). ``snapshot_json``: both records as they were."""

    __tablename__ = "customer_merge_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    keep_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    merge_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    requested_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(500))
    moved_json: Mapped[str | None] = mapped_column(Text)  # rows moved, per table
    snapshot_json: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="ck_customer_merge_status"),
        Index("ix_customer_merge_org_status", "organization_id", "status"),
    )
