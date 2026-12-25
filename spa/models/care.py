"""Looking after leads without anyone being forgotten: who new customers are given to, care tasks with a due time,
alerts and hand-over when they are late, how leads are scored, and what staff say on the phone."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

ASSIGN_METHODS = ("round_robin", "least_loaded")
TASK_KINDS = ("first_contact", "call_back", "consult", "confirm_booking", "no_reply", "after_visit", "at_risk", "other")
TASK_STATUSES = ("open", "done", "cancelled")
# What came of the call or message. "stop" = asked not to be contacted for marketing again.
TASK_RESULTS = ("reached", "no_answer", "wrong_number", "refused", "stop", "booked", "other")
GUIDE_KINDS = ("stage", "tip", "faq", "objection", "notice")
CALL_STAGES = ("opening", "discovery", "consulting", "objection", "closing", "follow_up")
GUIDE_LANGUAGES = ("vi", "en", "ko", "ja", "zh")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class CareSetting(Base):
    """Automatic care, one row per spa. Everything is off until the owner switches it on: these are business rules
    the spa approves, not defaults of the software."""

    __tablename__ = "care_settings"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    auto_assign: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_tasks: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # A late task goes to the managers; with ``reassign`` it is also given to the next person of the rule.
    reassign: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_contact_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    escalate_after_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    retry_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    no_reply_days: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    after_visit_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    at_risk_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    # Lead score: points per signal and the levels, as JSON (None: the built-in points), approved by the owner.
    scoring_json: Mapped[str | None] = mapped_column(Text)
    scoring_approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    scoring_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Automatic work starts here: customers from before are not flooded with tasks when it is switched on.
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class AssignmentRule(Base):
    """Which new customers go to whom. Rules are tried by ``priority``; the first one that matches is used."""

    __tablename__ = "assignment_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    source: Mapped[str | None] = mapped_column(String(32))
    # Words looked for in what the customer is interested in, comma separated ("niềng, implant").
    interest_words: Mapped[str | None] = mapped_column(String(500))
    method: Mapped[str] = mapped_column(String(16), nullable=False, default="round_robin")
    user_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint(_in("method", ASSIGN_METHODS), name="ck_assignment_rules_method"),
        Index("ix_assignment_rules_org", "organization_id", "priority"),
    )


class CareTask(Base):
    """One thing to do for one customer by a time. Made by staff or by the system (``dedupe_key`` keeps an automatic
    task from being made twice)."""

    __tablename__ = "care_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    assigned_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    dedupe_key: Mapped[str | None] = mapped_column(String(120))
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    alerted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    escalated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    result: Mapped[str | None] = mapped_column(String(16))
    result_note: Mapped[str | None] = mapped_column(String(1000))

    __table_args__ = (
        CheckConstraint(_in("kind", TASK_KINDS), name="ck_care_tasks_kind"),
        CheckConstraint(_in("status", TASK_STATUSES), name="ck_care_tasks_status"),
        CheckConstraint("result IS NULL OR " + _in("result", TASK_RESULTS), name="ck_care_tasks_result"),
        UniqueConstraint("organization_id", "dedupe_key", name="uq_care_tasks_dedupe"),
        Index("ix_care_tasks_due", "organization_id", "status", "due_at"),
        Index("ix_care_tasks_user", "assigned_user_id", "status"),
        Index("ix_care_tasks_customer", "customer_id"),
    )


class CallGuide(Base):
    """What staff say on the phone: the script of each stage, tips per service group, frequent questions, answers to
    objections, and the recording notice. Staff see approved ones only; editing one takes the approval away."""

    __tablename__ = "call_guides"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    stage: Mapped[str | None] = mapped_column(String(16))
    category: Mapped[str | None] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="vi")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint(_in("kind", GUIDE_KINDS), name="ck_call_guides_kind"),
        CheckConstraint("stage IS NULL OR " + _in("stage", CALL_STAGES), name="ck_call_guides_stage"),
        CheckConstraint(_in("language", GUIDE_LANGUAGES), name="ck_call_guides_language"),
        Index("ix_call_guides_org", "organization_id", "kind"),
    )
