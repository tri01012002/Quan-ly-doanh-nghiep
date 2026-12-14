"""The owner's daily report: who receives it on Zalo, and each day's report as sent."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id


class ReportRecipient(Base):
    """A staff member's own Zalo account, linked by sending a one-time code to the spa's Zalo OA."""

    __tablename__ = "report_recipients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    channel_account_id: Mapped[str] = mapped_column(ForeignKey("channel_accounts.id"), nullable=False)
    external_user_id: Mapped[str] = mapped_column(String(128), nullable=False)  # Zalo user id for this OA
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_report_recipients_user"),
        Index("ix_report_recipients_external", "channel_account_id", "external_user_id"),
    )


class ReportLinkCode(Base):
    """Short-lived code a user sends to the Zalo OA to receive the report there."""

    __tablename__ = "report_link_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(12), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (Index("ix_report_link_codes_code", "code"),)


class DailyReport(Base):
    """One day's report for the whole spa: the figures, the text sent, and whether AI wrote the comment."""

    __tablename__ = "daily_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    facts_json: Mapped[str] = mapped_column(Text, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # "ai": Claude wrote the comment; "template": figures only (no key, AI failed, or its numbers didn't check out).
    comment_source: Mapped[str] = mapped_column(String(16), nullable=False)
    comment_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "day", name="uq_daily_reports_day"),)
