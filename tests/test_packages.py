"""Service packages (gói dịch vụ): price list, selling, using sessions when a booking is completed."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.main import create_app
from spa.models import Booking, InvoiceSetting
from fastapi.testclient import TestClient
from spa.services import bookings, catalog, finance, invoices, packages
from tests.conftest import vn


def _massage(w):
    return catalog.create_service(w.session, w.owner, code="MSG", name="Massage body đá nóng", category="massage",
                                  duration_minutes=60, price_vnd=400_000, resource_types=[])


def _visit(w, clock, service, start, customer=0, employee="Hoa", plan_item_id=None, ctx=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                         service_id=service.id, start_at=start, employee_id=w.employees[employee].id,
                                         idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(booking.end_at)
    return bookings.complete(w.session, ctx or w.owner, booking.id, plan_item_id=plan_item_id)


def test_split_price_adds_up_exactly():
    assert packages.split_price(1_000_000, [("a", 3, 400_000)]) == {"a": [333_334, 333_333, 333_333]}
    # In proportion to list price × sessions: 10 × 400k and 5 × 500k.
    split = packages.split_price(5_200_000, [("m", 10, 400_000), ("f", 5, 500_000)])
    assert sum(split["m"]) + sum(split["f"]) == 5_200_000
    assert (sum(split["m"]), split["f"]) == (3_200_000, [400_000] * 5)
    assert packages.split_price(90, [("a", 2, 0), ("b", 1, 0)]) == {"a": [30, 30], "b": [30]}


def test_new_categories_and_their_vat(world):
    w = world
    massage = _massage(w)
    exam = catalog.create_service(w.session, w.owner, code="KHAM", name="Khám tổng quát", category="medical",
                                  duration_minutes=30, price_vnd=300_000, resource_types=[])
    setting = InvoiceSetting(vat_dental="KCT", vat_spa="8", vat_aesthetic="10", vat_other="10")
    assert invoices.vat_rate_for(massage, setting) == "8"
    assert invoices.vat_rate_for(exam, setting) == "KCT"
    with pytest.raises(InvalidRequest):
        catalog.create_service(w.session, w.owner, code="X", name="X", category="yoga", duration_minutes=30,
                               resource_types=[])


def test_package_price_list_owner_only(world):
    w = world
    massage = _massage(w)
    with pytest.raises(Forbidden):
        packages.create_package(w.session, w.ctx_for("manager"), code="G10", name="Gói 10 buổi massage",
                                price_vnd=3_500_000, items=[{"service_id": massage.id, "sessions": 10}])
    with pytest.raises(InvalidRequest) as err:
        packages.create_package(w.session, w.owner, code="BIG", name="Quá nhiều", price_vnd=1,
                                items=[{"service_id": massage.id, "sessions": 40}, {"service_id": w.facial.id, "sessions": 11}])
    assert err.value.code == "package_too_many_sessions"
    pkg = packages.create_package(w.session, w.owner, code="G10", name="Gói 10 buổi massage", price_vnd=3_500_000,
                                  valid_days=90, items=[{"service_id": massage.id, "sessions": 10}])
    with pytest.raises(Conflict):
        packages.create_package(w.session, w.owner, code="G10", name="Trùng mã", price_vnd=1,
                                items=[{"service_id": massage.id, "sessions": 1}])
    [row] = packages.list_packages(w.session, w.ctx_for("receptionist"))
    assert row["sessions"] == 10 and row["list_value_vnd"] == 4_000_000 and row["saving_vnd"] == 500_000
    packages.update_package(w.session, w.owner, pkg.id, items=None, is_active=False)
    assert packages.list_packages(w.session, w.owner) == []
    assert len(packages.list_packages(w.session, w.owner, include_inactive=True)) == 1


def test_sell_use_sessions_and_money(world, clock):
    w = world
    clock.set(vn(8))
    massage = _massage(w)
    pkg = packages.create_package(w.session, w.owner, code="COMBO", name="Combo massage + da", price_vnd=4_000_000,
                                  valid_days=30, items=[{"service_id": massage.id, "sessions": 5},
                                                        {"service_id": w.facial.id, "sessions": 2}])
    employees_skills = [(w.facial.id, 2), (w.laser.id, 1), (massage.id, 2)]
    from spa.services import employees
    employees.set_skills(w.session, w.owner, w.employees["Hoa"].id, employees_skills)
    front = w.ctx_for("receptionist", w.employees["Lan"])
    tech = w.ctx_for("technician", w.employees["Hoa"])

    # Front desk may give up to 10% off; more needs a manager.
    with pytest.raises(Forbidden):
        packages.sell(w.session, front, branch_id=w.branch_id, customer_id=w.customers[0].id, package_id=pkg.id,
                      price_vnd=3_000_000)
    with pytest.raises(Forbidden):
        packages.sell(w.session, tech, branch_id=w.branch_id,
                      customer_id=w.customers[0].id, package_id=pkg.id)
    plan = packages.sell(w.session, front, branch_id=w.branch_id, customer_id=w.customers[0].id, package_id=pkg.id,
                         price_vnd=3_800_000)
    view = finance.get_plan(w.session, w.owner, plan.id)
    assert view["status"] == "accepted" and view["package_id"] == pkg.id
    assert view["expires_on"] == date(2027, 1, 12)  # 30 days counting the day of sale
    assert len(view["items"]) == 7 and view["value_vnd"] == 3_800_000
    assert [i["description"] for i in view["items"][:2]] == ["Buổi 1/5", "Buổi 2/5"]

    # Pays up front: prepaid, nothing owed yet.
    finance.record_payment(w.session, front, branch_id=w.branch_id, customer_id=w.customers[0].id,
                           amount_vnd=3_800_000, method="cash", plan_id=plan.id)
    assert finance.balances(w.session, w.org_id, [w.customers[0].id])[w.customers[0].id]["balance"] == -3_800_000

    left = packages.sessions_left(w.session, front, w.customers[0].id, service_id=massage.id)
    assert [(r["left"], r["total"], r["is_package"]) for r in left] == [(5, 5, True)]

    # The technician completes their own visit using a session: the booking costs what the session is worth.
    booking = _visit(w, clock, massage, vn(10), plan_item_id=left[0]["next_item_id"], ctx=tech)
    assert booking.status == "completed" and booking.charged_vnd == left[0]["next_amount_vnd"]
    left = packages.sessions_left(w.session, front, w.customers[0].id, service_id=massage.id)
    assert left[0]["left"] == 4
    balance = finance.balances(w.session, w.org_id, [w.customers[0].id])[w.customers[0].id]
    assert balance["charged"] == booking.charged_vnd and balance["balance"] == booking.charged_vnd - 3_800_000

    # A session of another service, another customer's session, a used one: refused, nothing changes.
    facial_left = packages.sessions_left(w.session, front, w.customers[0].id, service_id=w.facial.id)[0]
    with pytest.raises(Conflict) as err:
        _visit(w, clock, massage, vn(12), plan_item_id=facial_left["next_item_id"])
    assert err.value.code == "plan_item_other_service"
    stuck = w.session.query(Booking).filter(Booking.start_at == vn(12)).one()
    assert stuck.status == "checked_in"
    with pytest.raises(NotFound):
        _visit(w, clock, massage, vn(14), customer=1, plan_item_id=left[0]["next_item_id"])
    with pytest.raises(InvalidRequest):
        bookings.complete(w.session, w.owner, stuck.id, charged_vnd=1, plan_item_id=left[0]["next_item_id"])


def test_expired_package_refused_until_extended(world, clock):
    w = world
    clock.set(vn(8))
    massage = _massage(w)
    from spa.services import employees
    employees.set_skills(w.session, w.owner, w.employees["Hoa"].id, [(massage.id, 2)])
    pkg = packages.create_package(w.session, w.owner, code="G3", name="Gói 3 buổi", price_vnd=1_000_000,
                                  valid_days=1, items=[{"service_id": massage.id, "sessions": 3}])
    plan = packages.sell(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, package_id=pkg.id)
    assert plan.expires_on == date(2026, 12, 14)
    from spa.services import shifts
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=15),
                                               "end_at": vn(17, day=15)}])
    item_id = packages.sessions_left(w.session, w.owner, w.customers[0].id)[0]["next_item_id"]
    with pytest.raises(Conflict) as err:
        _visit(w, clock, massage, vn(10, day=15), plan_item_id=item_id)
    assert err.value.code == "package_expired"
    assert packages.sessions_left(w.session, w.owner, w.customers[0].id)[0]["expired"] is True
    with pytest.raises(Forbidden):
        finance.update_plan(w.session, w.ctx_for("receptionist"), plan.id, expires_on=date(2027, 1, 31))
    finance.update_plan(w.session, w.owner, plan.id, expires_on=date(2027, 1, 31))
    booking = w.session.query(Booking).filter(Booking.start_at == vn(10, day=15)).one()
    bookings.complete(w.session, w.owner, booking.id, plan_item_id=item_id)
    assert packages.sessions_left(w.session, w.owner, w.customers[0].id)[0]["left"] == 2


def test_package_api(world):
    w = world
    massage = _massage(w)
    client = TestClient(create_app())
    login = client.post("/api/v1/auth/login", json={"email": "owner@spa.test", "password": "Spa-test-pass-26"})
    client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    res = client.post("/api/v1/packages", json={"code": "G5", "name": "Gói 5 buổi", "price_vnd": 1_800_000,
                                                "items": [{"service_id": massage.id, "sessions": 5}]})
    assert res.status_code == 201, res.text
    pkg = res.json()
    res = client.post("/api/v1/finance/packages/sell", json={"branch_id": w.branch_id, "customer_id": w.customers[0].id,
                                                            "package_id": pkg["id"]})
    assert res.status_code == 201, res.text
    assert res.json()["value_vnd"] == 1_800_000
    res = client.get(f"/api/v1/finance/customers/{w.customers[0].id}/sessions", params={"branch_id": w.branch_id})
    assert res.status_code == 200 and res.json()[0]["left"] == 5
