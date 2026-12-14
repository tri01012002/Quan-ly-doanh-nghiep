from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import Booking
from spa.services import bookings, catalog, daily_report, finance
from tests.conftest import vn

DAY = date(2026, 12, 14)


def _done(w, clock, start, customer=0, employee="Hoa", service=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                         service_id=(service or w.facial).id, start_at=start,
                                         employee_id=w.employees[employee].id, idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(booking.end_at)
    bookings.complete(w.session, w.owner, booking.id)
    return booking


def _implant_plan(w, ctx=None, customer=0):
    implant = catalog.create_service(w.session, w.owner, code=f"IMP{customer}", name="Cấy ghép Implant",
                                     category="dental", duration_minutes=90, price_vnd=20_000_000,
                                     resource_types=[])
    plan = finance.create_plan(w.session, ctx or w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                               title="Implant răng 36", items=[
                                   {"service_id": implant.id, "tooth": "36"},
                                   {"service_id": w.facial.id, "description": "Chăm sóc sau cấy", "quantity": 2}])
    return plan, implant


def _pay(w, amount, method="cash", ctx=None, customer=0, **extra):
    return finance.record_payment(w.session, ctx or w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                  amount_vnd=amount, method=method, **extra)


def test_amount_in_words():
    assert finance.amount_in_words(1_250_000) == "Một triệu hai trăm năm mươi nghìn đồng"
    assert finance.amount_in_words(105_000) == "Một trăm linh năm nghìn đồng"
    assert finance.amount_in_words(2_015_000) == "Hai triệu không trăm mười lăm nghìn đồng"
    assert finance.amount_in_words(21_000_000) == "Hai mươi mốt triệu đồng"
    assert finance.amount_in_words(35_000_000) == "Ba mươi lăm triệu đồng"
    assert finance.amount_in_words(1_000_000_000) == "Một tỷ đồng"


def test_quote_accept_pay_in_installments_and_overdue(world, clock):
    w = world
    clock.set(vn(10))
    front = w.ctx_for("receptionist")
    plan, implant = _implant_plan(w, ctx=front)
    item = finance.get_plan(w.session, w.owner, plan.id)["items"][0]
    # Staff may give a small discount; a big one needs a manager.
    with pytest.raises(Forbidden):
        finance.update_item(w.session, front, item["id"], discount_vnd=3_000_000)
    finance.update_item(w.session, front, item["id"], discount_vnd=1_000_000)
    finance.update_item(w.session, w.owner, item["id"], discount_vnd=2_000_000)
    view = finance.get_plan(w.session, w.owner, plan.id)
    assert view["value_vnd"] == 18_000_000 + 1_000_000 and view["status"] == "draft"
    with pytest.raises(Conflict):  # a quote takes no payment
        _pay(w, 5_000_000, plan_id=plan.id)

    finance.accept_plan(w.session, front, plan.id)
    with pytest.raises(InvalidRequest) as err:
        finance.set_installments(w.session, front, plan.id, [{"due_day": DAY, "amount_vnd": 5_000_000}])
    assert err.value.code == "installments_total"
    finance.set_installments(w.session, front, plan.id, [
        {"due_day": DAY, "amount_vnd": 7_000_000, "note": "Đặt cọc"},
        {"due_day": date(2027, 1, 14), "amount_vnd": 6_000_000},
        {"due_day": date(2027, 2, 14), "amount_vnd": 6_000_000}])

    first = _pay(w, 7_000_000, ctx=front, plan_id=plan.id)
    second = _pay(w, 3_000_000, method="bank_transfer", ctx=front, plan_id=plan.id, reference="FT2612")
    assert (first.receipt_no, second.receipt_no) == ("PT2026-00001", "PT2026-00002")
    view = finance.get_plan(w.session, w.owner, plan.id)
    assert (view["paid_vnd"], view["remaining_vnd"], view["overdue_vnd"]) == (10_000_000, 9_000_000, 0)
    assert view["next_due"] == {"day": date(2027, 1, 14), "amount_vnd": 6_000_000}

    # Nothing done yet: the customer has paid ahead.
    account = finance.customer_account(w.session, w.owner, w.customers[0].id)
    assert (account["charged_vnd"], account["paid_vnd"], account["balance_vnd"]) == (0, 10_000_000, -10_000_000)

    finance.complete_item(w.session, w.owner, item["id"], employee_id=w.employees["Hoa"].id)
    clock.set(vn(10, day=20))
    clock.advance(days=40)  # 29/01/2027: January installment due, 3 million of it unpaid
    view = finance.get_plan(w.session, w.owner, plan.id)
    assert (view["due_vnd"], view["overdue_vnd"]) == (13_000_000, 3_000_000)
    debts = finance.debts(w.session, front, w.branch_id)
    (row,) = debts["owing"]
    assert (row["balance_vnd"], row["overdue_vnd"], row["phone"]) == (8_000_000, 3_000_000, "0900000001")
    assert debts["overdue_customers"] == 1

    receipt = finance.receipt(w.session, front, second.id)
    assert receipt["amount_in_words"] == "Ba triệu đồng" and receipt["plan"]["remaining_vnd"] == 9_000_000
    assert receipt["balance_after_vnd"] == 8_000_000 and receipt["received_by"]


def test_booking_done_in_a_plan_is_not_charged_twice(world, clock):
    w = world
    clock.set(vn(8))
    plan, _ = _implant_plan(w)
    finance.accept_plan(w.session, w.owner, plan.id)
    care = finance.get_plan(w.session, w.owner, plan.id)["items"][1]  # 2 x 500k facial
    visit = _done(w, clock, vn(10))
    other = _done(w, clock, vn(13), employee="Mai")
    assert finance.customer_account(w.session, w.owner, w.customers[0].id)["charged_vnd"] == 1_000_000

    finance.complete_item(w.session, w.owner, care["id"], booking_id=visit.id)
    w.session.refresh(visit)
    assert visit.charged_vnd == 1_000_000  # the commission follows the plan price
    account = finance.customer_account(w.session, w.owner, w.customers[0].id)
    assert account["charged_vnd"] == 1_000_000 + 500_000  # plan line + the other visit, not the linked one
    with pytest.raises(Conflict):
        finance.complete_item(w.session, w.owner, finance.get_plan(w.session, w.owner, plan.id)["items"][0]["id"],
                              booking_id=visit.id)

    with pytest.raises(Forbidden):
        finance.undo_item(w.session, w.ctx_for("receptionist"), care["id"])
    finance.undo_item(w.session, w.owner, care["id"])
    w.session.refresh(visit)
    assert visit.charged_vnd == 500_000
    assert finance.customer_account(w.session, w.owner, w.customers[0].id)["charged_vnd"] == 1_000_000
    assert w.session.get(Booking, other.id).charged_vnd is None

    # Treatment stopped: lines not done are cancelled; what was done stays owed.
    finance.complete_item(w.session, w.owner, care["id"])
    with pytest.raises(InvalidRequest):
        finance.cancel_plan(w.session, w.owner, plan.id, None)
    stopped = finance.cancel_plan(w.session, w.owner, plan.id, "Khách chuyển nơi khác")
    assert stopped.status == "completed"
    assert finance.get_plan(w.session, w.owner, plan.id)["value_vnd"] == 1_000_000


def test_refunds_voids_and_who_may(world, clock):
    w = world
    clock.set(vn(9))
    front = w.ctx_for("receptionist")
    with pytest.raises(Forbidden):
        _pay(w, 100_000, ctx=w.ctx_for("doctor"))
    paid = _pay(w, 2_000_000, ctx=front)
    with pytest.raises(Forbidden):
        _pay(w, 500_000, ctx=front, kind="refund")
    with pytest.raises(Conflict) as err:
        _pay(w, 2_500_000, kind="refund")
    assert err.value.details == {"paid_vnd": 2_000_000}
    refund = _pay(w, 500_000, kind="refund", note="Khách đổi ý")
    assert refund.receipt_no == "PC2026-00001"
    assert finance.customer_account(w.session, w.owner, w.customers[0].id)["paid_vnd"] == 1_500_000

    with pytest.raises(Forbidden):
        finance.void_payment(w.session, front, paid.id, "Nhập nhầm")
    with pytest.raises(InvalidRequest):
        finance.void_payment(w.session, w.owner, paid.id, " ")
    finance.void_payment(w.session, w.owner, paid.id, "Nhập nhầm số tiền")
    with pytest.raises(Conflict):
        finance.void_payment(w.session, w.owner, paid.id, "lần nữa")
    day = finance.day_summary(w.session, front, w.branch_id, DAY)
    assert (day["collected_vnd"], day["voided"], day["refunds_vnd"]) == (-500_000, 1, 500_000)


def test_closing_the_drawer(world, clock):
    w = world
    clock.set(vn(9))
    front = w.ctx_for("receptionist")
    _pay(w, 1_000_000, ctx=front)
    card = _pay(w, 3_000_000, method="card", ctx=front)
    _pay(w, 200_000, kind="refund")
    _done(w, clock, vn(10))
    clock.set(vn(18))
    drawer = finance.drawer(w.session, front, w.branch_id)
    assert (drawer["expected_cash_vnd"], drawer["card_vnd"], drawer["unconfirmed_count"]) == (800_000, 3_000_000, 1)
    with pytest.raises(InvalidRequest):
        finance.confirm_payment(w.session, front, drawer["payments"][0]["id"])  # cash is counted, not confirmed
    finance.confirm_payment(w.session, front, card.id)

    with pytest.raises(InvalidRequest) as err:  # 50k short, no explanation
        finance.close_drawer(w.session, front, w.branch_id, counted_cash_vnd=750_000, kept_cash_vnd=500_000,
                             payment_count=3)
    assert err.value.details == {"difference_vnd": -50_000}
    late = _pay(w, 300_000, ctx=front)
    with pytest.raises(Conflict):  # a receipt came in while counting
        finance.close_drawer(w.session, front, w.branch_id, counted_cash_vnd=1_050_000, kept_cash_vnd=500_000,
                             payment_count=3, note="x")
    closing = finance.close_drawer(w.session, front, w.branch_id, counted_cash_vnd=1_050_000, kept_cash_vnd=500_000,
                                   payment_count=4, note="Thối nhầm 50.000")
    out = finance.closing_out(w.session, closing)
    assert (out["difference_vnd"], out["handed_over_vnd"], out["unconfirmed_count"]) == (-50_000, 550_000, 0)
    with pytest.raises(Conflict):
        finance.void_payment(w.session, w.owner, late.id, "sai")

    # The cash kept is the next shift's opening.
    clock.advance(hours=15)
    _pay(w, 400_000, ctx=front)
    assert finance.drawer(w.session, front, w.branch_id)["expected_cash_vnd"] == 900_000

    facts = daily_report.build_facts(w.session, w.org_id, DAY)
    money = facts["branches"][0]["money"]
    assert (money["collected_vnd"], money["drawer_difference_vnd"]) == (4_100_000, -50_000)
    text = daily_report.figures_text(facts)
    assert "Tiền thu thực tế: 4.100.000đ" in text and "Chốt két lệch: thiếu 50.000đ" in text


def test_daily_report_lists_overdue_and_open_drawer(world, clock):
    w = world
    clock.set(vn(9))
    plan, _ = _implant_plan(w)
    finance.accept_plan(w.session, w.owner, plan.id)
    finance.set_installments(w.session, w.owner, plan.id, [{"due_day": DAY, "amount_vnd": 21_000_000}])
    _pay(w, 1_000_000, plan_id=plan.id)
    finance.complete_item(w.session, w.owner, finance.get_plan(w.session, w.owner, plan.id)["items"][0]["id"])
    clock.set(vn(20, day=15))
    facts = daily_report.build_facts(w.session, w.org_id, date(2026, 12, 15))
    money = facts["branches"][0]["money"]
    assert (money["overdue_customers"], money["overdue_vnd"], money["drawer_open_since"]) == (1, 19_000_000, "2026-12-14")
    text = daily_report.figures_text(facts)
    assert "1 khách quá hạn trả góp, tổng 19.000.000đ" in text
    assert "Két tiền mặt chưa chốt từ ngày 14/12/2026" in text


def test_finance_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    clock.set(vn(9))
    implant = catalog.create_service(w.session, w.owner, code="IMP", name="Cấy ghép Implant", category="dental",
                                     duration_minutes=90, price_vnd=20_000_000, resource_types=[])
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.post(f"{API}/finance/plans", headers=owner, json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "title": "Implant",
            "items": [{"service_id": implant.id, "tooth": "36"}]})
        assert res.status_code == 201 and res.json()["value_vnd"] == 20_000_000
        plan = res.json()
        assert client.post(f"{API}/finance/plans/{plan['id']}/accept", headers=owner).json()["status"] == "accepted"
        res = client.post(f"{API}/finance/payments", headers=owner, json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "amount_vnd": 5_000_000,
            "method": "cash", "plan_id": plan["id"]})
        assert res.status_code == 201
        assert res.json()["amount_in_words"] == "Năm triệu đồng" and res.json()["receipt_no"] == "PT2026-00001"
        bad = client.post(f"{API}/finance/payments", headers=owner, json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "amount_vnd": 5, "method": "gold"})
        assert bad.status_code == 422
        drawer = client.get(f"{API}/finance/drawer", headers=owner, params={"branch_id": w.branch_id}).json()
        assert drawer["expected_cash_vnd"] == 5_000_000
        res = client.post(f"{API}/finance/drawer/close", headers=owner, json={
            "branch_id": w.branch_id, "counted_cash_vnd": 5_000_000, "kept_cash_vnd": 1_000_000, "payment_count": 1})
        assert res.json()["handed_over_vnd"] == 4_000_000
        account = client.get(f"{API}/finance/customers/{w.customers[0].id}", headers=owner).json()
        assert account["balance_vnd"] == -5_000_000 and account["plans"][0]["paid_vnd"] == 5_000_000
        assert client.get(f"{API}/finance/debts", params={"branch_id": w.branch_id}).status_code == 401
