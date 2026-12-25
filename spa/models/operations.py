"""Automation rules and their runs, website leads, marketing cost, content production, handover / acceptance tickets,
questions to the internal assistant, backup runs and the buyer details a customer wants on every e-invoice
(acceptance test sheet, Điều 4 to 17)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

RUN_STATUSES = ("done", "skipped", "failed")
LEAD_FORM_STATUSES = ("accepted", "existing", "spam")
CONTENT_KINDS = ("article", "image", "banner", "infographic", "video", "translation")
CONTENT_STAGES = ("idea", "planned", "producing", "review1", "review2", "approved", "published", "archived")
TICKET_KINDS = ("bug", "change", "handover", "incident", "acceptance")
SEVERITIES = ("blocker", "major", "minor")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class AutomationRule(Base):
    """Whether one automation runs for this spa, and its settings. No row: the default (on)."""

    __tablename__ = "automation_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    key: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    pause_reason: Mapped[str | None] = mapped_column(String(300))
    changed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "key", name="uq_automation_rules"),)


class AutomationRun(Base):
    """One event handled by one automation. ``event_key`` is unique per automation, so the same event delivered
    twice (a webhook sent again, two workers) is handled once."""

    __tablename__ = "automation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    key: Mapped[str] = mapped_column(String(32), nullable=False)
    event_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="done")
    detail: Mapped[str | None] = mapped_column(String(500))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "key", "event_key", name="uq_automation_runs_event"),
        CheckConstraint(_in("status", RUN_STATUSES), name="ck_automation_runs_status"),
        Index("ix_automation_runs_org", "organization_id", "created_at"),
    )


class WebLead(Base):
    """A form sent from the website, kept as sent. ``submission_key`` makes pressing Send twice one lead."""

    __tablename__ = "web_leads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    submission_key: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254))
    country: Mapped[str | None] = mapped_column(String(2))
    language: Mapped[str] = mapped_column(String(5), nullable=False, default="vi")
    interest: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="website")
    campaign: Mapped[str | None] = mapped_column(String(120))
    page: Mapped[str | None] = mapped_column(String(300))
    spam_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "submission_key", name="uq_web_leads_submission"),
        CheckConstraint(_in("status", LEAD_FORM_STATUSES), name="ck_web_leads_status"),
        Index("ix_web_leads_org", "organization_id", "created_at"),
    )


class ChannelMetric(Base):
    """Reach, visits and cost of one source in one month, typed in from the platform's own report (Facebook Ads,
    TikTok, Google). Leads, bookings and revenue are never typed in: they come from the CRM."""

    __tablename__ = "channel_metrics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    reach: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    visits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "month", "source", name="uq_channel_metrics"),)


class ContentItem(Base):
    """One piece of content from idea to publishing. Two people approve; a change after approval is a new version that
    must be approved again; medical content also needs a doctor. A translation remembers which version of the
    original it was made from."""

    __tablename__ = "content_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="article")
    channel: Mapped[str | None] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(5), nullable=False, default="vi")
    brief: Mapped[str | None] = mapped_column(Text)
    kpi: Mapped[str | None] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    deadline: Mapped[date | None] = mapped_column(Date)
    stage: Mapped[str] = mapped_column(String(16), nullable=False, default="idea")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approved_version: Mapped[int | None] = mapped_column(Integer)
    first_approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    final_approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    is_medical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    medical_version: Mapped[int | None] = mapped_column(Integer)
    medical_approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    # AI tools, voices, faces and stock used, and the licence or consent behind each.
    uses_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    license_note: Mapped[str | None] = mapped_column(Text)
    file_id: Mapped[str | None] = mapped_column(ForeignKey("drive_files.id", ondelete="SET NULL"))
    source_item_id: Mapped[str | None] = mapped_column(ForeignKey("content_items.id"))
    source_version: Mapped[int | None] = mapped_column(Integer)
    show_on_site: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    published_version: Mapped[int | None] = mapped_column(Integer)
    published_title: Mapped[str | None] = mapped_column(String(300))
    published_body: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_content_items_code"),
        CheckConstraint(_in("kind", CONTENT_KINDS), name="ck_content_items_kind"),
        CheckConstraint(_in("stage", CONTENT_STAGES), name="ck_content_items_stage"),
        Index("ix_content_items_stage", "organization_id", "stage"),
    )


class ContentEvent(Base):
    """History of a content item: who moved, changed or approved what, and the text of that version."""

    __tablename__ = "content_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    item_id: Mapped[str] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("item_id", "seq", name="uq_content_events_seq"),)


class Ticket(Base):
    """Acceptance and handover paperwork: a defect, a change request, something handed over, an incident, or one
    module's acceptance. What each kind may do next is in spa.services.tickets."""

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    module: Mapped[str | None] = mapped_column(String(100))
    clause: Mapped[str | None] = mapped_column(String(32))
    severity: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    deadline: Mapped[date | None] = mapped_column(Date)
    # Kind-specific answers: reason, impact, cost, schedule, evidence, version.
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    reopened: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_tickets_code"),
        CheckConstraint(_in("kind", TICKET_KINDS), name="ck_tickets_kind"),
        Index("ix_tickets_kind", "organization_id", "kind", "status"),
    )


class TicketEvent(Base):
    __tablename__ = "ticket_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str | None] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(1000))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("ticket_id", "seq", name="uq_ticket_events_seq"),)


class AssistantQuestion(Base):
    """A question to the internal assistant with the documents it answered from (audit)."""

    __tablename__ = "assistant_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    question: Mapped[str] = mapped_column(String(1000), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    found: Mapped[bool] = mapped_column(Boolean, nullable=False)
    sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_assistant_questions_user", "user_id", "created_at"),)


class BackupRun(Base):
    """Every backup try, kept in the database so a failure shows on the system page and not only in a log file."""

    __tablename__ = "backup_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    file: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    message: Mapped[str | None] = mapped_column(String(500))
    seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_backup_runs_at", "created_at"),)


class CustomerInvoiceProfile(Base):
    """What this customer wants on every invoice: their company, or no automatic invoice at all."""

    __tablename__ = "customer_invoice_profiles"

    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    buyer_name: Mapped[str | None] = mapped_column(String(200))
    buyer_company: Mapped[str | None] = mapped_column(String(400))
    buyer_tax_code: Mapped[str | None] = mapped_column(String(14))
    buyer_address: Mapped[str | None] = mapped_column(String(400))
    buyer_email: Mapped[str | None] = mapped_column(String(200))
    # False: hold this customer's work for a person to invoice (or for the end-of-day summary).
    auto_invoice: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
