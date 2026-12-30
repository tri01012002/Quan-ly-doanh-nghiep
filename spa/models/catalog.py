"""Services sold by the spa and the physical resources they occupy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# massage: massage body / foot / đá nóng; therapy: trị liệu cơ, cổ vai gáy, vật lý trị liệu;
# medical: khám bệnh, tư vấn bác sĩ, xét nghiệm (dịch vụ y tế, thường không chịu thuế GTGT).
SERVICE_CATEGORIES = ("spa", "massage", "therapy", "medical", "aesthetic", "dental", "other")
# Vietnamese names of the categories (hạng mục), as the staff app shows them.
CATEGORY_LABELS = {
    "massage": "Massage", "therapy": "Trị liệu", "medical": "Khám bệnh", "spa": "Chăm sóc da / Spa",
    "aesthetic": "Thẩm mỹ", "dental": "Nha khoa", "other": "Khác",
}
# Which VAT setting a category falls under when the service has no rate of its own
# (the invoice settings keep one default per group: dental, spa, aesthetic, other).
VAT_GROUP = {"massage": "spa", "therapy": "spa", "medical": "dental"}


class Service(Base):
    __tablename__ = "services"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="spa")
    description: Mapped[str | None] = mapped_column(Text)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    # Cleanup/preparation time after the service during which staff and rooms stay blocked.
    buffer_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # No fixed price (dental work depends on the case): price_vnd is 0 and the desk enters one with each booking.
    price_varies: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # For the staff who enter it, e.g. "300.000 – 500.000đ". Never shown to customers.
    price_note: Mapped[str | None] = mapped_column(String(200))
    # VAT of this service on invoices ("KCT", "KKKNT", "0", "5", "8", "10"); None = the default of its category.
    vat_rate: Mapped[str | None] = mapped_column(String(8))
    # Commission group ("Trụ, niềng", "Nha tổng quát, sứ"): services of a group share its commission rates
    # (Cấu hình > Hoa hồng). None: only the service's own rate or the default applies.
    commission_group: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_services_org_code"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 600", name="ck_services_duration"),
        CheckConstraint("buffer_minutes BETWEEN 0 AND 120", name="ck_services_buffer"),
        CheckConstraint("price_vnd >= 0", name="ck_services_price"),
    )


class Resource(Base):
    """A room, bed, dental chair or machine that only one booking can use at a time."""

    __tablename__ = "resources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Free-form type such as "room", "bed", "dental_chair", "laser_machine".
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_resources_branch_type", "branch_id", "resource_type"),)


class ServiceResourceRequirement(Base):
    """A service needs one free resource of each listed type."""

    __tablename__ = "service_resource_requirements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint("service_id", "resource_type", name="uq_service_resource_requirement"),
    )
