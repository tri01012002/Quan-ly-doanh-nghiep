"""Organizations (spa brands), branches, users and role memberships."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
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
    "assistant",  # phụ tá (dental / aesthetic assistant)
    "cashier",  # thu ngân: takes money and prints receipts
    "chief_accountant",  # kế toán trưởng: everything an accountant does, plus approvals and closing the books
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
    # When commission is earned: "paid" (as the customer pays: trả bao nhiêu trích bấy nhiêu) or "charged"
    # (in the month the service is done, on the amount charged).
    commission_basis: Mapped[str] = mapped_column(String(8), nullable=False, default="paid", server_default="paid")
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
    # Deleted: out of every list, its history kept (bookings, invoices and payments point to it).
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    delete_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    email: Mapped[str | None] = mapped_column(String(254))
    # {"0": [["08:00", "20:00"]], ..., "6": []}: Monday is 0, an empty list is closed. None is not entered yet:
    # only the staff's shifts decide when something can be booked.
    opening_hours: Mapped[str | None] = mapped_column(Text)
    # The company that runs the branch. No database foreign key: branches is referenced by most tables, and adding
    # one means rebuilding it on SQLite (like treatment_plans.package_id).
    company_id: Mapped[str | None] = mapped_column(String(36))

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
    # Which branches the account works in: "branches" (branch_id, plus membership_branches), "company" or "brand"
    # (scope_ref), "all". "branches" without any branch is an account not placed yet: it reaches nothing.
    org_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="branches", server_default="branches")
    scope_ref: Mapped[str | None] = mapped_column(String(200))
    # The business role chosen by the owner (permission_catalog.PROFILES or access_roles.key); None: found from the data.
    access_role: Mapped[str | None] = mapped_column(String(32))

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
