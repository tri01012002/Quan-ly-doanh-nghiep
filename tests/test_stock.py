from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.services import catalog, daily_report, expenses, finance, inventory
from tests.conftest import vn
from tests.test_finance import _done, _pay

DAY = date(2026, 12, 14)


def _row(stock: dict, code: str) -> dict:
    return next(m for m in stock["materials"] if m["code"] == code)


def _setup(w):
    dealer = expenses.create_supplier(w.session, w.owner, name="Nha Khoa Phương Nam", kind="material")
    gloves = inventory.create_material(w.session, w.owner, code="gang", name="Găng tay", unit="đôi", min_stock=20)
    composite = inventory.create_material(w.session, w.owner, code="COMP", name="Composite A2", unit="tuýp", min_stock=1)
    inventory.set_norms(w.session, w.owner, w.facial.id, [{"material_id": gloves.id, "quantity": 2},
                                                           {"material_id": composite.id, "quantity": 0.25}])
    receipt = inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id,
                                      invoice_no="0001234", lines=[
                                          {"material_id": gloves.id, "quantity": 100, "unit_cost_vnd": 2_000},
                                          {"material_id": composite.id, "quantity": 1, "unit_cost_vnd": 400_000,
                                           "lot_no": "A", "expiry_day": date(2026, 12, 20)},
                                          {"material_id": composite.id, "quantity": 2, "unit_cost_vnd": 420_000,
                                           "lot_no": "B", "expiry_day": date(2027, 6, 1)}])
    return dealer, gloves, composite, receipt


def test_standard_usage_leaves_stock_when_a_booking_is_done(world, clock):
    w = world
    clock.set(vn(8))
    dealer, gloves, composite, receipt = _setup(w)
    assert receipt.receipt_no == "PN2026-00001" and receipt.total_vnd == 200_000 + 400_000 + 840_000
    assert inventory.norms(w.session, w.owner)[w.facial.id]["cost_vnd"] == 4_000 + 105_000  # at the last purchase price

    _done(w, clock, vn(10))
    stock = inventory.stock(w.session, w.owner, w.branch_id)
    assert _row(stock, "GANG")["on_hand"] == 98
    comp = _row(stock, "COMP")
    assert comp["on_hand"] == 2.75 and comp["lots"][0]["lot_no"] == "A" and comp["lots"][0]["left"] == 0.75
    assert comp["expiring"] == 0.75  # lot A expires within 30 days
    # A receipt whose goods were used cannot be cancelled: count the stock instead.
    with pytest.raises(Conflict) as err:
        inventory.void_goods_receipt(w.session, w.owner, receipt.id, "Nhập nhầm")
    assert err.value.code == "receipt_stock_used"
    report = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "Vật tư đã dùng (theo định mức): 104.000đ" in report

    # Lot A expired: what is used next comes from lot B, the expired rest waits to be written off.
    clock.set(vn(9, day=21))
    inventory.use_manually(w.session, w.owner, branch_id=w.branch_id, material_id=composite.id, quantity=0.25)
    comp = _row(inventory.stock(w.session, w.owner, w.branch_id), "COMP")
    assert {l["lot_no"]: l["left"] for l in comp["lots"]} == {"A": 0.75, "B": 1.75} and comp["expired"] == 0.75
    lot_a = next(l for l in comp["lots"] if l["lot_no"] == "A")
    assert inventory.write_off(w.session, w.owner, lot_id=lot_a["id"], quantity=0.75, reason="expired") == 300_000

    # What is owed to the dealer: goods received − paid.
    expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="supplier", description="Trả tiền hàng",
                            amount_vnd=1_000_000, method="bank_transfer", supplier_id=dealer.id)
    row = next(s for s in expenses.list_suppliers(w.session, w.owner) if s["id"] == dealer.id)
    assert (row["bought_vnd"], row["paid_vnd"], row["owed_vnd"]) == (1_440_000, 1_000_000, 440_000)
    with pytest.raises(InvalidRequest) as err:
        expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="supplier", description="x",
                                amount_vnd=1, method="cash")
    assert err.value.code == "supplier_required"


