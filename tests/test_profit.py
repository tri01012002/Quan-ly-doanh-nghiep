from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Forbidden, InvalidRequest
from spa.models import Booking
from spa.services import bookings, catalog, commissions, daily_report, expenses, finance, inventory, profit
from tests.conftest import vn

DAY = date(2026, 12, 14)
PREV = date(2026, 12, 13)


def _scenario(w, clock):
    """Dec 13: a 5.000.000đ plan line done. Dec 14: a facial sold 20% off, a filling that loses money,
    quotes mostly declined, rent and an unpaid internet bill."""
    clock.set(vn(8, day=13))
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10)
    dealer = expenses.create_supplier(w.session, w.owner, name="Đại lý")
    lab = expenses.create_supplier(w.session, w.owner, name="Labo", kind="lab")
    gloves = inventory.create_material(w.session, w.owner, code="GANG", name="Găng", unit="đôi")
    composite = inventory.create_material(w.session, w.owner, code="COMP", name="Composite", unit="tuýp")
    inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id, lines=[
        {"material_id": gloves.id, "quantity": 100, "unit_cost_vnd": 2_000},
        {"material_id": composite.id, "quantity": 5, "unit_cost_vnd": 400_000}])
    filling = catalog.create_service(w.session, w.owner, code="FILL", name="Trám răng", category="dental",
                                     duration_minutes=30, price_vnd=300_000, resource_types=[])
    inventory.set_norms(w.session, w.owner, w.facial.id, [{"material_id": gloves.id, "quantity": 2}])
    inventory.set_norms(w.session, w.owner, filling.id, [{"material_id": composite.id, "quantity": 1}])

    old = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                              title="Gói chăm sóc", items=[{"service_id": w.facial.id, "unit_price_vnd": 5_000_000}])
    finance.accept_plan(w.session, w.owner, old.id)
    finance.complete_item(w.session, w.owner, finance.get_plan(w.session, w.owner, old.id)["items"][0]["id"],
                          employee_id=w.employees["Hoa"].id)

    clock.set(vn(8))
    rent = expenses.create_recurring(w.session, w.owner, branch_id=w.branch_id, name="Thuê", category="rent",
                                     amount_vnd=31_000_000, day_of_month=5)
    expenses.create_recurring(w.session, w.owner, branch_id=w.branch_id, name="Internet", category="utilities",
                              amount_vnd=310_000, day_of_month=10)
    expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="rent", description="Thuê tháng 12",
                            amount_vnd=31_000_000, method="bank_transfer", recurring_id=rent.id,
                            paid_on=date(2026, 12, 5))
    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               title="Trám", items=[{"service_id": filling.id}])
    finance.accept_plan(w.session, w.owner, plan.id)
    item_id = finance.get_plan(w.session, w.owner, plan.id)["items"][0]["id"]
    finance.complete_item(w.session, w.owner, item_id, employee_id=w.employees["Hoa"].id)
    order = inventory.create_lab_order(w.session, w.owner, branch_id=w.branch_id, supplier_id=lab.id,
                                       customer_id=w.customers[0].id, description="Mẫu", due_day=DAY,
                                       cost_vnd=100_000, plan_item_id=item_id)
    inventory.receive_lab_order(w.session, w.owner, order.id)
    for n in range(3):  # three quotes declined
        declined = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                       title=f"Báo giá {n}", items=[{"service_id": filling.id}],
                                       doctor_employee_id=w.employees["Hoa"].id)
        finance.cancel_plan(w.session, w.owner, declined.id, "Giá cao")

    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         service_id=w.facial.id, start_at=vn(10), employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    clock.set(vn(10))
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(vn(11, 15))
    bookings.complete(w.session, w.owner, booking.id, charged_vnd=400_000)
    return filling


