"""Made-up data for trying the APEC customers' app (spa/patient_app.py) without touching the real CRM.

``prepare`` sets up the clinic on an empty database: services, sample doctors, chairs, shifts. ``fill`` gives whoever
signs up a sample treatment, a quote, payments and a visit, so every screen has something to show. Never called when
ENVIRONMENT is production.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import DomainError
from spa.models import (
    Branch,
    CareRecord,
    Customer,
    Employee,
    Membership,
    Organization,
    Payment,
    PlanInstallment,
    RecordFollowUp,
    Service,
    Shift,
    TreatmentPlan,
    TreatmentPlanItem,
)
from spa.services import bookings, catalog, customer_app, employees, setup, shifts
from spa.tenancy import resolve_context

DAYS_AHEAD = 40
SERVICES = [  # code (as in clinic_site.DENTAL), name, minutes, sample price
    ("SCALE", "Lấy cao răng", 30, 300_000), ("FILLING", "Trám răng composite", 30, 400_000),
    ("CROWN", "Bọc răng sứ Zirconia", 60, 4_500_000), ("VENEER", "Dán sứ Veneer", 60, 6_000_000),
    ("BRACES", "Niềng răng mắc cài kim loại", 45, 30_000_000), ("IMPLANT", "Cấy ghép Implant", 90, 18_000_000),
    ("WHITEN", "Tẩy trắng răng", 60, 2_500_000), ("WISDOM", "Nhổ răng khôn", 45, 1_500_000),
    ("DENTURE", "Hàm tháo lắp", 45, 5_000_000), ("GEM", "Gắn đá răng", 30, 500_000),
]
DOCTORS = [("BSM1", "BS. Minh Anh"), ("BSM2", "BS. Quốc Huy"), ("BSM3", "BS. Thảo Nguyên")]


def _refuse_production() -> None:
    if settings.ENVIRONMENT == "production":
        raise RuntimeError("Demo data never goes into a production database")


def _at(days: int, hour: int, minute: int = 0) -> datetime:
    zone = timeutil.zone("Asia/Ho_Chi_Minh")
    day = timeutil.now().astimezone(zone).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)


def prepare(session: Session) -> None:
    _refuse_production()
    if session.execute(select(Organization.id)).first() is None:
        password = secrets.token_urlsafe(24)  # nobody signs in here as staff: there is no staff page
        ids = setup.bootstrap(session, organization_name="Nha Khoa Quốc Tế APEC", branch_name="APEC", timezone="Asia/Ho_Chi_Minh",
                              owner_email="mau@apec.demo", owner_name="Dữ liệu mẫu", owner_password=f"Aa1-{password}")
        owner = resolve_context(session, ids["user_id"], None)
        setup.update_branch(session, owner, ids["branch_id"], address="14 Nguyễn Hữu Thọ, phường Hòa Cường, Đà Nẵng", phone="0765468899")
        services = [catalog.create_service(session, owner, code=c, name=n, category="dental", duration_minutes=m, price_vnd=p,
                                           resource_types=["dental_chair"]) for c, n, m, p in SERVICES]
        for i in (1, 2, 3, 4):
            catalog.create_resource(session, owner, branch_id=ids["branch_id"], name=f"Ghế nha {i}", resource_type="dental_chair")
        for code, name in DOCTORS:
            doctor = employees.create_employee(session, owner, branch_id=ids["branch_id"], code=code, full_name=name, department="doctor")
            employees.set_skills(session, owner, doctor.id, [(s.id, 3) for s in services])
        customer_app.update_settings(session, owner, enabled=True, cancel_cutoff_hours=3, max_upcoming_bookings=5)
    top_up(session)


def _owner(session: Session):
    row = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    return resolve_context(session, row.user_id, row.organization_id)


def top_up(session: Session) -> None:
    """Keeps free times ahead: the doctors work every day, 7:30 to 17:30."""
    _refuse_production()
    last = session.execute(select(func.max(Shift.start_at))).scalar_one()
    zone = timeutil.zone("Asia/Ho_Chi_Minh")
    today = timeutil.now().astimezone(zone).date()
    first = 0 if last is None else max(0, (last.astimezone(zone).date() - today).days + 1)
    if first > DAYS_AHEAD - 15:
        return
    doctors = session.execute(select(Employee).where(Employee.department == "doctor")).scalars().all()
    owner = _owner(session)
    for day in range(first, DAYS_AHEAD):
        rows = [{"employee_id": d.id, "start_at": _at(day, 7, 30), "end_at": _at(day, 17, 30)} for d in doctors]
        shifts.create_shifts(session, owner, rows)


def _plan(session: Session, customer: Customer, branch: Branch, doctor: Employee, user_id: str, title: str, steps: list[tuple], *,
          accepted: int | None, status: str = "accepted") -> TreatmentPlan:
    """``steps``: (service, text, tooth, price, day done or None or "doing")."""
    plan = TreatmentPlan(organization_id=customer.organization_id, branch_id=branch.id, customer_id=customer.id, title=title,
                         doctor_employee_id=doctor.id, status=status, created_at=_at((accepted or 0) - 1, 9),
                         accepted_at=_at(accepted, 10) if accepted is not None else None)
    session.add(plan)
    session.flush()
    for order, (service, text, tooth, price, done) in enumerate(steps):
        finished = isinstance(done, int)
        session.add(TreatmentPlanItem(
            plan_id=plan.id, service_id=service.id, description=text, tooth=tooth, unit_price_vnd=price, sort_order=order,
            status="done" if finished else "planned", done_at=_at(done, 10) if finished else None,
            employee_id=doctor.id if finished else None, started_at=_at(-1, 9) if done == "doing" else None))
    return plan


def fill(session: Session, customer: Customer) -> None:
    _refuse_production()
    if session.execute(select(TreatmentPlan.id).where(TreatmentPlan.customer_id == customer.id)).first():
        return
    branch = session.execute(select(Branch).where(Branch.organization_id == customer.organization_id)).scalars().first()
    svc = {s.code: s for s in session.execute(select(Service).where(Service.organization_id == customer.organization_id)).scalars()}
    doctors = session.execute(select(Employee).where(Employee.department == "doctor").order_by(Employee.code)).scalars().all()
    user_id = _owner(session).user_id

    def pay(plan: TreatmentPlan, day: int, amount: int, method: str) -> None:
        session.add(Payment(organization_id=customer.organization_id, branch_id=branch.id, customer_id=customer.id, plan_id=plan.id,
                            method=method, amount_vnd=amount, receipt_no=f"MAU-{secrets.token_hex(4).upper()}",
                            received_at=_at(day, 11), received_by_user_id=user_id))

    small = _plan(session, customer, branch, doctors[1], user_id, "Trám răng và lấy cao răng", [
        (svc["SCALE"], "Lấy cao răng, đánh bóng", None, 300_000, -200), (svc["FILLING"], "Trám răng sâu", "36", 400_000, -200),
        (svc["FILLING"], "Trám răng sâu", "37", 400_000, -193)], accepted=-200, status="completed")
    pay(small, -200, 1_100_000, "cash")
    braces = svc["BRACES"]
    main = _plan(session, customer, branch, doctors[0], user_id, "Niềng răng mắc cài kim loại", [
        (braces, "Khám, chụp phim và lấy dấu", None, 1_000_000, -150), (braces, "Gắn mắc cài hàm trên", "Hàm trên", 8_000_000, -140),
        (braces, "Gắn mắc cài hàm dưới", "Hàm dưới", 8_000_000, -112), (braces, "Siết răng lần 1", None, 1_500_000, -84),
        (braces, "Siết răng lần 2", None, 1_500_000, -56), (braces, "Siết răng lần 3", None, 1_500_000, -28),
        (braces, "Siết răng lần 4", None, 1_500_000, "doing"), (braces, "Đóng khoảng, chỉnh khớp cắn", None, 4_000_000, None),
        (braces, "Tháo mắc cài, đeo hàm duy trì", "2 hàm", 3_000_000, None)], accepted=-150)
    for n, (day, amount) in enumerate([(-150, 10_000_000), (-90, 5_000_000), (-30, 5_000_000), (30, 5_000_000), (90, 5_000_000)]):
        session.add(PlanInstallment(plan_id=main.id, due_day=_at(day, 9).date(), amount_vnd=amount, note=f"Đợt {n + 1}"))
        if day < 0:
            pay(main, day, amount, "bank_transfer" if n else "card")
    quote = _plan(session, customer, branch, doctors[2], user_id, "Trồng răng Implant", [
        (svc["IMPLANT"], "Chụp CT, lập kế hoạch", "46", 500_000, None), (svc["IMPLANT"], "Đặt trụ Implant", "46", 13_000_000, None),
        (svc["CROWN"], "Gắn mão sứ trên trụ", "46", 4_500_000, None)], accepted=None, status="draft")
    quote.sent_at, quote.valid_until = _at(-2, 15), _at(20, 9).date()
    record = CareRecord(organization_id=customer.organization_id, branch_id=branch.id, customer_id=customer.id, model="dental",
                        code=f"MAU-{secrets.token_hex(4).upper()}", title="Niềng răng", status="in_treatment",
                        owner_employee_id=doctors[0].id, plan_id=main.id)
    session.add(record)
    session.flush()
    session.add(RecordFollowUp(organization_id=customer.organization_id, branch_id=branch.id, record_id=record.id,
                               customer_id=customer.id, due_on=_at(31, 9).date(), remind=False))
    session.commit()
    for day in (3, 4, 5, 6):  # the next visit, on the first day with room
        free = bookings.find_slots(session, customer_app.system_context(customer.organization_id), branch_id=branch.id,
                                   service_id=braces.id, day=_at(day, 9).date(), employee_id=doctors[0].id)
        free = [s for s in free if s["start_at"] >= _at(day, 9)]
        if not free:
            continue
        try:
            bookings.create_booking(session, customer_app.system_context(customer.organization_id), branch_id=branch.id,
                                    customer_id=customer.id, service_id=braces.id, start_at=free[0]["start_at"],
                                    employee_id=doctors[0].id, channel="app", idempotency_key=f"mau:{customer.id}")
            return
        except DomainError:  # someone else trying the app took it
            session.rollback()