def test_plan_line_takes_its_materials_once_and_implant_lots_are_traced(world, clock):
    w = world
    clock.set(vn(8))
    dealer, gloves, composite, _ = _setup(w)
    implant_mat = inventory.create_material(w.session, w.owner, code="IMPL", name="Trụ Implant", unit="trụ",
                                            category="implant", track_lots=True)
    with pytest.raises(InvalidRequest) as err:  # every implant needs its lot / serial number
        inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id,
                                lines=[{"material_id": implant_mat.id, "quantity": 1, "unit_cost_vnd": 5_000_000}])
    assert err.value.code == "lot_required"
    inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id, lines=[
        {"material_id": implant_mat.id, "quantity": 1, "unit_cost_vnd": 5_000_000, "lot_no": "SN-001"},
        {"material_id": implant_mat.id, "quantity": 1, "unit_cost_vnd": 5_000_000, "lot_no": "SN-002"}])
    implant = catalog.create_service(w.session, w.owner, code="IMP", name="Cấy ghép Implant", category="dental",
                                     duration_minutes=90, price_vnd=20_000_000, resource_types=[])
    inventory.set_norms(w.session, w.owner, implant.id, [{"material_id": implant_mat.id, "quantity": 1}])
    with pytest.raises(Forbidden):  # standard usage sets every service's cost: owner only
        inventory.set_norms(w.session, w.ctx_for("receptionist"), implant.id, [])

    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               title="Implant", items=[{"service_id": implant.id, "tooth": "36"},
                                                       {"service_id": w.facial.id, "quantity": 2}])
    finance.accept_plan(w.session, w.owner, plan.id)
    items = finance.get_plan(w.session, w.owner, plan.id)["items"]

    # The doctor picks the implant actually placed (not the one the system would take first).
    choice = inventory.lots_for_service(w.session, w.owner, w.branch_id, implant.id)[0]
    sn2 = next(l for l in choice["lots"] if l["lot_no"] == "SN-002")
    finance.complete_item(w.session, w.owner, items[0]["id"], lots={implant_mat.id: sn2["id"]})
    # A later stage of the same service (the crown on that implant) takes no second implant.
    stage = finance.add_item(w.session, w.owner, plan.id, {"service_id": implant.id, "description": "Gắn mão"})
    finance.complete_item(w.session, w.owner, stage.id, lots={implant_mat.id: "none"})
    assert _row(inventory.stock(w.session, w.owner, w.branch_id), "IMPL")["on_hand"] == 1
    placed = inventory.customer_materials(w.session, w.owner, w.customers[0].id)
    assert [(m["material"], m["lot_no"], m["quantity"]) for m in placed] == [("Trụ Implant", "SN-002", 1)]
    trace = inventory.trace_lot(w.session, w.owner, sn2["id"])
    assert trace["left"] == 0 and trace["movements"][-1]["customer_name"] == w.customers[0].full_name

    # The facial visit took its own 2 pairs; linked to a line of 2 it takes 4 in all, not 6.
    booking = _done(w, clock, vn(10))
    assert _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")["on_hand"] == 98
    finance.complete_item(w.session, w.owner, items[1]["id"], booking_id=booking.id)
    assert _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")["on_hand"] == 96
    finance.undo_item(w.session, w.owner, items[1]["id"])
    assert _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")["on_hand"] == 98
    finance.undo_item(w.session, w.owner, items[0]["id"])
    assert inventory.customer_materials(w.session, w.owner, w.customers[0].id) == []
    assert inventory.trace_lot(w.session, w.owner, sn2["id"])["left"] == 1


def test_negative_stock_counts_and_report(world, clock):
    w = world
    clock.set(vn(8))
    gloves = inventory.create_material(w.session, w.owner, code="GANG", name="Găng tay", unit="đôi", min_stock=20)
    inventory.set_norms(w.session, w.owner, w.facial.id, [{"material_id": gloves.id, "quantity": 2}])
    _done(w, clock, vn(10))  # nothing received yet
    row = _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")
    assert row["on_hand"] == -2 and row["negative"]
    report = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "Kho âm (đã dùng nhưng chưa nhập), cần nhập phiếu hoặc kiểm kê: Găng tay" in report
    with pytest.raises(Forbidden):
        inventory.count_stock(w.session, w.ctx_for("receptionist"), branch_id=w.branch_id, material_id=gloves.id,
                              counted=5)
    result = inventory.count_stock(w.session, w.owner, branch_id=w.branch_id, material_id=gloves.id, counted=5,
                                   note="Hộp trong tủ chưa nhập phiếu")
    assert result == {"before": -2, "counted": 5, "difference": 7}
    row = _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")
    assert row["on_hand"] == 5 and row["low"]
    inventory.count_stock(w.session, w.owner, branch_id=w.branch_id, material_id=gloves.id, counted=1.5)
    assert _row(inventory.stock(w.session, w.owner, w.branch_id), "GANG")["on_hand"] == 1.5
    report = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "Sắp hết vật tư: Găng tay" in report
    with pytest.raises(InvalidRequest):
        inventory.to_milli("0.0001")


