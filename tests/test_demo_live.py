"""scripts/demo_live.py: the demo data that keeps moving. It must stay off real data and never add anything twice."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select

from spa import timeutil
from spa.models import (
    Attendance,
    AutomationRun,
    Booking,
    Branch,
    CashClosing,
    Customer,
    Expense,
    GoodsReceipt,
    LeaveRequest,
    Organization,
    Payment,
    Shift,
    StockMovement,
    User,
)
from spa.services import automation, bookings, catalog, customers, employees, finance, setup
from spa.tenancy import resolve_context

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import demo_live, seed_stock  # noqa: E402

from .conftest import vn  # noqa: E402

DAYS = ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17")


@pytest.fixture
def demo(session, clock):
    """A small spa like the one of seed_demo.py: two branches, one set of codes, no data yet."""
    ids = setup.bootstrap(session, organization_name="Danama", branch_name="Danama", timezone="Asia/Ho_Chi_Minh",
                          owner_email=demo_live.OWNER_EMAIL, owner_name="Chủ spa", owner_password="Demo-spa-2026")
    owner = resolve_context(session, ids["user_id"], None)
    danama = ids["branch_id"]
    apec = setup.create_branch(session, owner, name="APEC", timezone="Asia/Ho_Chi_Minh", address=None, phone=None,
                               business_models=["dental"]).id
    facial = catalog.create_service(session, owner, code="FACIAL", name="Chăm sóc da", category="spa", duration_minutes=60,
                                    buffer_minutes=15, price_vnd=500_000, resource_types=["room"])
    scale = catalog.create_service(session, owner, code="SCALE", name="Lấy cao răng", category="dental", duration_minutes=30,
                                   buffer_minutes=10, price_vnd=300_000, resource_types=["dental_chair"])
    for branch, kind in ((danama, "room"), (danama, "dental_chair"), (apec, "dental_chair")):
        for n in (1, 2):
            catalog.create_resource(session, owner, branch_id=branch, name=f"{kind} {n}", resource_type=kind)
    for branch, code, name, department, service in (
            (danama, "KTV01", "Hoa", "technician", facial), (danama, "BS01", "BS. Minh", "doctor", scale),
            (danama, "LT01", "Thảo", "reception", None), (apec, "BS02", "BS. An", "doctor", scale),
            (apec, "LT02", "Vy", "reception", None)):
        e = employees.create_employee(session, owner, branch_id=branch, code=code, full_name=name, department=department)
        if service is not None:
            employees.set_skills(session, owner, e.id, [(service.id, 2)])
    for n in range(5):
        customers.create_customer(session, owner, full_name=f"Khách mẫu {n}", phone=f"090123456{n}", source="zalo", branch_id=danama)
    seed_stock.add_stock_demo(session, owner, date(2026, 12, 14))
    for branch, role in ((danama, "cashier"), (danama, "receptionist"), (apec, "receptionist")):
        setup.create_staff_account(session, owner, email=f"{role}.{branch[:4]}@spa.demo", full_name=role, role=role,
                                   password="Demo-spa-2026", branch_id=branch, employee_id=None)
    timeutil.set_clock(clock)
    # Made until last night, so that each test plays only the days it is about.
    automation.once(session, owner.organization_id, demo_live.KEY, "day:2026-12-13")
    session.commit()
    return owner, danama, apec


def _count(session, model, *where) -> int:
    return session.execute(select(func.count(model.id)).where(*where)).scalar_one()


def _everything(session) -> dict[str, int]:
    session.expire_all()
    return {m.__name__: _count(session, m) for m in (Booking, Payment, Expense, CashClosing, GoodsReceipt, StockMovement,
                                                     Attendance, LeaveRequest, Customer, Shift)}


def test_it_refuses_anything_but_the_demo(session, demo, monkeypatch):
    owner, _, _ = demo
    assert demo_live.demo_owner(session).organization_id == owner.organization_id
    monkeypatch.delenv("DEMO_LIVE", raising=False)
    assert not demo_live.allowed()
    monkeypatch.setenv("DEMO_LIVE", "true")
    monkeypatch.setattr(demo_live.settings, "ENVIRONMENT", "production")
    assert not demo_live.allowed()
    monkeypatch.setattr(sys, "argv", ["demo_live.py", "--once"])
    assert demo_live.main() == 2
    monkeypatch.setattr(demo_live.settings, "ENVIRONMENT", "development")
    assert demo_live.allowed()

    # The switch left on by mistake on a real spa: another owner, or a second organization.
    user = session.execute(select(User).where(User.email == demo_live.OWNER_EMAIL)).scalar_one()
    user.email = "chu@spa-that.vn"
    session.commit()
    before = _everything(session)
    assert demo_live.demo_owner(session) is None
    assert demo_live.main() == 2
    assert _everything(session) == before
    user.email = demo_live.OWNER_EMAIL
    session.add(Organization(name="Spa khác"))
    session.commit()
    assert demo_live.demo_owner(session) is None


def test_every_day_brings_new_data_in_both_branches(session, demo, clock):
    owner, danama, apec = demo
    clock.set(vn(22, 30, day=15))
    assert demo_live.catch_up(session, owner) > 0
    zone = timeutil.zone("Asia/Ho_Chi_Minh")
    for branch in (danama, apec):
        def days(model, column, branch=branch, **where):
            rows = session.execute(select(column).where(model.branch_id == branch, *(getattr(model, k) == v for k, v in where.items())))
            return {at.astimezone(zone).date().isoformat() for (at,) in rows}
        assert set(DAYS[:2]) <= days(Payment, Payment.received_at)
        assert set(DAYS[:2]) <= days(CashClosing, CashClosing.closed_at)
        assert set(DAYS[:2]) <= days(Booking, Booking.start_at, status="completed")
        assert _count(session, StockMovement, StockMovement.branch_id == branch, StockMovement.quantity_milli < 0) > 0
        assert finance.closings(session, owner, branch)[0]["payment_count"] > 0
    assert _count(session, Attendance, Attendance.method == "device") > 0
    # Bookings and shifts are already there for the days to come.
    assert _count(session, Booking, Booking.status == "confirmed", Booking.start_at > clock()) > 0
    assert _count(session, Shift, Shift.start_at > clock() + timedelta(days=20)) > 0
    # Nothing was paid twice, and nothing was paid before the work was done.
    paid = session.execute(select(Payment.booking_id, func.count(Payment.id)).where(Payment.booking_id.is_not(None))
                           .group_by(Payment.booking_id)).all()
    assert paid and all(n == 1 for _, n in paid)
    for payment, booking in session.execute(select(Payment, Booking).join(Booking, Booking.id == Payment.booking_id)):
        assert booking.status == "completed" and payment.received_at >= booking.end_at


def test_a_second_run_adds_nothing(session, demo, clock):
    owner, _, _ = demo
    clock.set(vn(15, 0, day=15))
    demo_live.catch_up(session, owner)
    before = _everything(session)
    assert demo_live.catch_up(session, owner) == 0  # a restart
    assert _everything(session) == before
    assert timeutil.now() == clock()  # the clock is given back

    # It then goes on minute by minute, as the loop does.
    since, refused, happened = clock(), set(), 0
    for _ in range(12):
        clock.advance(minutes=30)
        happened += demo_live.catch_up(session, owner, since=since, refused=refused)
        since = clock()
    assert happened > 0
    after = _everything(session)
    assert demo_live.catch_up(session, owner) == 0
    assert _everything(session) == after


def test_what_a_tester_does_is_left_alone(session, demo, clock):
    owner, danama, _ = demo
    clock.set(vn(12, 0, day=15))
    demo_live.catch_up(session, owner)
    coming = session.execute(select(Booking).where(Booking.branch_id == danama, Booking.status == "confirmed",
                                                   Booking.start_at > clock() + timedelta(hours=1))
                             .order_by(Booking.start_at)).scalars().all()
    cancelled = coming[0]
    bookings.cancel(session, owner, cancelled.id, "Người thử hủy")
    mine, _ = bookings.create_booking(session, owner, branch_id=danama, customer_id=cancelled.customer_id,
                                      service_id=cancelled.service_id, start_at=cancelled.start_at,
                                      employee_id=cancelled.employee_id, idempotency_key="nguoi-thu-0001")
    clock.set(vn(22, 0, day=16))
    demo_live.catch_up(session, owner)
    session.expire_all()
    assert session.get(Booking, cancelled.id).status == "cancelled"
    mine = session.get(Booking, mine.id)
    assert mine.status == "confirmed"
    assert not session.execute(select(Payment.id).where(Payment.booking_id == mine.id)).first()


def test_days_switched_off_are_played_back(session, demo, clock):
    owner, danama, apec = demo
    clock.set(vn(22, 0, day=14))
    demo_live.catch_up(session, owner)
    clock.set(vn(9, 0, day=18))
    demo_live.catch_up(session, owner)
    zone = timeutil.zone("Asia/Ho_Chi_Minh")
    for branch in (danama, apec):
        closed = [c.closed_at.astimezone(zone).date().isoformat() for c in session.execute(
            select(CashClosing).where(CashClosing.branch_id == branch).order_by(CashClosing.closed_at)).scalars()]
        assert [d for d in closed if d >= DAYS[0]] == list(DAYS)  # once a day, none missing
    # Old days do not ring the bell.
    from spa.models import StaffNotification  # noqa: PLC0415

    assert not _count(session, StaffNotification, StaffNotification.read_at.is_(None),
                      StaffNotification.created_at < clock() - timedelta(hours=3),
                      StaffNotification.created_at > vn(22, 0, day=14))


def test_a_branch_without_any_past_first_catches_up_with_the_other(session, demo, clock, monkeypatch):
    """Demo data made before this script: one branch counted its drawer last night, the other never sold anything."""
    owner, danama, apec = demo
    session.execute(delete(AutomationRun).where(AutomationRun.key == demo_live.KEY))
    clock.set(vn(21, 0, day=13))
    finance.close_drawer(session, owner, danama, counted_cash_vnd=0, kept_cash_vnd=0, payment_count=0, note="Đếm lại")
    clock.set(vn(12, 0, day=14))
    branches = {b.id: b for b in session.execute(select(Branch)).scalars()}
    assert demo_live.start_day(session, branches[danama], date(2026, 12, 14)) == date(2026, 12, 14)
    assert demo_live.start_day(session, branches[apec], date(2026, 12, 14)) == date(2026, 12, 1)
    # Two days instead of thirteen, for the time this takes.
    monkeypatch.setattr(demo_live, "start_day", lambda _, b, today: today if b.id == danama else today - timedelta(days=2))
    demo_live.catch_up(session, owner)
    first = dict(session.execute(select(Payment.branch_id, func.min(Payment.received_at)).group_by(Payment.branch_id)).all())
    assert first[apec] < vn(0, 0, day=13) and first[danama] > vn(0, 0, day=14)
    assert _count(session, GoodsReceipt, GoodsReceipt.branch_id == apec, GoodsReceipt.invoice_no == "DK261212") == 1


def test_the_past_of_a_new_demo(session, demo, clock):
    """What seed_demo.py asks for before its money and stock steps: visits only, and dates that make sense."""
    owner, danama, apec = demo
    made = demo_live.add_history(session, owner, date(2026, 12, 14))
    assert made > 0
    assert _count(session, Booking, Booking.branch_id == danama, Booking.status == "completed") > 10
    assert _count(session, Booking, Booking.branch_id == apec) == 0
    assert _count(session, Payment) == 0 and _count(session, CashClosing) == 0
    assert not _count(session, Booking, Booking.start_at >= vn(0, 0, day=14))
    demo_live.settle_customer_dates(session)
    for customer, first in session.execute(select(Customer, func.min(Booking.created_at)).join(
            Booking, Booking.customer_id == Customer.id).group_by(Customer.id)):
        assert customer.created_at <= first