def test_profit_and_loss_of_a_day(world, clock):
    w = world
    filling = _scenario(w, clock)
    # A crown received from the lab but not fitted yet: work in progress, not a cost of today.
    crown = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[2].id,
                                title="Bọc sứ", items=[{"service_id": filling.id, "unit_price_vnd": 3_000_000}])
    finance.accept_plan(w.session, w.owner, crown.id)
    lab = next(x for x in inventory.lab_orders(w.session, w.owner, branch_id=w.branch_id))
    pending = inventory.create_lab_order(w.session, w.owner, branch_id=w.branch_id, supplier_id=lab["supplier_id"],
                                         customer_id=w.customers[2].id, description="Răng sứ", due_day=DAY,
                                         cost_vnd=900_000,
                                         plan_item_id=finance.get_plan(w.session, w.owner, crown.id)["items"][0]["id"])
    inventory.receive_lab_order(w.session, w.owner, pending.id)
    inventory.fit_lab_order(w.session, w.owner, pending.id)  # fitted, the plan line still to be marked done
    loose = inventory.create_lab_order(w.session, w.owner, branch_id=w.branch_id, supplier_id=lab["supplier_id"],
                                       customer_id=w.customers[2].id, description="Máng", due_day=DAY, cost_vnd=50_000)
    inventory.receive_lab_order(w.session, w.owner, loose.id)
    r = profit.report(w.session, w.owner, w.branch_id, DAY, DAY)
    assert r["lab_waiting_vnd"] == 950_000
    inventory.fit_lab_order(w.session, w.owner, loose.id)  # no plan line: a cost once fitted
    assert profit.report(w.session, w.owner, w.branch_id, DAY, DAY)["unallocated_lab_vnd"] == 50_000
    inventory.remake_lab_order(w.session, w.owner, loose.id, reason="Sai khớp cắn", due_day=DAY)
    r = profit.report(w.session, w.owner, w.branch_id, DAY, DAY)
    assert (r["unallocated_lab_vnd"], r["lab_waiting_vnd"]) == (50_000, 900_000)  # the failed piece stays a cost
    assert r["revenue_vnd"] == 400_000 + 300_000
    assert r["discount_vnd"] == 100_000 and r["list_vnd"] == 800_000
    assert r["materials_vnd"] == 4_000 + 400_000
    assert r["lab_vnd"] == 100_000 + 50_000
    assert r["commission_vnd"] == 40_000  # 10% of the facial; a plan line done outside a booking earns none
    assert r["gross_profit_vnd"] == 700_000 - 404_000 - 150_000 - 40_000
    # Rent of December spread over 31 days; the unpaid internet bill estimated the same way.
    assert r["expenses_by_category"] == {"rent": 1_000_000, "utilities": 10_000}
    assert r["estimated_fixed"] == [{"name": "Internet", "month": "2026-12", "amount_vnd": 10_000}]
    assert r["net_profit_vnd"] == r["gross_profit_vnd"] - 1_010_000
    assert r["previous"]["revenue_vnd"] == 5_000_000

    fill = next(s for s in r["services"] if s["service_id"] == filling.id)
    assert (fill["revenue_vnd"], fill["materials_vnd"], fill["lab_vnd"], fill["margin_pct"]) == (300_000, 400_000, 100_000, -66.7)
    hoa = next(p for p in r["people"] if p["name"] == "Hoa")
    assert hoa["revenue_vnd"] == 700_000 and hoa["discount_pct"] == 12.5
    assert (r["quotes"]["made"], r["quotes"]["won"], r["quotes"]["lost"], r["quotes"]["conversion_pct"]) == (5, 2, 3, 40.0)
    assert r["quotes"]["reasons"] == [{"reason": "Giá cao", "count": 3}]
    # customers[1] had work on Dec 13: not new today; customers[0] is.
    assert sum(x["new_customers"] for x in r["sources"]) == 1 and sum(x["customers"] for x in r["sources"]) == 1

    titles = {f["area"]: f for f in r["findings"]}
    assert r["findings"][0]["severity"] == "high"
    assert titles["overall"]["title"] == "Kỳ này đang lỗ"
    assert titles["revenue"]["title"] == "Doanh thu giảm 86% so với kỳ trước"
    assert any(f["title"] == "Trám răng: lỗ (-66,7%)" and "Vật tư 133,3% giá thu" in f["causes"] for f in r["findings"])
    assert titles["discount"]["title"] == "Giảm giá 12,5% doanh thu niêm yết"
    assert any(f["title"] == "Tỷ lệ chốt báo giá thấp: 40%" and "\"Giá cao\": 3 lần" in f["causes"] for f in r["findings"])

    text = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "- Lãi gộp (sau vật tư, labo, hoa hồng): 106.000đ (15,1% doanh thu)" in text

    months = profit.trend(w.session, w.owner, w.branch_id, 3)
    assert [m["month"] for m in months] == ["2026-10", "2026-11", "2026-12"] and months[-1]["partial"]
    assert months[-1]["revenue_vnd"] == 5_700_000
    # Internet was never paid: estimated from this month only, not for October and November.
    assert months[0]["expenses_vnd"] == 0


def test_profit_roles_and_range(world, clock):
    w = world
    clock.set(vn(9))
    with pytest.raises(Forbidden):
        profit.report(w.session, w.ctx_for("receptionist"), w.branch_id, DAY, DAY)
    with pytest.raises(InvalidRequest):
        profit.report(w.session, w.owner, w.branch_id, DAY, PREV)
    empty = profit.report(w.session, w.ctx_for("accountant"), w.branch_id, DAY, DAY)
    assert empty["revenue_vnd"] == 0 and empty["gross_margin_pct"] is None
    assert profit._share("2026-12", date(2026, 11, 20), date(2026, 12, 3)) == 3 / 31
    assert w.session.query(Booking).count() == 0


def test_profit_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    _scenario(w, clock)
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.get(f"{API}/profit", headers=owner, params={"branch_id": w.branch_id, "start": "2026-12-14",
                                                                  "end": "2026-12-14"})
        assert res.status_code == 200, res.text
        assert res.json()["revenue_vnd"] == 700_000 and res.json()["findings"]
        res = client.get(f"{API}/profit/trend", headers=owner, params={"branch_id": w.branch_id, "months": 2})
        assert [m["month"] for m in res.json()] == ["2026-11", "2026-12"]
