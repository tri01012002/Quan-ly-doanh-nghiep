"""Demo money: dental services, treatment plans in each state, payments for past visits, daily drawer closings.

    python scripts/seed_finance.py      # adds to an existing demo database (seed_demo.py calls it too)

Everything goes through the real code with the clock set back in time, in order, so receipt numbers,
installments, overdue amounts and closings are what they would have been. Shows:
- an implant plan with a missed installment (overdue), braces paid on schedule (one due today),
  a quote waiting for the customer, a declined quote, a small plan done and paid;
- one recent visit not paid yet (a debt), transfers confirmed against the statement, one closing 20.000đ short;
- today's drawer still open.
Skipped if the spa already has payments.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Booking, Branch, Customer, Employee, Membership, Payment, Service, User  # noqa: E402
from spa.services import catalog, finance  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

DENTAL = [
    ("IMPLANT", "Cấy ghép Implant (trụ + mão sứ)", 90, 18_000_000),
    ("CTSCAN", "Chụp phim CT Cone Beam", 20, 500_000),
    ("BRACES", "Niềng răng mắc cài kim loại", 60, 35_000_000),
    ("FILLING", "Trám răng composite", 30, 400_000),
    ("CROWN", "Bọc răng sứ Zirconia", 60, 4_500_000),
]


def add_finance_demo(session, owner, today: date) -> bool:
    if session.execute(select(Payment.id).where(Payment.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    tz = timeutil.zone(branch.timezone)

    def at(days: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=days), datetime.min.time(), tz).replace(hour=hour, minute=minute)

    def clock(when: datetime) -> None:
        timeutil.set_clock(lambda: when.astimezone(timeutil.zone("UTC")))

    existing = {s.code: s for s in session.execute(select(Service).where(
        Service.organization_id == owner.organization_id)).scalars()}
    svc = {}
    for code, name, minutes, price in DENTAL:
        svc[code] = existing.get(code) or catalog.create_service(
            session, owner, code=code, name=name, category="dental", duration_minutes=minutes, price_vnd=price,
            resource_types=["dental_chair"])
    doctor = session.execute(select(Employee).where(Employee.branch_id == branch.id,
                                                    Employee.department == "doctor")).scalars().first()
    front_user = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == owner.organization_id, Membership.role == "receptionist")).scalars().first()
    front = resolve_context(session, front_user.id, owner.organization_id) if front_user else owner
    # Unit prices below the price list (a treatment priced by stage) are set by the manager.
    boss_user = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == owner.organization_id, Membership.role == "manager",
        Membership.branch_id == branch.id)).scalars().first()
    boss = resolve_context(session, boss_user.id, owner.organization_id) if boss_user else owner
    # Money goes in through the cashier (Excel nghiệp vụ kế toán: lễ tân không thu tiền mặc định).
    till_user = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == owner.organization_id, Membership.role == "cashier")).scalars().first()
    till = resolve_context(session, till_user.id, owner.organization_id) if till_user else owner
    people = session.execute(select(Customer).where(Customer.organization_id == owner.organization_id)
                             .order_by(Customer.created_at)).scalars().all()

    events: list[tuple[datetime, object]] = []

    # Every completed visit is paid at the end, except the most recent one (a small debt to chase).
    visits = session.execute(select(Booking).where(Booking.branch_id == branch.id, Booking.status == "completed")
                             .order_by(Booking.end_at)).scalars().all()
    methods = ["cash", "cash", "bank_transfer", "cash", "card", "ewallet"]
    for n, b in enumerate(visits[:-1]):
        if b.customer_id == people[4].id and b.end_at > at(-5, 9):
            continue  # paid 200.000đ too much below: a visit of today (seeded in the evening) would be more than is owed
        method = methods[n % len(methods)]
        events.append((b.end_at + timedelta(minutes=5), lambda b=b, method=method, n=n: finance.record_payment(
            session, till, branch_id=branch.id, customer_id=b.customer_id, booking_id=b.id, method=method,
            amount_vnd=b.charged_vnd if b.charged_vnd is not None else b.price_vnd,
            reference=f"FT{26000 + n}" if method != "cash" else None)))

    plans: dict[str, object] = {}

    def plan(key, days, hour, customer, title, items, *, accept=True, schedule=None, cancel=None, send=False, by=None):
        def make():
            p = finance.create_plan(session, by or front, branch_id=branch.id, customer_id=customer.id, title=title,
                                    doctor_employee_id=doctor.id if doctor else None, items=items)
            plans[key] = p
            if send:
                finance.send_quote(session, front, p.id)
            if accept:
                finance.accept_plan(session, front, p.id)
            if schedule:
                finance.set_installments(session, front, p.id, [
                    {"due_day": today + timedelta(days=d), "amount_vnd": a, "note": note} for d, a, note in schedule])
            if cancel:
                finance.cancel_plan(session, front, p.id, cancel)
        events.append((at(days, hour), make))

    def pay(days, hour, key, amount, method, customer):
        events.append((at(days, hour), lambda: finance.record_payment(
            session, till, branch_id=branch.id, customer_id=customer.id, plan_id=plans[key].id, amount_vnd=amount,
            method=method, reference="FT-" + key.upper() if method != "cash" else None)))

    def done(days, hour, key, index):
        def mark():
            item = finance.get_plan(session, owner, plans[key].id)["items"][index]
            finance.complete_item(session, owner, item["id"], employee_id=doctor.id if doctor else None)
        events.append((at(days, hour), mark))

    a, b, c, d, e = people[0], people[1], people[2], people[3], people[4]
    # Implant: 17.5 million in three stages (crown after the bone heals), deposit then two installments;
    # the one 10 days ago was missed.
    plan("implant", -40, 10, a, "Implant răng 36", [
        {"service_id": svc["CTSCAN"].id, "tooth": "36"},
        {"service_id": svc["IMPLANT"].id, "tooth": "36", "description": "Cấy trụ", "unit_price_vnd": 12_500_000,
         "discount_vnd": 500_000},
        {"service_id": svc["IMPLANT"].id, "tooth": "36", "description": "Gắn mão sứ (sau 3 tháng)",
         "unit_price_vnd": 5_500_000, "discount_vnd": 500_000}],
        schedule=[(-40, 6_500_000, "Đặt cọc"), (-10, 6_000_000, "Kỳ 1"), (20, 5_000_000, "Kỳ 2")], by=boss)
    pay(-40, 11, "implant", 6_500_000, "cash", a)
    done(-40, 11, "implant", 0)
    done(-33, 15, "implant", 1)
    # Braces: 35 million, deposit and monthly; paid on time, this month's is due today.
    plan("braces", -60, 9, b, "Niềng răng 2 hàm", [
        {"service_id": svc["BRACES"].id, "tooth": "2 hàm", "description": "Gắn mắc cài", "unit_price_vnd": 15_000_000},
        {"service_id": svc["BRACES"].id, "tooth": "2 hàm", "description": "Siết dây, tái khám hằng tháng đến khi tháo",
         "unit_price_vnd": 20_000_000}],
         schedule=[(-60, 10_000_000, "Đặt cọc"), (-30, 5_000_000, "Tháng 1"), (0, 5_000_000, "Tháng 2"),
                   (30, 5_000_000, "Tháng 3"), (60, 5_000_000, "Tháng 4"), (90, 5_000_000, "Tháng 5")], by=boss)
    pay(-60, 10, "braces", 10_000_000, "bank_transfer", b)
    done(-60, 11, "braces", 0)
    pay(-30, 17, "braces", 5_000_000, "bank_transfer", b)
    # A quote waiting for the customer to decide (sent, then a better price sent as version 2), and one
    # they declined after it was sent.
    plan("crowns", -3, 16, c, "Bọc sứ 4 răng cửa", [
        {"service_id": svc["CROWN"].id, "tooth": "11, 12, 21, 22", "quantity": 4, "discount_vnd": 1_800_000}],
        accept=False, send=True)

    def better_price():
        item = finance.get_plan(session, owner, plans["crowns"].id)["items"][0]
        finance.update_item(session, owner, item["id"], discount_vnd=2_700_000)
        finance.send_quote(session, front, plans["crowns"].id, valid_until=today + timedelta(days=7))
    events.append((at(-2, 11), better_price))
    plan("declined", -7, 14, d, "Trám 3 răng + tẩy trắng", [
        {"service_id": svc["FILLING"].id, "tooth": "16, 26, 46", "quantity": 3}], accept=False, send=True,
        cancel="Thấy giá cao, để suy nghĩ thêm")
    # Small plan done and paid the same day.
    plan("fillings", -5, 9, e, "Trám 2 răng sâu", [
        {"service_id": svc["FILLING"].id, "tooth": "37, 47", "quantity": 2}])
    done(-5, 10, "fillings", 0)
    pay(-5, 10, "fillings", 800_000, "cash", e)
    # Transferred 200.000đ too much: more than the plan costs, so it is kept as an advance and refunded today.
    events.append((at(-5, 11), lambda: finance.record_payment(
        session, till, branch_id=branch.id, customer_id=e.id, amount_vnd=200_000, method="bank_transfer",
        purpose="advance", reference="FT-DU")))
    # Today: the braces installment, by transfer (not yet seen on the statement).
    pay(0, 9, "braces", 5_000_000, "bank_transfer", b)
    # A refund asked by the owner, waiting for the chief accountant to approve (Excel: kế toán trưởng phê duyệt).
    events.append((at(0, 10), lambda: finance.request_refund(
        session, owner, branch_id=branch.id, customer_id=e.id, amount_vnd=200_000,
        method="bank_transfer", reason="Khách chuyển khoản dư 200.000đ hôm trám răng, hoàn lại vào tài khoản")))

    events.sort(key=lambda ev: ev[0])
    closing_days = sorted({when.astimezone(tz).date() for when, _ in events
                           if when.astimezone(tz).date() < today})
    timeline = events + [(at((day - today).days, 20), ("close", day)) for day in closing_days]
    timeline.sort(key=lambda ev: (ev[0], isinstance(ev[1], tuple)))
    for when, action in timeline:
        clock(when)
        if isinstance(action, tuple):
            drawer = finance.drawer(session, till, branch.id)
            for p in drawer["payments"]:
                if p["method"] != "cash":
                    finance.confirm_payment(session, till, p["id"])
            short = 20_000 if action[1] == today - timedelta(days=5) else 0
            counted = drawer["expected_cash_vnd"] - short
            finance.close_drawer(session, till, branch.id, counted_cash_vnd=counted,
                                 kept_cash_vnd=min(500_000, counted), payment_count=len(drawer["payments"]),
                                 note="Thối nhầm cho khách" if short else None)
        else:
            action()
    timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_finance_demo(session, owner, date.today())
    print("Demo money added." if added else "Payments already exist; skipped.")


if __name__ == "__main__":
    main()
