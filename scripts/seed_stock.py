"""Demo money and goods going out: suppliers and a lab, materials with standard usage per service, goods
received two months ago, the usage of every visit since, lab orders, a month of expenses and fixed costs.

    python scripts/seed_stock.py      # adds to an existing demo database (seed_demo.py calls it too)

Runs after seed_finance.py and goes through the real code with the clock set back, so stock on hand,
usage over 30 days and what is owed to each supplier are what they would have been. Shows:
- gloves running low, a composite lot expiring soon, sutures used but never received (negative stock);
- implants received with serial numbers, the one placed traced to the patient;
- a crown at the lab past its due date, one back waiting to be fitted, one fitted after a remake;
- rent paid, internet past due, electricity due soon; a supplier partly paid; petty cash spent today.
Expenses in the past are transfers or card (the past drawers are already closed). Skipped if the spa
already has suppliers.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from math import ceil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import (  # noqa: E402
    Booking,
    Branch,
    Customer,
    Membership,
    Service,
    Supplier,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.services import expenses, inventory  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

MATERIALS = [  # code, name, unit, category, track lots, minimum
    ("GANG", "Găng tay y tế", "đôi", "consumable", False, 100),
    ("KHAU", "Khẩu trang y tế", "cái", "consumable", False, 100),
    ("TE", "Thuốc tê Lidocaine 2%", "ống", "drug", False, 20),
    ("COMP", "Composite A2", "tuýp", "consumable", False, 3),
    ("ETCH", "Keo dán + etching", "lọ", "consumable", False, 1),
    ("CHI", "Chỉ khâu tự tiêu", "sợi", "consumable", False, 5),
    ("IMPL", "Trụ Implant Straumann", "trụ", "implant", True, 2),
    ("MAC", "Bộ mắc cài kim loại", "bộ", "orthodontic", False, 2),
    ("SERUM", "Serum HA chăm sóc da", "lọ", "consumable", False, 3),
    ("GEL", "Gel tẩy trắng răng", "ống", "consumable", False, 4),
]
COSTS = {"GANG": 2_500, "KHAU": 800, "TE": 18_000, "COMP": 395_000, "ETCH": 250_000, "SERUM": 320_000, "GEL": 150_000}
NORMS = {  # service code -> {material code: quantity}
    "FACIAL": {"GANG": 1, "SERUM": 0.1},
    "LASER": {"GANG": 1},
    "MASSAGE": {"GANG": 1},
    "WHITEN": {"GANG": 1, "KHAU": 1, "GEL": 1},
    "SCALE": {"GANG": 1, "KHAU": 1},
    "FILLING": {"GANG": 1, "KHAU": 1, "TE": 1, "COMP": 0.2, "ETCH": 0.05},
    "IMPLANT": {"GANG": 2, "KHAU": 2, "TE": 2, "IMPL": 1, "CHI": 1},
    "CTSCAN": {"GANG": 1},
    "BRACES": {"GANG": 1, "KHAU": 1, "MAC": 1},
    "CROWN": {"GANG": 1, "KHAU": 1, "TE": 1},
}


def add_stock_demo(session, owner, today: date) -> bool:
    if session.execute(select(Supplier.id).where(Supplier.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    tz = timeutil.zone(branch.timezone)

    def at(days: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=days), datetime.min.time(), tz).replace(hour=hour, minute=minute)

    def clock(when: datetime) -> None:
        timeutil.set_clock(lambda: when.astimezone(timeutil.zone("UTC")))

    front_user = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == owner.organization_id, Membership.role == "receptionist")).scalars().first()
    front = resolve_context(session, front_user.id, owner.organization_id) if front_user else owner

    clock(at(-70, 9))
    dealer = expenses.create_supplier(session, owner, name="Vật tư Nha khoa Phương Nam", kind="material",
                                      phone="0283 812 4567", note="Giao trong ngày, công nợ 30 ngày")
    implants = expenses.create_supplier(session, owner, name="Straumann Việt Nam", kind="material",
                                        phone="0283 911 2233")
    lab = expenses.create_supplier(session, owner, name="Labo Răng Sứ Sài Gòn", kind="lab", phone="0909 456 789",
                                   note="Hẹn trả 5–7 ngày")
    mats = {code: inventory.create_material(session, owner, code=code, name=name, unit=unit, category=category,
                                            track_lots=lots, min_stock=minimum)
            for code, name, unit, category, lots, minimum in MATERIALS}
    services = {s.code: s for s in session.execute(select(Service).where(
        Service.organization_id == owner.organization_id)).scalars()}
    for code, norm in NORMS.items():
        if code in services:
            inventory.set_norms(session, owner, services[code].id,
                                [{"material_id": mats[m].id, "quantity": q} for m, q in norm.items()])

    def line(code, quantity, cost, lot=None, expiry=None):
        return {"material_id": mats[code].id, "quantity": quantity, "unit_cost_vnd": cost, "lot_no": lot,
                "expiry_day": expiry}

    inventory.receive_goods(session, front, branch_id=branch.id, supplier_id=dealer.id, invoice_no="0004512", lines=[
        line("GANG", 150, 2_500), line("KHAU", 300, 800), line("TE", 50, 18_000, "LD2407", today + timedelta(days=300)),
        line("COMP", 2, 380_000, "C2311", today + timedelta(days=20)),
        line("COMP", 3, 395_000, "C2405", today + timedelta(days=400)), line("ETCH", 2, 250_000),
        line("SERUM", 6, 320_000, "HA0912", today + timedelta(days=180)), line("GEL", 10, 150_000),
        line("MAC", 4, 1_200_000)])
    clock(at(-45, 10))
    inventory.receive_goods(session, owner, branch_id=branch.id, supplier_id=implants.id, invoice_no="SV-88123", lines=[
        line("IMPL", 1, 6_500_000, f"SN-0938{n}", today + timedelta(days=900)) for n in range(1, 5)])
    clock(at(-12, 15))
    inventory.receive_goods(session, front, branch_id=branch.id, supplier_id=dealer.id, invoice_no="0004650",
                            lines=[line("KHAU", 100, 800), line("TE", 20, 18_000, "LD2410", today + timedelta(days=330))])

    # Another delivery for this month's visits made by demo_live.py: exactly what they use up.
    needed: dict[str, float] = {}
    for (code,) in session.execute(select(Service.code).join(Booking, Booking.service_id == Service.id).where(
            Booking.branch_id == branch.id, Booking.status == "completed", Booking.idempotency_key.startswith("live-"))):
        for material, quantity in NORMS.get(code, {}).items():
            needed[material] = needed.get(material, 0) + quantity
    if needed:
        clock(at(min(-today.day, -26), 14))
        inventory.receive_goods(session, front, branch_id=branch.id, supplier_id=dealer.id, invoice_no="0004588", lines=[
            line(code, ceil(quantity), COSTS[code]) for code, quantity in sorted(needed.items())])

    # Every visit and plan line done in the last month takes its standard usage, at the time it was done.
    since = at(-65, 0)
    linked = {b for (b,) in session.execute(select(TreatmentPlanItem.booking_id).where(
        TreatmentPlanItem.booking_id.is_not(None)))}
    work: list[tuple[datetime, dict]] = []
    for b in session.execute(select(Booking).where(Booking.branch_id == branch.id, Booking.status == "completed",
                                                   Booking.end_at >= since)).scalars():
        if b.id not in linked:
            work.append((b.end_at, {"service_id": b.service_id, "factor": 1, "booking_id": b.id,
                                    "customer_id": b.customer_id}))
    for item, plan in session.execute(select(TreatmentPlanItem, TreatmentPlan).join(
            TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
            TreatmentPlan.branch_id == branch.id, TreatmentPlanItem.status == "done",
            TreatmentPlanItem.service_id.is_not(None), TreatmentPlanItem.done_at >= since)):
        work.append((item.done_at, {"service_id": item.service_id, "factor": item.quantity, "plan_item_id": item.id,
                                    "booking_id": item.booking_id, "customer_id": plan.customer_id}))
    for when, kwargs in sorted(work, key=lambda w: w[0]):
        clock(when)
        inventory.consume_for_service(session, organization_id=owner.organization_id, branch_id=branch.id,
                                      user_id=owner.user_id, **kwargs)
        session.commit()
    # Gloves for cleaning and the waiting room, without a service.
    clock(at(-3, 18))
    inventory.use_manually(session, front, branch_id=branch.id, material_id=mats["GANG"].id, quantity=40,
                           note="Vệ sinh phòng, khu chờ")
    # Monthly count: two masks missing.
    clock(at(-1, 19))
    masks = inventory.on_hand(session, branch.id, mats["KHAU"].id) / 1000
    inventory.count_stock(session, owner, branch_id=branch.id, material_id=mats["KHAU"].id, counted=masks - 2,
                          note="Kiểm kê cuối tuần, thiếu 2 cái")

    # Lab work.
    people = session.execute(select(Customer).where(Customer.organization_id == owner.organization_id)
                             .order_by(Customer.created_at)).scalars().all()
    clock(at(-9, 11))
    inventory.create_lab_order(session, owner, branch_id=branch.id, supplier_id=lab.id, customer_id=people[2].id,
                                      description="Mão sứ Zirconia", tooth="21", shade="A2",
                                      due_day=today - timedelta(days=2), cost_vnd=1_200_000)
    clock(at(-6, 10))
    back = inventory.create_lab_order(session, owner, branch_id=branch.id, supplier_id=lab.id, customer_id=people[3].id,
                                      description="Cầu răng sứ 3 đơn vị", tooth="35-37", shade="A3",
                                      due_day=today - timedelta(days=1), cost_vnd=3_300_000)
    clock(at(-1, 16))
    inventory.receive_lab_order(session, owner, back.id)
    clock(at(-20, 10))
    first = inventory.create_lab_order(session, owner, branch_id=branch.id, supplier_id=lab.id, customer_id=people[4].id,
                                       description="Mão sứ kim loại", tooth="46", shade="A3.5",
                                       due_day=today - timedelta(days=14), cost_vnd=800_000)
    clock(at(-14, 15))
    inventory.receive_lab_order(session, owner, first.id)
    clock(at(-13, 10))
    redo = inventory.remake_lab_order(session, owner, first.id, reason="Lệch màu so với răng bên cạnh",
                                      due_day=today - timedelta(days=8))
    clock(at(-8, 14))
    inventory.receive_lab_order(session, owner, redo.id)
    clock(at(-7, 10))
    inventory.fit_lab_order(session, owner, redo.id)

    # Expenses and fixed monthly costs.
    month = f"{today.year:04d}-{today.month:02d}"
    rent = expenses.create_recurring(session, owner, branch_id=branch.id, name="Thuê mặt bằng", category="rent",
                                     amount_vnd=25_000_000, day_of_month=5)
    expenses.create_recurring(session, owner, branch_id=branch.id, name="Internet + tổng đài", category="utilities",
                              amount_vnd=650_000, day_of_month=10)
    expenses.create_recurring(session, owner, branch_id=branch.id, name="Tiền điện", category="utilities",
                              amount_vnd=4_800_000, day_of_month=min(today.day + 2, 28))
    paid = [
        (-27, "salary", "Lương tháng trước", 68_000_000, "bank_transfer", None, None),
        (-25, "marketing", "Quảng cáo Facebook", 6_000_000, "card", None, None),
        (-18, "maintenance", "Bảo trì ghế nha số 2", 1_500_000, "bank_transfer", None, None),
        (-10, "supplier", "Trả tiền hàng HĐ 0004512", 5_000_000, "bank_transfer", dealer.id, None),
        (-7, "supplier", "Trả tiền labo", 800_000, "bank_transfer", lab.id, None),
        (-4, "marketing", "Quảng cáo Google", 3_500_000, "card", None, None),
        (-2, "bank_fee", "Phí cà thẻ tháng", 420_000, "bank_transfer", None, None),
    ]
    rent_day = today.replace(day=5)
    if rent_day <= today:
        paid.append(((rent_day - today).days, "rent", f"Thuê mặt bằng tháng {today.month}/{today.year}", 25_000_000,
                     "bank_transfer", None, rent.id))
    for days, category, description, amount, method, supplier_id, recurring_id in sorted(paid):
        clock(at(days, 10))
        expenses.record_expense(session, owner, branch_id=branch.id, category=category, description=description,
                                amount_vnd=amount, method=method, supplier_id=supplier_id, recurring_id=recurring_id,
                                period=month if recurring_id else None,
                                reference=f"FT{abs(days):02d}{amount % 997}" if method == "bank_transfer" else None)
    clock(at(0, 9, 30))
    expenses.record_expense(session, front, branch_id=branch.id, category="supplies",
                            description="Nước uống, khăn giấy cho khu chờ", amount_vnd=180_000, method="cash")
    timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_stock_demo(session, owner, date.today())
    print("Demo stock and expenses added." if added else "Suppliers already exist; skipped.")


if __name__ == "__main__":
    main()