def test_expenses_leave_the_drawer_and_follow_roles(world, clock):
    w = world
    clock.set(vn(9))
    front = w.ctx_for("receptionist")
    _pay(w, 1_000_000, ctx=front)
    water = expenses.record_expense(w.session, front, branch_id=w.branch_id, category="supplies",
                                    description="Nước uống cho khách", amount_vnd=200_000, method="cash")
    for kwargs in ({"amount_vnd": 2_000_000, "method": "cash", "category": "supplies"},
                   {"amount_vnd": 100_000, "method": "bank_transfer", "category": "supplies"},
                   {"amount_vnd": 100_000, "method": "cash", "category": "salary"}):
        with pytest.raises(Forbidden):
            expenses.record_expense(w.session, front, branch_id=w.branch_id, description="x", **kwargs)
    with pytest.raises(InvalidRequest) as err:  # cash leaves the drawer today, not last week
        expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="other", description="x",
                                amount_vnd=1, method="cash", paid_on=date(2026, 12, 10))
    assert err.value.code == "cash_expense_today"

    rent = expenses.create_recurring(w.session, w.owner, branch_id=w.branch_id, name="Thuê mặt bằng",
                                     category="rent", amount_vnd=15_000_000, day_of_month=5)
    expenses.create_recurring(w.session, w.owner, branch_id=w.branch_id, name="Internet", category="utilities",
                              amount_vnd=300_000, day_of_month=15)
    status = {r["name"]: r for r in expenses.recurring_status(w.session, w.owner, w.branch_id)}
    assert status["Thuê mặt bằng"]["overdue"] and status["Internet"]["due_soon"]
    report = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "Chi cố định đến hạn chưa trả: Thuê mặt bằng, Internet" in report
    paid = expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="rent",
                                   description="Thuê mặt bằng tháng 12", amount_vnd=15_000_000,
                                   method="bank_transfer", recurring_id=rent.id, paid_on=date(2026, 12, 5))
    assert paid.period == "2026-12"
    assert expenses.recurring_status(w.session, w.owner, w.branch_id)[0]["paid"]
    # Refunds and expenses share one sequence of payment vouchers (phiếu chi).
    assert (water.voucher_no, paid.voucher_no) == ("PC2026-00001", "PC2026-00002")
    listed = expenses.list_expenses(w.session, w.owner, w.branch_id, date(2026, 12, 1), DAY)
    assert listed["total_vnd"] == 15_200_000 and listed["by_category"] == {"supplies": 200_000, "rent": 15_000_000}
    mine = expenses.list_expenses(w.session, front, w.branch_id, date(2026, 12, 1), DAY)
    assert [e["voucher_no"] for e in mine["expenses"]] == ["PC2026-00001"]

    drawer = finance.drawer(w.session, front, w.branch_id)
    assert (drawer["cash_expenses_vnd"], drawer["expected_cash_vnd"], drawer["expense_count"]) == (200_000, 800_000, 1)
    with pytest.raises(Conflict) as err:
        finance.close_drawer(w.session, front, w.branch_id, counted_cash_vnd=800_000, kept_cash_vnd=0,
                             payment_count=1, expense_count=0)
    assert err.value.code == "drawer_changed"
    closing = finance.close_drawer(w.session, front, w.branch_id, counted_cash_vnd=800_000, kept_cash_vnd=0,
                                   payment_count=1, expense_count=1)
    assert closing.cash_expenses_vnd == 200_000 and closing.difference_vnd == 0
    with pytest.raises(Conflict) as err:
        expenses.void_expense(w.session, w.owner, water.id, "Nhầm")
    assert err.value.code == "expense_in_closed_drawer"
    expenses.void_expense(w.session, w.owner, paid.id, "Ghi trùng")
    assert expenses.list_expenses(w.session, w.owner, w.branch_id, date(2026, 12, 1), DAY)["total_vnd"] == 200_000
    assert finance.day_summary(w.session, w.owner, w.branch_id, DAY)["expenses_vnd"] == 200_000


