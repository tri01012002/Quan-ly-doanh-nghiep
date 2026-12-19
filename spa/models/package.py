"""Service packages (gói dịch vụ / thẻ liệu trình): several sessions of one or more services sold together.

The package here is the template in the price list. Selling one makes a treatment plan for the customer,
already accepted, with one line per session (see ``spa.services.packages``): payments, installments,
commission and the customer's balance then work exactly as for any plan, and each session is marked
done when the booking it was used in is completed.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# A sold package is one plan line per session; a plan holds at most 50 lines.
MAX_SESSIONS = 50


class ServicePackage(Base):
    __tablename__ = "service_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Days the sessions can be used from the day of sale; None: no expiry.
    valid_days: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_service_packages_org_code"),
        CheckConstraint("price_vnd >= 0", name="ck_service_packages_price"),
        CheckConstraint("valid_days IS NULL OR valid_days BETWEEN 1 AND 3650", name="ck_service_packages_valid_days"),
    )


class ServicePackageItem(Base):
    """How many sessions of one service the package holds."""

    __tablename__ = "service_package_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    package_id: Mapped[str] = mapped_column(ForeignKey("service_packages.id", ondelete="CASCADE"), nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), nullable=False)
    sessions: Mapped[int] = mapped_column(Integer, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("package_id", "service_id", name="uq_service_package_items"),
        CheckConstraint(f"sessions BETWEEN 1 AND {MAX_SESSIONS}", name="ck_service_package_items_sessions"),
    )
