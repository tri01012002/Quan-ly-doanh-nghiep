"""Employees, skills, certifications, shifts and attendance."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

# assistant: phụ tá, helps the doctor or technician (not a calendar column of their own);
# collaborator: cộng tác viên, outside the payroll, credited for customers they bring (commission only).
DEPARTMENTS = ("management", "reception", "telesale", "technician", "doctor", "marketing", "accounting", "assistant",
               "collaborator")
DEPARTMENT_LABELS = {"technician": "KTV", "doctor": "Bác sĩ", "reception": "Lễ tân", "telesale": "Telesale",
                     "management": "Quản lý", "marketing": "Marketing", "accounting": "Kế toán", "assistant": "Phụ tá",
                     "collaborator": "Cộng tác viên"}


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    department: Mapped[str] = mapped_column(String(32), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(100))
    hired_on: Mapped[date | None] = mapped_column(Date)
    # On probation (thử việc) up to and including this day; None or a past day: official (chính thức).
    # Commission rates can differ between the two (e.g. the referrer's rate).
    probation_until: Mapped[date | None] = mapped_column(Date)
    # Paid annual leave per full year before seniority days (Labour Code 2019, art. 113: at least 12).
    annual_leave_days: Mapped[int] = mapped_column(Integer, nullable=False, default=12, server_default="12")
    # Business models this person works in (comma-separated); None: every model of their branch.
    # A dental doctor set to "dental" sees only dental records.
    business_models: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_employees_org_code"),
        UniqueConstraint("organization_id", "user_id", name="uq_employees_org_user"),
        CheckConstraint(
            "department IN (" + ", ".join(f"'{d}'" for d in DEPARTMENTS) + ")",
            name="ck_employees_department",
        ),
        Index("ix_employees_branch", "organization_id", "branch_id"),
    )


class EmployeeBranch(Base):
    """A branch somebody works at in turns, beside their own (``employees.branch_id``)."""

    __tablename__ = "employee_branches"

    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)

    __table_args__ = (Index("ix_employee_branches_branch", "branch_id"),)


class EmployeeSkill(Base):
    """Which services an employee is qualified to perform (skill matrix)."""

    __tablename__ = "employee_skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("employee_id", "service_id", name="uq_employee_skills"),
        CheckConstraint("level BETWEEN 1 AND 3", name="ck_employee_skills_level"),
    )


class Certification(Base):
    """Practising licences and certificates (dental licence, laser, tattoo...)."""

    __tablename__ = "certifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    number: Mapped[str | None] = mapped_column(String(100))
    issued_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (Index("ix_certifications_expiry", "organization_id", "expires_on"),)


class Shift(Base):
    __tablename__ = "shifts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="planned")
    note: Mapped[str | None] = mapped_column(String(500))
    # Set when approving this leave cancelled the shift, so withdrawing the leave can put it back.
    # No database foreign key: adding one to a table others point at means rebuilding it on SQLite,
    # and leave requests are never deleted (they end as rejected / cancelled).
    leave_request_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_shifts_interval"),
        CheckConstraint("status IN ('planned', 'cancelled')", name="ck_shifts_status"),
        Index("ix_shifts_employee_time", "employee_id", "start_at", "end_at"),
        Index("ix_shifts_branch_time", "branch_id", "start_at"),
    )


class Attendance(Base):
    """One check-in/check-out pair. Late/early minutes are computed against the shift."""

    __tablename__ = "attendance"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id"))
    check_in_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    check_out_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    method: Mapped[str] = mapped_column(String(16), nullable=False, default="app")
    late_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    early_leave_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recorded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("method IN ('app', 'device', 'manual')", name="ck_attendance_method"),
        UniqueConstraint("shift_id", name="uq_attendance_shift"),
        Index("ix_attendance_employee_time", "employee_id", "check_in_at"),
    )


# A day of the timesheet (bảng công) set by hand, with its reason, over what check-ins, leave and holidays say:
# work: a full day worked (1 công); half: half a day (0,5 công); absent: not worked, not paid; annual / personal:
# paid leave; sick: social insurance pays; unpaid; holiday: a paid day off.
TIMESHEET_CODES = ("work", "half", "absent", "annual", "personal", "sick", "unpaid", "holiday")


class TimesheetAdjustment(Base):
    """One employee's day corrected by hand in the timesheet; payroll counts it like the timesheet does."""

    __tablename__ = "timesheet_adjustments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("employee_id", "day", name="uq_timesheet_adjustments_day"),
        CheckConstraint("code IN ('work', 'half', 'absent', 'annual', 'personal', 'sick', 'unpaid', 'holiday')",
                        name="ck_timesheet_adjustments_code"),
        Index("ix_timesheet_adjustments_branch_day", "branch_id", "day"),
    )


LEAVE_TYPES = ("annual", "sick", "personal", "unpaid")
# draft: not sent yet; returned: sent back to be corrected.
LEAVE_STATUSES = ("draft", "pending", "returned", "approved", "rejected", "cancelled")


class LeaveRequest(Base):
    """Days off, or half of one day (``day_part``: the half taken off), in the branch's calendar.

    annual: paid, counted against the yearly allowance. sick: social insurance pays, not counted.
    personal: paid leave for one's own or a child's wedding, a death in the family (art. 115). unpaid.
    Approving cancels the shifts not yet started on those days, so nobody can be booked then.
    """

    __tablename__ = "leave_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), nullable=False)
    leave_type: Mapped[str] = mapped_column(String(16), nullable=False)
    start_day: Mapped[date] = mapped_column(Date, nullable=False)
    end_day: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[float] = mapped_column(Float, nullable=False)
    day_part: Mapped[str | None] = mapped_column(String(2))  # am | pm; None: whole days
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    requested_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(Text)
    # Who last entered or corrected it (the manager, when they do it for the employee).
    edited_by_user_id: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("end_day >= start_day", name="ck_leave_requests_days"),
        CheckConstraint("leave_type IN (" + ", ".join(f"'{t}'" for t in LEAVE_TYPES) + ")", name="ck_leave_requests_type"),
        CheckConstraint("status IN (" + ", ".join(f"'{t}'" for t in LEAVE_STATUSES) + ")", name="ck_leave_requests_status"),
        Index("ix_leave_requests_employee", "employee_id", "start_day"),
        Index("ix_leave_requests_branch", "branch_id", "status", "start_day"),
    )


class LeaveEvent(Base):
    """History of a leave request: who did what, with the request before and after. Never edited or deleted."""

    __tablename__ = "leave_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("leave_requests.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    changes_json: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("request_id", "seq", name="uq_leave_events_seq"),)


class LeaveFile(Base):
    """A paper attached to a leave request (hospital note). On disk under a random name, read only through the API."""

    __tablename__ = "leave_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("leave_requests.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(200), nullable=False)
    uploaded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_leave_files_request", "request_id"),)


class LeavePolicy(Base):
    """The spa's rules on leave. ``independent_approval``: whoever entered or corrected a request does not approve it."""

    __tablename__ = "leave_policies"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    independent_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