def test_lab_orders(world, clock):
    w = world
    clock.set(vn(9))
    dealer = expenses.create_supplier(w.session, w.owner, name="Đại lý", kind="material")
    lab = expenses.create_supplier(w.session, w.owner, name="Labo Sài Gòn", kind="lab")
    doctor = w.ctx_for("doctor", w.employees["Hoa"])
    with pytest.raises(InvalidRequest) as err:
        inventory.create_lab_order(w.session, doctor, branch_id=w.branch_id, supplier_id=dealer.id,
                                   customer_id=w.customers[0].id, description="Mão sứ", due_day=date(2026, 12, 18))
    assert err.value.code == "supplier_not_lab"
    order = inventory.create_lab_order(w.session, doctor, branch_id=w.branch_id, supplier_id=lab.id,
                                       customer_id=w.customers[0].id, description="Mão sứ Zirconia", tooth="21",
                                       shade="A2", due_day=date(2026, 12, 18), cost_vnd=1_200_000)
    assert expenses.supplier_balances(w.session, w.org_id).get(lab.id) is None  # not owed until it comes back

    clock.set(vn(9, day=19))
    report = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, date(2026, 12, 19)))
    assert "1 đơn labo trễ hẹn chưa về: Mão sứ Zirconia" in report
    assert inventory.lab_orders(w.session, doctor, w.branch_id)[0]["overdue"]
    inventory.receive_lab_order(w.session, doctor, order.id, cost_vnd=1_100_000)
    assert expenses.supplier_balances(w.session, w.org_id)[lab.id]["owed_vnd"] == 1_100_000
    # Did not fit: sent back, free of charge, linked to the first.
    redo = inventory.remake_lab_order(w.session, doctor, order.id, reason="Lệch màu", due_day=date(2026, 12, 23))
    assert redo.remake_of_id == order.id and redo.cost_vnd == 0 and order.status == "remake"
    with pytest.raises(Conflict):
        inventory.fit_lab_order(w.session, doctor, redo.id)
    inventory.receive_lab_order(w.session, doctor, redo.id)
    inventory.fit_lab_order(w.session, doctor, redo.id)
    history = inventory.lab_orders(w.session, doctor, w.branch_id, open_only=False)
    assert {o["status"] for o in history} == {"remake", "fitted"}
    assert expenses.supplier_balances(w.session, w.org_id)[lab.id]["owed_vnd"] == 1_100_000


def test_stock_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    clock.set(vn(9))
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        supplier = client.post(f"{API}/suppliers", headers=owner, json={"name": "Đại lý"}).json()
        dup = client.post(f"{API}/suppliers", headers=owner, json={"name": "đại lý"})
        assert dup.status_code == 409 and dup.json()["error"]["code"] == "supplier_exists"
        material = client.post(f"{API}/materials", headers=owner, json={
            "code": "gang", "name": "Găng tay", "unit": "đôi", "min_stock": 10}).json()
        assert material["code"] == "GANG"
        res = client.put(f"{API}/service-materials/{w.facial.id}", headers=owner, json={
            "materials": [{"material_id": material["id"], "quantity": 2}]})
        assert res.status_code == 200, res.text
        res = client.post(f"{API}/stock/receipts", headers=owner, json={
            "branch_id": w.branch_id, "supplier_id": supplier["id"], "invoice_no": "HD01",
            "lines": [{"material_id": material["id"], "quantity": 50, "unit_cost_vnd": 2_000}]})
        assert res.status_code == 201 and res.json()["total_vnd"] == 100_000
        stock = client.get(f"{API}/stock", headers=owner, params={"branch_id": w.branch_id}).json()
        assert stock["value_vnd"] == 100_000 and stock["materials"][0]["on_hand"] == 50
        res = client.post(f"{API}/expenses", headers=owner, json={
            "branch_id": w.branch_id, "category": "marketing", "description": "Quảng cáo Facebook",
            "amount_vnd": 500_000, "method": "card"})
        assert res.status_code == 201 and res.json()["voucher_no"] == "PC2026-00001"
        listed = client.get(f"{API}/expenses", headers=owner, params={
            "branch_id": w.branch_id, "start": "2026-12-01", "end": "2026-12-14"}).json()
        assert listed["total_vnd"] == 500_000
        bad = client.post(f"{API}/stock/use", headers=owner, json={
            "branch_id": w.branch_id, "material_id": material["id"], "quantity": 0.0001})
        assert bad.status_code == 422 or bad.json()["error"]["code"] == "invalid_quantity"
