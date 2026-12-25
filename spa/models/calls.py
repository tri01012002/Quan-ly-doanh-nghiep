"""Telesale call centre: connected call centres, who is who on them, call records, the call script."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

# stringee: Stringee's own event callbacks; generic: our documented JSON format, for any other
# call centre (or a small script that forwards its call records).
CALL_PROVIDERS = ("stringee", "generic")
CALL_DIRECTIONS = ("inbound", "outbound")
CALL_OUTCOMES = ("answered", "no_answer", "busy", "failed")
# Each processing step: pending (to do), done, failed (gave up), off (not configured / not needed).
RECORDING_STATUSES = ("none", "pending", "stored", "failed", "deleted")
STEP_STATUSES = ("none", "pending", "done", "failed", "off")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class CallAccount(Base):
    """One call centre project / hotline set, and the secrets to verify its webhooks and fetch recordings."""

    __tablename__ = "call_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    # Calls on this account are counted for this branch.
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Random key in the webhook URL: routes the callback to this account before the signature is checked.
    webhook_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # Stringee: the project's signing secret (HMAC-SHA1). Generic: the shared secret (HMAC-SHA256).
    signing_secret: Mapped[str | None] = mapped_column(EncryptedText)
    # Stringee REST API key, used to download recordings.
    api_key_sid: Mapped[str | None] = mapped_column(String(128))
    api_key_secret: Mapped[str | None] = mapped_column(EncryptedText)
    # Recordings are only fetched from URLs starting with this (no fetching arbitrary URLs from a webhook).
    recording_url_prefix: Mapped[str | None] = mapped_column(String(300))
    # Audio is deleted this many days after the call; the transcript and score are kept.
    recording_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    # Send recordings to speech-to-text and the transcript to the AI for scoring.
    scoring_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (CheckConstraint(_in("provider", CALL_PROVIDERS), name="ck_call_accounts_provider"),)


class CallAgent(Base):
    """An agent id on the call centre (Stringee user id, extension, SIP account) → the employee."""

    __tablename__ = "call_agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(ForeignKey("call_accounts.id", ondelete="CASCADE"), nullable=False)
    agent_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("account_id", "agent_ref", name="uq_call_agents_ref"),)


class CallScript(Base):
    """What a good call does, as weighted criteria the AI checks each transcript against."""

    __tablename__ = "call_scripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True)
    # [{"key": "greeting", "label": "...", "description": "...", "weight": 1}, ...]
    criteria_json: Mapped[str] = mapped_column(Text, nullable=False)
    # Calls shorter than this (seconds of talk) are not scored: wrong numbers, "call me later".
    min_talk_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class Call(Base):
    """One phone call from the call centre's record, matched to the employee and the customer.

    A recording callback can arrive before the end-of-call event; the row is then created with
    ``ended_at`` empty and completed when the call record arrives. Reports only count ended calls.
    """

    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(ForeignKey("call_accounts.id"), nullable=False)
    provider_call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    direction: Mapped[str | None] = mapped_column(String(16))
    # The customer's number, normalized to 0xxxxxxxxx when it is a Vietnamese number.
    customer_phone: Mapped[str | None] = mapped_column(String(32))
    hotline: Mapped[str | None] = mapped_column(String(32))
    agent_ref: Mapped[str | None] = mapped_column(String(128))
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    talk_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outcome: Mapped[str | None] = mapped_column(String(16))
    end_cause: Mapped[str | None] = mapped_column(String(200))
    # Outbound call to a customer who has not agreed to marketing contact, or asked not to be contacted.
    consent_warning: Mapped[str | None] = mapped_column(String(32))

    recording_url: Mapped[str | None] = mapped_column(String(500))
    recording_status: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    recording_path: Mapped[str | None] = mapped_column(String(300))
    recording_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    transcript: Mapped[str | None] = mapped_column(Text)
    transcript_status: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    transcript_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Checks made by code on the transcript (no AI): recording disclosure, prices not in the price list.
    flags_json: Mapped[str | None] = mapped_column(Text)
    score_status: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    score_pct: Mapped[int | None] = mapped_column(Integer)
    score_json: Mapped[str | None] = mapped_column(Text)
    score_model: Mapped[str | None] = mapped_column(String(64))
    scored_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # What was said, in a few lines: written by the AI from the transcript or by hand, and always editable.
    summary: Mapped[str | None] = mapped_column(Text)
    summary_source: Mapped[str | None] = mapped_column(String(16))  # "ai", "edited" or "manual"
    summary_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    # Why a step stopped: "no_stt_configured", "ai_error: ...", "too_short", ...
    processing_note: Mapped[str | None] = mapped_column(String(300))

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("account_id", "provider_call_id", name="uq_calls_provider_id"),
        CheckConstraint(_in("recording_status", RECORDING_STATUSES), name="ck_calls_recording_status"),
        CheckConstraint(_in("transcript_status", STEP_STATUSES), name="ck_calls_transcript_status"),
        CheckConstraint(_in("score_status", STEP_STATUSES), name="ck_calls_score_status"),
        Index("ix_calls_branch_time", "branch_id", "started_at"),
        Index("ix_calls_employee_time", "employee_id", "started_at"),
        Index("ix_calls_customer", "customer_id"),
    )
