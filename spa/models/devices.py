"""Time clocks (ZKTeco and compatible): the devices, who is who on them, and every punch they sent."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# What became of a punch:
#   check_in / check_out   it opened or closed an attendance record
#   unmapped               nobody is linked to this PIN yet; applied when someone is
#   duplicate              within a couple of minutes of a check-in/out already recorded (pressed twice, sent twice)
#   overlap                falls inside a check-in..check-out already recorded (late upload after a manual entry)
#   out_of_order           older than a check-in already recorded for the employee; left for the manager
#   inactive               the employee was turned off
#   clock_ahead            stamped in the future: the device clock is wrong
PUNCH_RESULTS = ("check_in", "check_out", "unmapped", "duplicate", "overlap", "out_of_order", "inactive", "clock_ahead")
PUNCH_SOURCES = ("push", "file")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class AttendanceDevice(Base):
    """A time clock at a branch, known by its serial number (SN), sending punches to /iclock/cdata."""

    __tablename__ = "attendance_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    # Punch times on the device are wall-clock times in this branch's time zone.
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    # Serial numbers are unique per manufacturer, so one device belongs to one spa.
    serial_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Comma-separated IPs / CIDR ranges the device may send from (the spa's internet address). Empty: any.
    allowed_ips: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_seen_ip: Mapped[str | None] = mapped_column(String(64))
    # Requests from an address outside allowed_ips, kept so the owner sees a misconfiguration (or an attempt).
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_rejected_ip: Mapped[str | None] = mapped_column(String(64))
    # The device's upload position (Stamp=), returned in the handshake so it resumes instead of resending everything.
    attlog_stamp: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)


class DeviceUser(Base):
    """A user number (PIN) enrolled on the device → the employee."""

    __tablename__ = "attendance_device_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    device_id: Mapped[str] = mapped_column(ForeignKey("attendance_devices.id", ondelete="CASCADE"), nullable=False)
    pin: Mapped[str] = mapped_column(String(32), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("device_id", "pin", name="uq_device_users_pin"),)


class DevicePunch(Base):
    """One punch as the device sent it, kept even when it changed nothing (the result says why)."""

    __tablename__ = "attendance_device_punches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    device_id: Mapped[str] = mapped_column(ForeignKey("attendance_devices.id", ondelete="CASCADE"), nullable=False)
    pin: Mapped[str] = mapped_column(String(32), nullable=False)
    punched_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    # As sent: status 0 in / 1 out / 2-5 break and overtime / 255 none; verify 1 finger, 15 face, 4 card...
    # Pairing does not rely on status: many devices have no state keys and send 0 or 255 for everything.
    status_code: Mapped[int | None] = mapped_column(Integer)
    verify_code: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(8), nullable=False, default="push")
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    attendance_id: Mapped[str | None] = mapped_column(ForeignKey("attendance.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("device_id", "pin", "punched_at", name="uq_device_punches_once"),
        CheckConstraint(_in("result", PUNCH_RESULTS), name="ck_device_punches_result"),
        CheckConstraint(_in("source", PUNCH_SOURCES), name="ck_device_punches_source"),
        Index("ix_device_punches_device_time", "device_id", "punched_at"),
        Index("ix_device_punches_employee_time", "employee_id", "punched_at"),
    )
