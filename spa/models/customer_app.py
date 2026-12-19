"""The customers' app (PWA): its settings per spa, one-time sign-in codes sent by SMS, and app accounts.

A customer signs in with their phone number and a code sent by SMS; the app account links that phone to
the customer record the front desk already has (or creates one), and records the customer's consent to
the processing of their personal data (Nghị định 13/2023) before anything else is shown.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# Version of the consent text the customer accepted; raise it when the text changes (they accept again).
CONSENT_VERSION = 1


class CustomerAppSetting(Base):
    __tablename__ = "customer_app_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Customers cancel or move a booking themselves until this many hours before it starts.
    cancel_cutoff_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    # Upcoming bookings one customer may hold at once from the app (keeps no-shows and hoarding down).
    max_upcoming_bookings: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("cancel_cutoff_hours BETWEEN 0 AND 72", name="ck_customer_app_settings_cutoff"),
        CheckConstraint("max_upcoming_bookings BETWEEN 1 AND 20", name="ck_customer_app_settings_max"),
    )


class CustomerOtp(Base):
    """A sign-in code sent by SMS. Only a hash is kept; it works once, for a few minutes, a few tries."""

    __tablename__ = "customer_otps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        Index("ix_customer_otps_phone", "organization_id", "phone", "created_at"),
        Index("ix_customer_otps_ip", "ip", "created_at"),
    )


class CustomerAppAccount(Base):
    """A customer who signed in to the app and agreed to the data-processing terms."""

    __tablename__ = "customer_app_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    consent_version: Mapped[int] = mapped_column(Integer, nullable=False)
    consent_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    # Separate, optional consent for health information (khám bệnh, trị liệu): sensitive personal data.
    health_consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Raised to end every session of this customer (sign out everywhere, account closed).
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # The customer closed their app account (withdrew consent): no sign-in until they agree again.
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("customer_id", name="uq_customer_app_accounts_customer"),)
