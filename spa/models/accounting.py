"""Accounting integration (Điều 3): customers, services, receipts and issued invoices go to the accounting software
through a queue; the tax figures of a period are prepared, checked and approved by different people, then frozen.

- ``AccountingConnection``: one per spa. Which software, from which day, the field mapping, and (test connection
  only) a switch that simulates the accounting API being down.
- ``SyncItem``: one revision of one CRM record as it is sent. A record is queued again only when what would be
  sent changes (same content = nothing new, so running the sync twice never records anything twice). Unique per
  (record, revision): two runs at the same time cannot both queue it.
- ``SyncAttempt``: every try to send, with the error, for the retry log.
- ``LedgerRecord``: the accounting software's side. The built-in "sandbox" software keeps it here, keyed by
  the CRM record (idempotency key), so a retry after a timeout updates the same entry instead of adding one.
  For receipts and invoices it is a journal entry (bút toán) with its debit / credit lines.
- ``TaxPeriod`` + ``TaxPeriodEvent``: the VAT figures of a month or quarter, frozen once approved. The CRM
  prepares figures only: it never signs or files a tax return (the accountant files it with their own tools).
- ``InvoiceSendAttempt``: each time an invoice went to the e-invoice provider / tax authority, and its answer.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

PROVIDERS = ("sandbox",)
ENTITIES = ("customer", "service", "payment", "invoice")
SYNC_STATUSES = ("pending", "sent", "failed", "blocked", "superseded")
TAX_STATUSES = ("draft", "prepared", "checked", "approved")


class AccountingConnection(Base):
    __tablename__ = "accounting_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(16), nullable=False, default="sandbox")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Records from this day on are sent (older ones are already in the books).
    start_day: Mapped[date] = mapped_column(Date, nullable=False)
    # Test connection only: the accounting API answers nothing, as during an outage.
    simulate_outage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # {entity: [{"source": CRM field, "target": accounting field, "required": bool}]}; None: the defaults.
    field_map_json: Mapped[str | None] = mapped_column(Text)
    # Held while one sync runs, so two runs at once do not send the same queue.
    sync_lock_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (CheckConstraint("provider IN ('sandbox')", name="ck_accounting_connections_provider"),)


class SyncItem(Base):
    __tablename__ = "accounting_sync_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    entity: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(64), nullable=False)  # KH000001, PT2026-00001, C26TAA-0000001
    source_day: Mapped[date | None] = mapped_column(Date)  # the transaction's day (tax period it belongs to)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)  # mapped: accounting field -> value
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_error_code: Mapped[str | None] = mapped_column(String(48))
    last_error: Mapped[str | None] = mapped_column(String(500))
    remote_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        UniqueConstraint("organization_id", "entity", "source_id", "revision", name="uq_accounting_sync_revision"),
        CheckConstraint("status IN ('pending','sent','failed','blocked','superseded')", name="ck_accounting_sync_status"),
        Index("ix_accounting_sync_status", "organization_id", "status"),
        Index("ix_accounting_sync_source", "organization_id", "entity", "source_id"),
    )


class SyncAttempt(Base):
    __tablename__ = "accounting_sync_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    item_id: Mapped[str] = mapped_column(ForeignKey("accounting_sync_items.id", ondelete="CASCADE"), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)  # 1, 2, 3… for this item
    at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(48))
    message: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (UniqueConstraint("item_id", "attempt", name="uq_accounting_attempt"),)


class LedgerRecord(Base):
    __tablename__ = "accounting_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    entity: Mapped[str] = mapped_column(String(16), nullable=False)
    external_key: Mapped[str] = mapped_column(String(80), nullable=False)  # "payment:<crm id>"
    remote_id: Mapped[str] = mapped_column(String(40), nullable=False)  # DT000001, VT000001, BT000001
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    lines_json: Mapped[str | None] = mapped_column(Text)  # journal lines: [{"account", "debit", "credit", "memo"}]
    history_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")  # every revision received
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "external_key", name="uq_accounting_ledger_key"),
        UniqueConstraint("organization_id", "remote_id", name="uq_accounting_ledger_remote"),
    )


class TaxPeriod(Base):
    __tablename__ = "tax_periods"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)  # 2026-12 or 2026-Q4
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    figures_json: Mapped[str | None] = mapped_column(Text)
    prepared_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    prepared_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    checked_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "period", name="uq_tax_periods_period"),
        CheckConstraint("status IN ('draft','prepared','checked','approved')", name="ck_tax_periods_status"),
    )


class TaxPeriodEvent(Base):
    """Who did what to the figures, when and why, refusals included (an edit tried on approved figures)."""

    __tablename__ = "tax_period_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tax_period_id: Mapped[str] = mapped_column(ForeignKey("tax_periods.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)  # order of the events of this period
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String(500))
    at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("tax_period_id", "seq", name="uq_tax_period_event_seq"),)


class InvoiceSendAttempt(Base):
    __tablename__ = "invoice_send_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    gateway: Mapped[str] = mapped_column(String(16), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)  # accepted / rejected / already_accepted
    error_code: Mapped[str | None] = mapped_column(String(48))
    message: Mapped[str | None] = mapped_column(String(500))
    authority_code: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (UniqueConstraint("invoice_id", "attempt", name="uq_invoice_send_attempt"),)
