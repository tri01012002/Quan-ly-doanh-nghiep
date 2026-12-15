"""Sign-in records and two-step login backup codes."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

LOGIN_OUTCOMES = (
    "ok",            # signed in (password, and the 2FA code when the account has one)
    "password_ok",   # right password, waiting for the 2FA code
    "bad_password",  # wrong password or unknown email
    "bad_code",      # wrong 2FA code
    "locked",        # refused without checking: too many failures
    "inactive",      # right password but the account is locked by the owner
)
FAILURES = ("bad_password", "bad_code")


class LoginAttempt(Base):
    """Every sign-in try: counts failures for the lockout and shows the owner who tried what."""

    __tablename__ = "login_attempts"
    __table_args__ = (
        CheckConstraint("outcome IN ('ok', 'password_ok', 'bad_password', 'bad_code', 'locked', 'inactive')",
                        name="ck_login_attempts_outcome"),
        Index("ix_login_attempts_email_time", "email", "created_at"),
        Index("ix_login_attempts_ip_time", "ip", "created_at"),
        Index("ix_login_attempts_user_time", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class MfaBackupCode(Base):
    """A one-time code for signing in without the authenticator app (lost phone). Only its hash is kept."""

    __tablename__ = "mfa_backup_codes"
    __table_args__ = (Index("ix_mfa_backup_codes_user", "user_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
