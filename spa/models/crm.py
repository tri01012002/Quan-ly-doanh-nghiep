"""Customers, with lead source and marketing consent (required for outbound contact); the lead pipeline, notes of
contacts, and service records (tình trạng, đã làm, dặn dò) kept only with the customer's consent to health data."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

LEAD_SOURCES = ("facebook", "instagram", "tiktok", "zalo", "google", "website", "referral", "walk_in", "phone", "other")
# Where the customer is in the sales funnel. "follow_up" = undecided, call back on next_follow_up_on.
LEAD_STATUSES = ("new", "contacted", "follow_up", "booked", "customer", "declined")
# Value tier, set by staff (not computed): who to look after first.
TIERS = ("normal", "potential", "vip")
ACTIVITY_KINDS = ("note", "call", "message", "visit", "status", "assign", "tier", "branch", "merge", "quote")
# new -> contacted -> consulting -> booked -> customer; lost at any point. Booking moves it forward by itself.
LEAD_STAGES = ("new", "contacted", "consulting", "booked", "customer", "lost")
NOTE_KINDS = ("note", "call", "message", "meeting", "stage")
RECORD_CATEGORIES = ("dental", "aesthetic", "therapy", "other")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254))
    gender: Mapped[str | None] = mapped_column(String(16))
    address: Mapped[str | None] = mapped_column(String(300))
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
    # Customer code (KH000001, or the clinic's own older code such as Sa674): unique in the spa, never reused,
    # shown and searchable.
    code: Mapped[str | None] = mapped_column(String(16))
    # The collaborator (CTV, an employee of department "collaborator") who brought the customer: earns the
    # "collaborator" commission on their services (Excel KT-002, KT-022).
    collaborator_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    # The staff member (not a CTV) who brought the customer: earns the "referrer" commission on the customer's
    # services when a service does not name its own referrer (Excel KT-006, TC-KT-006).
    referrer_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    # Hidden (soft-deleted) or merged into another record: kept with all its history, out of every list.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    deleted_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    delete_reason: Mapped[str | None] = mapped_column(String(500))
    merged_into_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    # International customers: ISO country, language to speak to them in, their own time zone; and the campaign
    # (utm_campaign) that brought them.
    country: Mapped[str | None] = mapped_column(String(2))
    language: Mapped[str | None] = mapped_column(String(5))
    timezone: Mapped[str | None] = mapped_column(String(64))
    campaign: Mapped[str | None] = mapped_column(String(120))
    # Lead pipeline.
    # (kept in step with lead_status by spa.services.lead_sync: one pipeline, two vocabularies)
    lead_stage: Mapped[str] = mapped_column(String(16), nullable=False, default="new", server_default="new")
    follow_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    last_contacted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Consent to keep health information (service records), given at the clinic; the app has its own.
    health_consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # The marketing campaign that brought them (first one only). No database foreign key, see branches.company_id.
    campaign_id: Mapped[str | None] = mapped_column(String(36))

    __table_args__ = (
        UniqueConstraint("organization_id", "phone", name="uq_customers_org_phone"),
        Index("uq_customers_org_code", "organization_id", "code", unique=True),
        CheckConstraint(
            "source IN (" + ", ".join(f"'{s}'" for s in LEAD_SOURCES) + ")", name="ck_customers_source"
        ),
        Index("ix_customers_org_name", "organization_id", "full_name"),
        Index("ix_customers_stage", "organization_id", "lead_stage"),
        Index("ix_customers_org_status", "organization_id", "lead_status"),
        Index("ix_customers_assigned", "assigned_user_id"),
    )



# One sales funnel, two vocabularies: the CRM / acceptance screens (Khách hàng) use lead_status, Customer 360 uses
# lead_stage. Setting either keeps the other in step, so both pages always show the same funnel.
STATUS_TO_STAGE = {"new": "new", "contacted": "contacted", "follow_up": "consulting", "booked": "booked",
                   "customer": "customer", "declined": "lost"}
STAGE_TO_STATUS = {v: k for k, v in STATUS_TO_STAGE.items()}


def _sync(target, attribute: str, value) -> None:
    if target.__dict__.get("_lead_syncing") or value is None:
        return
    target.__dict__["_lead_syncing"] = True
    try:
        setattr(target, attribute, value)
    finally:
        target.__dict__["_lead_syncing"] = False


@event.listens_for(Customer.lead_status, "set")
def _status_set(target, value, _old, _initiator):
    _sync(target, "lead_stage", STATUS_TO_STAGE.get(value))


@event.listens_for(Customer.lead_stage, "set")
def _stage_set(target, value, _old, _initiator):
    _sync(target, "lead_status", STAGE_TO_STATUS.get(value))

class CustomerActivity(Base):
    """Care history: notes, calls, and automatic entries for status / owner / tier changes.

    Entries are never deleted; only a note can be corrected, by its author. ``actor_name`` is a snapshot.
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
    # A note corrected by its author; what it said before is in the change log.
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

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


class CustomerNote(Base):
    """A contact or remark on the customer's timeline: a call, a message, a visit, a note, a stage change."""

    __tablename__ = "customer_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    author_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in NOTE_KINDS) + ")", name="ck_customer_notes_kind"),
        Index("ix_customer_notes_customer", "customer_id", "created_at"),
    )


class ServiceRecord(Base):
    """What was found and done at one visit. Health data: encrypted at rest, read by clinical staff only, kept only
    with the customer's consent, editable by its author for EDIT_HOURS then fixed (corrections are new records)."""

    __tablename__ = "service_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    record_day: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    findings: Mapped[str | None] = mapped_column(EncryptedText)
    treatment: Mapped[str | None] = mapped_column(EncryptedText)
    advice: Mapped[str | None] = mapped_column(EncryptedText)
    # JSON of the trade's chart (spa.services.charts): teeth, pain scale and areas, or skin. Encrypted like the text.
    chart: Mapped[str | None] = mapped_column(EncryptedText)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    author_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("category IN (" + ", ".join(f"'{c}'" for c in RECORD_CATEGORIES) + ")",
                        name="ck_service_records_category"),
        Index("ix_service_records_customer", "customer_id", "record_day"),
    )


class RecordFile(Base):
    """A photo or document on a service record (before / after, X-ray, consent form). On disk under DRIVE_DIR."""

    __tablename__ = "record_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    record_id: Mapped[str] = mapped_column(ForeignKey("service_records.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_record_files_record", "record_id"),)
