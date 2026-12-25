"""Demo business models (TC-002-01): Danama runs dental, aesthetic and massage; APEC only dental.

    python scripts/seed_branches.py      # adds to an existing demo database (seed_demo.py calls it too)

- APEC: two dental chairs, BS. An (dentist) and Vy (front desk), with accounts bacsi.apec@spa.demo and
  letan.apec@spa.demo; dental visits over the last days (revenue in Cấu hình → Mô hình kinh doanh) and one
  tomorrow. APEC lists and books only dental services, also in AI chat.
- Danama: BS. Minh works in dental only, Ngọc in massage only, Hoa and Mai in aesthetic and massage: each sees
  only the records of their models.
Skipped if a branch named APEC exists.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Customer, Employee, Membership, Service  # noqa: E402
from spa.services import bookings, catalog, employees, records, setup, shifts  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"


def add_branches_demo(session, owner, today: date) -> bool:
    org = owner.organization_id
    if session.execute(select(Branch.id).where(Branch.organization_id == org, Branch.name == "APEC")).first():
        return False
    danama = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    tz = timeutil.zone(danama.timezone)

    def at(days: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=days), datetime.min.time(), tz).replace(hour=hour, minute=minute)

    def clock(when: datetime) -> None:
        timeutil.set_clock(lambda: when.astimezone(timeutil.zone("UTC")))

    staff = {e.full_name: e for e in session.execute(select(Employee).where(Employee.organization_id == org)).scalars()}
    limits = {"BS. Minh": ["dental"], "Ngọc": ["therapy"], "Hoa": ["aesthetic", "therapy"], "Mai": ["aesthetic", "therapy"]}
    for name, models in limits.items():
        if name in staff:
            employees.update_employee(session, owner, staff[name].id, business_models=models)

    try:
        clock(at(-12, 7))
        apec = setup.create_branch(session, owner, name="APEC", timezone=danama.timezone, address=None, phone=None,
                                   business_models=["dental"])
        for i in (1, 2):
            catalog.create_resource(session, owner, branch_id=apec.id, name=f"Ghế nha {i}", resource_type="dental_chair")
        dentist = employees.create_employee(session, owner, branch_id=apec.id, code="BS02", full_name="BS. An",
                                            department="doctor")
        front = employees.create_employee(session, owner, branch_id=apec.id, code="LT02", full_name="Vy",
                                          department="reception")
        dental = list(session.execute(select(Service).where(Service.organization_id == org, Service.category == "dental",
                                                            Service.is_active.is_(True))).scalars())
        employees.set_skills(session, owner, dentist.id, [(s.id, 3) for s in dental])
        doctor_user = setup.create_staff_account(session, owner, email="bacsi.apec@spa.demo", full_name="BS. An",
                                                 password=PASSWORD, role="doctor", branch_id=apec.id, employee_id=dentist.id)
        setup.create_staff_account(session, owner, email="letan.apec@spa.demo", full_name="Vy (lễ tân APEC)",
                                   password=PASSWORD, role="receptionist", branch_id=apec.id, employee_id=front.id)
        people = session.execute(select(Customer).where(Customer.organization_id == org).order_by(Customer.created_at)
                                 .limit(8)).scalars().all()
        by_code = {s.code: s for s in dental}
        scaling, whitening = by_code.get("SCALE", dental[0]), by_code.get("WHITEN", dental[0])
        seq = 0
        for days in (-10, -8, -6, -4, -3, -1, 0, 1, 2):
            clock(at(days, 7))
            shifts.create_shifts(session, owner, [{"employee_id": dentist.id, "start_at": at(days, 8), "end_at": at(days, 17)}])
            if days > 1 or not people:
                continue
            visits = [(scaling, 9), (whitening, 14)] if days < 0 else [(scaling, 10)]
            for service, hour in visits:
                seq += 1
                booking, _ = bookings.create_booking(
                    session, owner, branch_id=apec.id, customer_id=people[seq % len(people)].id, service_id=service.id,
                    start_at=at(days, hour), employee_id=dentist.id, channel="phone",
                    idempotency_key=f"seed-apec-{seq:03d}")
                if days < 0:
                    clock(booking.start_at.astimezone(tz))
                    bookings.check_in(session, owner, booking.id)
                    clock(booking.end_at.astimezone(tz))
                    bookings.complete(session, owner, booking.id)
                clock(at(days, 7))
        # A dental record at APEC, written by BS. An.
        clock(at(-3, 9, 30))
        doctor = resolve_context(session, doctor_user.id, org)
        rec = records.create_record(session, doctor, customer_id=people[3].id, branch_id=apec.id, model="dental",
                                    title="Tẩy trắng răng", owner_employee_id=dentist.id,
                                    fields={"chief_complaint": "Răng ố vàng, muốn trắng hơn trước đám cưới"})
        records.update_record(session, doctor, rec.id, fields={"examination": "Nhiễm màu ngoại sinh, không sâu",
                                                               "diagnosis": "Nhiễm màu răng mức độ nhẹ",
                                                               "indication": "Tẩy trắng tại ghế 1 lần + máng tại nhà"})
        records.add_entry(session, doctor, rec.id, kind="visit", body="Tẩy trắng tại ghế 3 chu kỳ x 15 phút. Ê buốt nhẹ.")
    finally:
        timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_branches_demo(session, owner, date.today())
    print("APEC (dental only) added." if added else "APEC already exists; skipped.")


if __name__ == "__main__":
    main()
