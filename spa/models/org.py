"""Organizations (spa brands), branches, users and role memberships."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

ROLES = (
    "owner",
    "manager",
    "receptionist",
    "telesale",
    "technician",
    "doctor",
    "marketing",
    "accountant",
    "assistant",  # phụ tá (dental / aesthetic assistant)
)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    # Daily report to the owner: made every evening at this local time ("HH:MM"), kept in the app and
    # sent on Zalo to linked recipients. Off: nothing is made or sent.
    daily_report_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    daily_report_time: Mapped[str] = mapped_column(String(5), nullable=False, default="21:00")
    # Books closed up to and including this day: money and stock of those days can no longer be changed,
    # only corrected by an approved adjustment today (refund request, invoice adjustment).
    books_locked_through: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(32))
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Ho_Chi_Minh")
    # The branch's Google review page, offered to every customer after they rate a visit (whatever the score).
    google_review_url: Mapped[str | None] = mapped_column(String(500))
    # Business models run here, comma-separated: dental, aesthetic, therapy (massage / physiotherapy).
    business_models: Mapped[str] = mapped_column(String(64), nullable=False, default="dental,aesthetic,therapy",
                                                 server_default="dental,aesthetic,therapy")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_branches_org", "organization_id"),)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class Membership(Base):
    """A user's role inside one organization, optionally limited to one branch."""

    __tablename__ = "memberships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_memberships_org_user"),
        CheckConstraint(
            "role IN (" + ", ".join(f"'{r}'" for r in ROLES) + ")", name="ck_memberships_role"
        ),
    )


class RolePermission(Base):
    """An owner's override of one permission for one role (defaults live in spa.services.permissions).

    Only differences from the default are stored; the owner always has every permission.
    """

    __tablename__ = "role_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    permission: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (
        UniqueConstraint("organization_id", "role", "permission", name="uq_role_permissions"),
    )


class ScheduleLock(Base):
    """One row per branch; booking writers bump it to serialize conflict checks.

    Same technique as interview_schedule_mutex in the interview project: the
    UPDATE takes a row lock (PostgreSQL) or the write lock (SQLite) until commit.
    """

    __tablename__ = "schedule_locks"

    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PeriodLockEvent(Base):
    """Every move of the closing date: who closed or reopened which days, and why."""

    __tablename__ = "period_lock_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(8), nullable=False)  # lock | unlock
    locked_through_before: Mapped[date | None] = mapped_column(Date)
    locked_through_after: Mapped[date | None] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(500))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_period_lock_events_org", "organization_id", "created_at"),)
