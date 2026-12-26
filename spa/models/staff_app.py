"""What the staff app (Danama Staff) adds: weekly schedule requests, profile photos, the office's networks."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id


class WeekRequest(Base):
    """The days off and half days an employee asks for in one week; every other day of it is a full working day."""

    __tablename__ = "week_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    week: Mapped[date] = mapped_column(Date, nullable=False)  # its Monday
    off_days: Mapped[str] = mapped_column(String(100), nullable=False, default="")  # ISO days, comma-separated
    half_days: Mapped[str] = mapped_column(String(120), nullable=False, default="")  # "2026-12-22:pm": works that half
    note: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("employee_id", "week", name="uq_week_requests_employee_week"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_week_requests_status"),
        Index("ix_week_requests_branch", "branch_id", "status", "week"),
    )


class EmployeePhoto(Base):
    __tablename__ = "employee_photos"

    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    data_url: Mapped[str] = mapped_column(Text, nullable=False)  # a small square JPEG
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class AttendanceNetwork(Base):
    """The public Internet addresses of a branch. Once entered, staff check in and out only from there."""

    __tablename__ = "attendance_networks"

    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    addresses: Mapped[str] = mapped_column(String(1000), nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class WorkMonth(Base):
    """How many workdays (công) make a full month in a branch, entered by its manager for that month."""

    __tablename__ = "work_months"

    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    workdays: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (CheckConstraint("workdays BETWEEN 1 AND 31", name="ck_work_months_workdays"),)
