"""Customers, with lead source and marketing consent (required for outbound contact); the lead pipeline, notes of
contacts, and service records (tình trạng, đã làm, dặn dò) kept only with the customer's consent to health data."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

LEAD_SOURCES = ("facebook", "instagram", "tiktok", "zalo", "google", "website", "referral", "walk_in", "phone", "other")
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
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    # Outbound marketing (calls, ZNS, SMS) is only allowed when this is true.
    marketing_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    # Lead pipeline.
    lead_stage: Mapped[str] = mapped_column(String(16), nullable=False, default="new", server_default="new")
    assigned_user_id: Mapped[str | None] = mapped_column(String(36))
    follow_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    interest: Mapped[str | None] = mapped_column(String(200))
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    last_contacted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Consent to keep health information (service records), given at the clinic; the app has its own.
    health_consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        UniqueConstraint("organization_id", "phone", name="uq_customers_org_phone"),
        CheckConstraint(
            "source IN (" + ", ".join(f"'{s}'" for s in LEAD_SOURCES) + ")", name="ck_customers_source"
        ),
        Index("ix_customers_org_name", "organization_id", "full_name"),
        Index("ix_customers_stage", "organization_id", "lead_stage"),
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
