"""Service records (hồ sơ dịch vụ / hồ sơ điều trị): one per course of care for a customer, with the fields of
its business model (dental, aesthetic, therapy), a history that is only ever added to, attached files kept
out of any public URL, and follow-up visits (tái khám) that remind the customer.

The fields of each model are defined in code (spa.services.records.MODELS) and stored as JSON, so a model
can gain a field without a migration. Fields marked clinical (diagnosis, indication, contraindications…)
are professional decisions: only people with the ``records.clinical`` permission (doctors by default)
write them, and each change says who signed it.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

RECORD_MODELS = ("dental", "aesthetic", "therapy")
RECORD_STATUSES = ("open", "in_treatment", "follow_up", "closed")
ENTRY_KINDS = ("created", "visit", "note", "fields", "clinical", "status", "transfer", "file", "follow_up")
FOLLOW_UP_STATUSES = ("scheduled", "paused", "reminded", "done", "cancelled")


class ServiceRecord(Base):
    __tablename__ = "service_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    model: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    # The professional in charge; changing it is a hand-over (written to the history).
    owner_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plans.id"))
    fields_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("model IN ('dental','aesthetic','therapy')", name="ck_service_records_model"),
        CheckConstraint("status IN ('open','in_treatment','follow_up','closed')", name="ck_service_records_status"),
        Index("ix_service_records_customer", "customer_id"),
        Index("ix_service_records_branch", "branch_id", "status"),
        Index("uq_service_records_code", "organization_id", "code", unique=True),
    )


class ServiceRecordEntry(Base):
    """One line of a record's history: a visit, a note, fields changed (with before / after), a clinical
    decision signed by its author, a status change, a hand-over, a file, a follow-up. Never edited or deleted."""

    __tablename__ = "service_record_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    record_id: Mapped[str] = mapped_column(ForeignKey("service_records.id"), nullable=False)
    # 1, 2, 3… within the record: the order of lines written in the same instant.
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    changes_json: Mapped[str | None] = mapped_column(Text)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    actor_role: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("uq_service_record_entries_seq", "record_id", "seq", unique=True),)


class ServiceRecordFile(Base):
    """A file attached to a record (X-ray, photo before / after, signed consent). Stored on disk under a random
    name, served only through the API after the permission check; removing it hides it (kept for the history)."""

    __tablename__ = "service_record_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    record_id: Mapped[str] = mapped_column(ForeignKey("service_records.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    note: Mapped[str | None] = mapped_column(String(500))
    uploaded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    removed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    remove_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (Index("ix_service_record_files_record", "record_id"),)


class RecordFollowUp(Base):
    """A follow-up visit (tái khám) due on a day. The customer is reminded over ZNS the day before (when the
    spa set up the template); it can be paused, moved or cancelled by who may edit records."""

    __tablename__ = "record_follow_ups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    record_id: Mapped[str] = mapped_column(ForeignKey("service_records.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="scheduled")
    remind: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    reminded_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("status IN ('scheduled','paused','reminded','done','cancelled')",
                        name="ck_record_follow_ups_status"),
        Index("ix_record_follow_ups_due", "branch_id", "status", "due_on"),
        Index("ix_record_follow_ups_record", "record_id"),
    )


class BusinessModelConfig(Base):
    """The spa's own record fields for one business model: built-in fields renamed, hidden, made required or
    clinical, plus fields it adds. No row: the built-in fields as they are."""

    __tablename__ = "business_model_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    model: Mapped[str] = mapped_column(String(16), nullable=False)
    fields_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("uq_business_model_configs", "organization_id", "model", unique=True),)
