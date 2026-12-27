"""Demo for the three levels of people and the accounting story: who signs in as what, and a payroll month to close.

    python scripts/seed_roles.py      # adds to an existing demo database (seed_demo.py calls it too)

Adds (password Demo-spa-2026):
- level 2, department heads: ketoan@spa.demo (chief accountant, employee Phương), ngoc@spa.demo (technician Ngọc,
  lead of massage and therapy: assigns those bookings to the people under her);
  quanly@spa.demo (branch manager: shifts, leave, attendance, staff) already exists;
- level 3, staff: mai@spa.demo (technician Mai) besides hoa@spa.demo and letan@spa.demo;
- a therapy service, the customers' app switched on, pay terms for everyone, public holidays,
  last month's shifts and check-ins so last month's payroll has real days, a bonus and an advance.
Skipped if the accountant account already exists.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.errors import DomainError  # noqa: E402
from spa.models import Attendance, Branch, Employee, Membership, Service, Shift, StaffNotification, User  # noqa: E402
from spa.services import assignments, catalog, customer_app, employees, payroll, setup, shifts  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"
# code -> (pay type, monthly or hourly pay, fixed allowance, insurance salary, tax mode, dependents)
PAY = {
    "KTV01": ("monthly", 9_000_000, 500_000, 6_000_000, "progressive", 0),
    "KTV02": ("monthly", 9_000_000, 500_000, 6_000_000, "progressive", 1),
    "KTV03": ("monthly", 11_000_000, 1_000_000, 8_000_000, "progressive", 0),
    "BS01": ("monthly", 30_000_000, 2_000_000, 20_000_000, "progressive", 1),
    "LT01": ("monthly", 8_000_000, 500_000, 5_500_000, "progressive", 0),
    "TS01": ("monthly", 7_000_000, 500_000, 5_500_000, "progressive", 0),
    "KT01": ("monthly", 16_000_000, 1_000_000, 10_000_000, "progressive", 2),
    "PT01": ("hourly", 35_000, 0, 0, "flat10", 0),
    "CTV01": ("none", 0, 0, 0, "flat10", 0),
}
WORKERS = ("KTV01", "KTV02", "KTV03", "BS01", "LT01", "TS01", "KT01", "PT01")


def _holidays(year: int) -> list[str]:
    # Fixed-date public holidays. Tết and Giỗ Tổ follow the lunar calendar: the accountant adds them each year.
    return [f"{y}-{md}" for y in (year, year + 1) for md in ("01-01", "04-30", "05-01", "09-01", "09-02")]


def add_roles_demo(session, owner, today: date) -> bool:
    if session.execute(select(User.id).where(User.email == "ketoan@spa.demo")).first():
        return False
    org = owner.organization_id
    branch = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    tz = ZoneInfo(branch.timezone)
    staff = {e.code: e for e in session.execute(select(Employee).where(Employee.organization_id == org)).scalars()}
    services = {s.code: s for s in session.execute(select(Service).where(Service.organization_id == org)).scalars()}

    # A therapy service, so the massage & therapy lead has two categories to look after.
    therapy = services.get("TRILIEU") or catalog.create_service(
        session, owner, code="TRILIEU", name="Trị liệu cổ vai gáy", category="therapy",
        description="Ấn huyệt, giãn cơ và chườm nóng vùng cổ vai gáy, giảm đau mỏi do ngồi nhiều.",
        duration_minutes=60, buffer_minutes=10, price_vnd=450_000, resource_types=["room"])
    for code in ("KTV01", "KTV02", "KTV03"):
        current = [(s.service_id, s.level) for s in employees.list_skills(session, owner, staff[code].id)]
        if therapy.id not in {sid for sid, _ in current}:
            employees.set_skills(session, owner, staff[code].id, current + [(therapy.id, 2)])

    # People: the chief accountant (level 2), the massage & therapy lead (level 2), one more technician (level 3).
    staff["KT01"] = staff.get("KT01") or employees.create_employee(
        session, owner, branch_id=branch.id, code="KT01", full_name="Phương", department="accounting",
        job_title="Kế toán trưởng", hired_on=today.replace(year=today.year - 2))
    setup.create_staff_account(session, owner, email="ketoan@spa.demo", full_name="Phương (kế toán trưởng)",
                               password=PASSWORD, role="chief_accountant", branch_id=None, employee_id=staff["KT01"].id,
                               all_branches=True)
    ngoc = setup.create_staff_account(session, owner, email="ngoc@spa.demo", full_name="Ngọc (trưởng massage)",
                                      password=PASSWORD, role="technician", branch_id=branch.id,
                                      employee_id=staff["KTV03"].id)
    setup.create_staff_account(session, owner, email="mai@spa.demo", full_name="Mai", password=PASSWORD,
                               role="technician", branch_id=branch.id, employee_id=staff["KTV02"].id)
    staff["KTV03"].job_title = "Trưởng nhóm massage – trị liệu"
    assignments.set_leads(session, owner, "massage", [ngoc.id])
    assignments.set_leads(session, owner, "therapy", [ngoc.id])

    customer_app.update_settings(session, owner, enabled=True, cancel_cutoff_hours=3, max_upcoming_bookings=3)

    # Payroll: pay terms, holidays, last month's days.
    payroll.update_settings(session, owner, holidays=_holidays(today.year))
    for code, (pay_type, amount, allowance, insured, tax_mode, dependents) in PAY.items():
        if code not in staff:
            continue
        payroll.set_pay(session, owner, staff[code].id, pay_type=pay_type,
                        base_salary_vnd=amount if pay_type == "monthly" else 0,
                        hourly_rate_vnd=amount if pay_type == "hourly" else 0,
                        allowance_vnd=allowance, insurance_salary_vnd=insured, tax_mode=tax_mode, dependents=dependents)

    first = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    last = today.replace(day=1) - timedelta(days=1)
    day = first
    while day <= last:
        if day.weekday() != 6:  # Sunday off
            start = datetime(day.year, day.month, day.day, 8, tzinfo=tz)
            timeutil.set_clock(lambda s=start: (s - timedelta(hours=2)).astimezone(UTC))
            for code in WORKERS:
                taken = session.execute(select(Shift.id).where(
                    Shift.employee_id == staff[code].id, Shift.status == "planned",
                    Shift.start_at >= start - timedelta(hours=8), Shift.start_at < start + timedelta(hours=16))).first()
                if taken:
                    continue
                try:
                    shifts.create_shifts(session, owner, [{"employee_id": staff[code].id, "start_at": start,
                                                           "end_at": start + timedelta(hours=9)}])
                except DomainError:
                    session.rollback()
        day += timedelta(days=1)
    timeutil.set_clock(None)
    month_start = datetime(first.year, first.month, 1, tzinfo=tz)
    month_end = datetime(today.year, today.month, 1, tzinfo=tz)
    n = 0
    for shift in session.execute(select(Shift).where(
            Shift.branch_id == branch.id, Shift.status == "planned", Shift.start_at >= month_start,
            Shift.start_at < month_end, Shift.employee_id.in_([staff[c].id for c in WORKERS]))).scalars():
        if session.execute(select(Attendance.id).where(Attendance.shift_id == shift.id)).first():
            continue
        n += 1
        late = 12 if n % 17 == 0 else 0  # a few late arrivals: shown, never deducted
        session.add(Attendance(organization_id=org, employee_id=shift.employee_id, shift_id=shift.id,
                               check_in_at=shift.start_at + timedelta(minutes=late - 5),
                               check_out_at=shift.end_at + timedelta(minutes=3), method="device",
                               late_minutes=max(0, late - 5)))
    session.commit()

    month = f"{first.year:04d}-{first.month:02d}"
    payroll.add_adjustment(session, owner, branch_id=branch.id, month=month, employee_id=staff["KTV03"].id,
                           kind="bonus", amount_vnd=1_000_000, note="Thưởng trưởng nhóm: nhóm massage đạt doanh số")
    payroll.add_adjustment(session, owner, branch_id=branch.id, month=month, employee_id=staff["KTV02"].id,
                           kind="advance", amount_vnd=2_000_000, note="Tạm ứng giữa tháng")
    # Setting the demo up raised a notification for every booking made: start the demo with a quiet bell.
    session.execute(update(StaffNotification).where(StaffNotification.organization_id == org,
                                                    StaffNotification.read_at.is_(None)).values(read_at=timeutil.now()))
    session.commit()
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)).scalars().first()
    if add_roles_demo(session, owner, timeutil.local_today(branch.timezone)):
        print("Department heads, staff accounts, customer app and payroll demo added.")
    else:
        print("Already there; skipped.")


if __name__ == "__main__":
    main()
