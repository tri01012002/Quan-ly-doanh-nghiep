"""Organizations (spa brands), branches, users and role memberships."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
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
    # Every login token carries this number; raising it ends every session at once (password change,
    # "log out everywhere", 2FA reset).
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    password_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Two-step login (TOTP): the secret is stored encrypted; it only counts once mfa_enabled_at is set
    # (a secret without it is a setup the user has not confirmed with a code yet).
    mfa_secret: Mapped[str | None] = mapped_column(EncryptedText)
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # The last TOTP time step accepted: the same code cannot be used twice.
    mfa_last_step: Mapped[int | None] = mapped_column(Integer)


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


class ScheduleLock(Base):
    """One row per branch; booking writers bump it to serialize conflict checks.

    Same technique as interview_schedule_mutex in the interview project: the
    UPDATE takes a row lock (PostgreSQL) or the write lock (SQLite) until commit.
    """

    __tablename__ = "schedule_locks"

    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
