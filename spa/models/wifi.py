"""Attendance by the company Wi-Fi: the scanner of a branch, the staff's phones, and what it saw each day."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# What became of a day:
#   open       the day is not over yet (or waits for the scanner's next call)
#   auto       every time was clear: entered in the timesheet by itself
#   check      something is off: the employee says what the right times are
#   sent       the employee answered: a manager decides
#   approved   a manager entered it
#   rejected   a manager decided it does not count
WIFI_DAY_STATUSES = ("open", "auto", "check", "sent", "approved", "rejected")


class WifiSite(Base):
    """The program on the office computer that looks for registered phones on the branch's Wi-Fi."""

    __tablename__ = "wifi_sites"

    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)  # sha-256 of its secret key
    url: Mapped[str] = mapped_column(String(200), nullable=False)  # where phones on that Wi-Fi reach it
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class WifiPhone(Base):
    """An employee's phone at one branch. Its Wi-Fi address stays on the scanner: this system never receives it."""

    __tablename__ = "wifi_phones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    consent_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (UniqueConstraint("employee_id", "branch_id", name="uq_wifi_phones_employee_branch"),)


class WifiDay(Base):
    """One employee's day by Wi-Fi, at whichever branch they were."""

    __tablename__ = "wifi_days"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)  # where first seen that day
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    # Empty when the phone was never seen and the employee entered the day.
    first_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    gap_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # longest silence in working hours
    # "I am here" was pressed on a phone that is not the registered one.
    other_phone: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    asked_in_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    asked_out_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    reason: Mapped[str | None] = mapped_column(String(300))
    half: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # counts half a workday
    attendance_id: Mapped[str | None] = mapped_column(ForeignKey("attendance.id", ondelete="SET NULL"))
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        UniqueConstraint("employee_id", "day", name="uq_wifi_days_employee_day"),
        CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in WIFI_DAY_STATUSES) + ")", name="ck_wifi_days_status"),
        Index("ix_wifi_days_status", "organization_id", "status", "day"),
    )
