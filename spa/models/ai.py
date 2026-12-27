"""AI helpers for staff: which are on, calls the system makes by itself, and work the owner hands out from the brief."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

CAMPAIGN_PURPOSES = ("confirm_booking", "after_visit", "recall", "new_lead")
CAMPAIGN_STATUSES = ("draft", "running", "paused", "done")
AI_CALL_STATUSES = ("queued", "dialing", "answered", "no_answer", "failed", "skipped")
AI_CALL_RESULTS = ("confirmed", "reschedule", "satisfied", "problem", "interested", "not_now", "staff", "stop", "no_key")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class AiSettings(Base):
    """The spa's own AI key and what it may be used for. No row: the server's .env decides."""

    __tablename__ = "ai_settings"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    api_key: Mapped[str | None] = mapped_column(EncryptedText)
    model: Mapped[str] = mapped_column(String(64), nullable=False, default="claude-opus-5-6")
    uses: Mapped[str] = mapped_column(String(200), nullable=False, default="")  # comma-separated, see ai_config.USES
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    used_on: Mapped[date | None] = mapped_column(Date)
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Calls made by the system: which call centre, the number shown to the customer, the voice, who takes over.
    call_account_id: Mapped[str | None] = mapped_column(ForeignKey("call_accounts.id"))
    caller_number: Mapped[str | None] = mapped_column(String(32))
    staff_number: Mapped[str | None] = mapped_column(String(32))
    voice: Mapped[str] = mapped_column(String(48), nullable=False, default="female")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class AiCampaign(Base):
    """A round of calls the system makes: whom, what is said, when. Runs only after a manager has started it."""

    __tablename__ = "ai_campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    daily: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # looks for new people every day
    start_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=9)
    end_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=17)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    started_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (CheckConstraint(_in("purpose", CAMPAIGN_PURPOSES), name="ck_ai_campaigns_purpose"),
                      CheckConstraint(_in("status", CAMPAIGN_STATUSES), name="ck_ai_campaigns_status"),
                      Index("ix_ai_campaigns_org", "organization_id", "status"))


class AiCall(Base):
    """One person of a round. ``token`` is the secret part of the address the call centre reports the pressed key to."""

    __tablename__ = "ai_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("ai_campaigns.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    dedupe_key: Mapped[str] = mapped_column(String(80), nullable=False)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    reason: Mapped[str | None] = mapped_column(String(300))  # why it was skipped or failed
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_try_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    dialed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    provider_call_id: Mapped[str | None] = mapped_column(String(128))
    key_pressed: Mapped[str | None] = mapped_column(String(8))
    result: Mapped[str | None] = mapped_column(String(16))
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (CheckConstraint(_in("status", AI_CALL_STATUSES), name="ck_ai_calls_status"),
                      CheckConstraint("result IS NULL OR " + _in("result", AI_CALL_RESULTS), name="ck_ai_calls_result"),
                      UniqueConstraint("campaign_id", "dedupe_key", name="uq_ai_calls_once"),
                      Index("ix_ai_calls_due", "status", "next_try_at"),
                      Index("ix_ai_calls_customer", "customer_id", "dialed_at"))


class OwnerTask(Base):
    """Work the owner (or a manager) hands to someone from the brief, and whether it was done."""

    __tablename__ = "owner_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(1000))
    link: Mapped[str | None] = mapped_column(String(200))
    assigned_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_note: Mapped[str | None] = mapped_column(String(1000))

    __table_args__ = (Index("ix_owner_tasks_user", "assigned_user_id", "done_at"),
                      Index("ix_owner_tasks_org", "organization_id", "created_at"))
