"""Services without a fixed price (dental): the front desk enters the price with each booking."""

from __future__ import annotations

import pytest

from scripts import dental_menu
from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import Service
from spa.services import bookings, calendar, catalog, employees
from tests.conftest import vn
from tests.test_booking_engine import DAY, book


@pytest.fixture
def filling(world):
    service = catalog.create_service(world.session, world.owner, code="TRAM", name="Trám răng", category="dental",
                                     duration_minutes=30, price_varies=True, price_vnd=999, price_note="300.000 – 500.000đ",
                                     resource_types=[])
    employees.set_skills(world.session, world.owner, world.employees["Hoa"].id, [(service.id, 1)])
    return service


def test_the_desk_enters_the_price_when_booking_or_later(world, filling):
    assert filling.price_vnd == 0  # no fixed price
    desk = world.ctx_for("receptionist", world.employees["Lan"])
    assert book(world, vn(9), service=filling, ctx=desk, price_vnd=450_000).price_vnd == 450_000
    later = book(world, vn(10), customer=1, service=filling, ctx=desk)
    assert later.price_vnd == 0
    priced = bookings.set_price(world.session, desk, later.id, 350_000)
    assert priced.price_vnd == 350_000 and priced.version == 2
    assert [h["price_vnd"] for h in bookings.history(world.session, world.owner, later.id) if h["label"] == "Nhập giá"] == [350_000]
    view = {b["id"]: b for b in calendar.day_view(world.session, desk, branch_id=world.branch_id, day=DAY)["bookings"]}
    assert view[later.id]["price_varies"] and view[later.id]["price_note"] == "300.000 – 500.000đ"


def test_a_fixed_price_stays_fixed(world):
    with pytest.raises(InvalidRequest) as exc:
        book(world, vn(9), price_vnd=1)
    assert exc.value.code == "price_is_fixed"
    with pytest.raises(InvalidRequest) as exc:
        bookings.set_price(world.session, world.owner, book(world, vn(9)).id, 1)
    assert exc.value.code == "price_is_fixed"


def test_a_visit_is_not_done_without_a_price(world, filling, clock):
    booking = book(world, vn(9), service=filling)
    clock.set(vn(9))
    bookings.check_in(world.session, world.owner, booking.id)
    with pytest.raises(Conflict) as exc:
        bookings.complete(world.session, world.owner, booking.id)
    assert exc.value.code == "price_missing"
    done = bookings.complete(world.session, world.owner, booking.id, charged_vnd=0)  # free on purpose
    assert done.status == "completed" and done.charged_vnd == 0
    with pytest.raises(Conflict) as exc:
        bookings.set_price(world.session, world.owner, booking.id, 100_000)
    assert exc.value.code == "price_locked"


def _code(call) -> str:
    with pytest.raises((Conflict, Forbidden)) as exc:
        call()
    return exc.value.code


def test_the_desk_does_not_lower_a_price_already_entered(world, filling, clock):
    s = world.session
    desk, manager = world.ctx_for("receptionist", world.employees["Lan"]), world.ctx_for("manager")
    booking = book(world, vn(9), service=filling, ctx=desk, price_vnd=5_000_000)
    assert bookings.set_price(s, desk, booking.id, 6_000_000).price_vnd == 6_000_000
    for lower in (5_999_999, 1_000_000, 0):
        assert _code(lambda lower=lower: bookings.set_price(s, desk, booking.id, lower)) == "price_lower_needs_manager"
    assert bookings.set_price(s, manager, booking.id, 4_000_000).price_vnd == 4_000_000
    clock.set(vn(9))
    bookings.check_in(s, desk, booking.id)
    assert _code(lambda: bookings.complete(s, desk, booking.id, charged_vnd=1_000_000)) == "discount_needs_manager"
    assert bookings.complete(s, desk, booking.id, charged_vnd=3_600_000).charged_vnd == 3_600_000  # the free 10%


@pytest.mark.parametrize("role", ["receptionist", "accountant"])
def test_only_a_manager_gives_it_for_free(world, filling, clock, role):
    s, ctx = world.session, world.ctx_for(role, world.employees["Lan"])
    booking = book(world, vn(9), service=filling)
    clock.set(vn(9))
    bookings.check_in(s, world.owner, booking.id)
    assert _code(lambda: bookings.complete(s, ctx, booking.id, charged_vnd=0)) == "free_needs_manager"

    def record(who, **price):
        return bookings.record_service(s, who, branch_id=world.branch_id, customer_id=world.customers[0].id,
                                       employee_id=world.employees["Hoa"].id, service_id=filling.id, **price)

    assert _code(lambda: record(ctx, price_vnd=0)) == "free_needs_manager"
    assert _code(lambda: record(world.owner)) == "price_missing"
    assert record(world.owner, price_vnd=0).price_vnd == 0


def test_a_price_entered_when_the_visit_is_done_is_not_lowered_afterwards(world, filling, clock):
    s, desk = world.session, world.ctx_for("receptionist", world.employees["Lan"])
    booking = book(world, vn(9), service=filling, ctx=desk)
    clock.set(vn(9))
    bookings.check_in(s, desk, booking.id)
    done = bookings.complete(s, desk, booking.id, charged_vnd=5_000_000)
    assert (done.price_vnd, done.charged_vnd) == (5_000_000, 5_000_000)
    assert _code(lambda: bookings.set_charged(s, desk, booking.id, 1_000_000)) == "discount_needs_manager"
    assert bookings.set_charged(s, desk, booking.id, 4_500_000).charged_vnd == 4_500_000


def test_whoever_cannot_book_cannot_price(world, filling):
    booking = book(world, vn(9), service=filling)
    with pytest.raises(Forbidden):
        bookings.set_price(world.session, world.ctx_for("technician", world.employees["Hoa"]), booking.id, 1)


def test_a_service_recorded_afterwards_takes_the_price_entered(world, filling, clock):
    clock.set(vn(12))
    done = bookings.record_service(world.session, world.owner, branch_id=world.branch_id, customer_id=world.customers[0].id,
                                   employee_id=world.employees["Hoa"].id, service_id=filling.id, price_vnd=400_000,
                                   discount_vnd=10_000)
    assert (done.price_vnd, done.charged_vnd) == (400_000, 390_000)


def test_customers_are_not_told_zero(world, filling):
    assert "0đ" not in catalog.price_text(filling) and catalog.price_text(world.facial) == "500.000đ"


def test_dental_menu_is_added_once(world):
    added = dental_menu.run(world.session, world.org_id, add=True)
    assert len(added) == len(dental_menu.SERVICES) == len({s[0] for s in added}) == len({s[1] for s in added})
    assert dental_menu.run(world.session, world.org_id, add=True) == []
    rows = {s.code: s for s in world.session.query(Service).filter(Service.category == "dental")}
    assert rows["SU-LAVA"].price_varies and rows["SU-LAVA"].price_note == "8.000.000đ"
    assert not rows["NK-KHAM"].price_varies and rows["NK-KHAM"].price_vnd == 0
