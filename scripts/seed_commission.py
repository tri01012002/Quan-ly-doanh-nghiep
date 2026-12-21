"""Demo commission data: the owner's dental policy, and last month's completed bookings so a month can be closed.

    python scripts/seed_commission.py      # adds to an existing demo database (seed_demo.py calls it too)

Skipped if any commission rate exists. The rates are the dental policy of spa.services.commission_policy (tư vấn,
phụ tá, bác sĩ on revenue less cost by group; dẫn khách on revenue, probation / official tiers; commission on
payment). Massage, aesthetics and CTV have no rate yet: shown as "chưa có mức". Last month is replayed with the
clock set back: shifts, bookings (some sold by telesale Tuấn, some paid at a discount), check-ins, completions,
one no-show; scripts/seed_finance.py then records the payments.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.errors import Conflict  # noqa: E402
from spa.models import Booking, Branch, CommissionRule, Customer, Employee, Membership, Service  # noqa: E402
from spa.services import bookings, shifts  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

UTC = ZoneInfo("UTC")
# (service code, employee code, start hour, minute, sold by telesale, amount paid or None for list price)
DAY_PLAN = [
    ("FACIAL", "KTV01", 9, 0, True, 400_000),
    ("LASER", "KTV01", 11, 0, False, None),
    ("MASSAGE", "KTV02", 13, 0, True, None),
    ("FACIAL", "KTV03", 9, 30, False, None),
    ("MASSAGE", "KTV03", 14, 0, False, 600_000),
    ("SCALE", "BS01", 8, 30, True, None),
    ("WHITEN", "BS01", 10, 0, False, None),
    ("IMPLANT", "BS01", 14, 0, True, None),
]


def add_commission_demo(session, owner, today: date) -> bool:
    if session.execute(select(CommissionRule.id).where(CommissionRule.organization_id == owner.organization_id)).first():
        return False
    org = owner.organization_id
    branch = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    tz = ZoneInfo(branch.timezone)
    svc = {s.code: s for s in session.execute(select(Service).where(Service.organization_id == org)).scalars()}
    staff = {e.code: e for e in session.execute(select(Employee).where(Employee.organization_id == org)).scalars()}
    people = session.execute(select(Customer).where(Customer.organization_id == org).order_by(Customer.phone)).scalars().all()

    from spa.services import commission_policy  # noqa: PLC0415

    commission_policy.apply_dental(session, owner)  # the owner's dental policy, nothing invented for other services

    first = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    days = [first + timedelta(days=n) for n in range(0, 28, 2) if (first + timedelta(days=n)).weekday() != 6]
    seller = staff.get("TS01")
    for d_index, day in enumerate(days):
        def at(hour, minute=0, d=day):
            return datetime(d.year, d.month, d.day, hour, minute, tzinfo=tz)

        timeutil.set_clock(lambda: at(6).astimezone(UTC))
        shifts.create_shifts(session, owner, [
            {"employee_id": staff[code].id, "start_at": at(8), "end_at": at(18)}
            for code in ("KTV01", "KTV02", "KTV03", "BS01")
        ])
        made = []
        for i, (code, emp, hour, minute, sold, paid) in enumerate(DAY_PLAN):
            if code == "WHITEN" and d_index % 3 or code == "IMPLANT" and d_index % 4:
                continue  # whitening and implants only some days
            if code not in svc:
                continue  # an older demo without that service
            booking, _ = bookings.create_booking(
                session, owner, branch_id=branch.id, customer_id=people[(i + d_index) % len(people)].id,
                service_id=svc[code].id, start_at=at(hour, minute), employee_id=staff[emp].id,
                channel="phone" if sold else "walk_in", sales_employee_id=seller.id if sold and seller else None,
                idempotency_key=f"seed-hh-{day.isoformat()}-{i}")
            made.append((booking, paid))
        for n, (booking, paid) in enumerate(made):
            timeutil.set_clock(lambda b=booking: b.start_at + timedelta(minutes=5))
            if d_index == 3 and n == 2:
                bookings.mark_no_show(session, owner, booking.id)
                continue
            bookings.check_in(session, owner, booking.id)
            timeutil.set_clock(lambda b=booking: b.end_at)
            bookings.complete(session, owner, booking.id, charged_vnd=paid)
    timeutil.set_clock(None)
    return True


def add_assistant_demo(session, owner, today: date) -> bool:
    """A dental assistant and a collaborator, credited on recent dental visits (the assistant earns by the dental
    policy; the CTV has no rate yet: none was given).

    Skipped if the assistant (code PT01) exists. Bookings in a closed commission month are left alone.
    """
    from spa.services import employees

    org = owner.organization_id
    staff = {e.code: e for e in session.execute(select(Employee).where(Employee.organization_id == org)).scalars()}
    if "PT01" in staff or "BS01" not in staff:
        return False
    branch_id = staff["BS01"].branch_id
    assistant = employees.create_employee(session, owner, branch_id=branch_id, code="PT01", full_name="Phụ tá Lan",
                                          department="assistant")
    collaborator = employees.create_employee(session, owner, branch_id=branch_id, code="CTV01",
                                             full_name="CTV Khánh", department="collaborator")
    # Excel nghiệp vụ kế toán: the collaborator earns as "CTV", from the CTV code on the customers they brought. No
    # rate was given for CTV: none is set (the statement shows "chưa có mức").
    care = staff.get("LT01")
    first = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    start = datetime(first.year, first.month, first.day, tzinfo=UTC) - timedelta(days=1)
    dental = session.execute(select(Booking).where(
        Booking.organization_id == org, Booking.employee_id == staff["BS01"].id, Booking.status == "completed",
        Booking.start_at >= start).order_by(Booking.start_at)).scalars().all()
    for n, booking in enumerate(dental):
        people = {"assistant_employee_id": assistant.id}
        if n % 3 == 0:
            customer = session.get(Customer, booking.customer_id)
            if customer is not None and customer.collaborator_id is None:
                customer.collaborator_id = collaborator.id  # mã CTV01 on the customer
        elif booking.sales_employee_id is None and n % 3 == 1 and care is not None:
            people["sales_employee_id"] = care.id
        try:
            bookings.set_people(session, owner, booking.id, **people)
        except Conflict:
            session.rollback()  # its month is closed
    return True


def main() -> None:
    session = SessionLocal()
    owner_membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if owner_membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, owner_membership.user_id, owner_membership.organization_id)
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    if add_commission_demo(session, owner, today):
        print("Commission rates and last month's bookings added.")
    else:
        print("Commission rates already exist; skipped.")
    if add_assistant_demo(session, owner, today):
        print("Assistant and collaborator added to recent dental visits.")


if __name__ == "__main__":
    main()
