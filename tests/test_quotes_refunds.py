"""Acceptance 2.5 and 2.7–2.9: quotes sent in versions and followed up in the CRM, refunds that need
approval, and the receivables report (owed / collected / left) by branch, employee and collector."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import ConfigChange, CustomerActivity
from spa.services import bookings, catalog, finance, receivables, setup, shifts
from tests.conftest import vn
from tests.test_crm_classification import API, client, login, new_customer, spa  # noqa: F401  (fixtures)

DAY = date(2026, 12, 14)


def _quote(w, ctx=None, customer=0):
    return finance.create_plan(w.session, ctx or w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                               title="Liệu trình da 5 buổi", items=[{"service_id": w.facial.id, "quantity": 5}])


def _pay(w, amount, method="cash", ctx=None, customer=0, **extra):
    return finance.record_payment(w.session, ctx or w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                  amount_vnd=amount, method=method, **extra)


def _activities(w, customer=0):
    return [a.body for a in w.session.query(CustomerActivity).filter_by(customer_id=w.customers[customer].id)
            .order_by(CustomerActivity.created_at, CustomerActivity.id)]


def test_quote_versions_keep_the_prices_that_were_sent(world, clock):
    w = world
    clock.set(vn(9))
    front = w.ctx_for("receptionist")
    plan = _quote(w, front)
    assert finance.get_plan(w.session, front, plan.id)["quote_state"] == "draft"
    finance.send_quote(w.session, front, plan.id)
    sent = finance.get_plan(w.session, front, plan.id)
    assert (sent["quote_state"], sent["version"], sent["valid_until"]) == ("waiting", 1, date(2026, 12, 28))
    with pytest.raises(Conflict):
        finance.send_quote(w.session, front, plan.id)

    # The price list goes up: the quote that was sent keeps its price.
    catalog.update_service(w.session, w.owner, w.facial.id, resource_types=None, price_vnd=650_000)
    assert finance.get_plan(w.session, front, plan.id)["value_vnd"] == 2_500_000
    assert finance.plan_version(w.session, front, plan.id, 1)["total_vnd"] == 2_500_000

    # Changing the sent quote makes version 2, to be sent again; version 1 stays as it was.
    item = sent["items"][0]
    finance.update_item(w.session, front, item["id"], discount_vnd=200_000)
    revised = finance.get_plan(w.session, front, plan.id)
    assert (revised["quote_state"], revised["version"], revised["value_vnd"]) == ("revised", 2, 2_300_000)
    finance.add_item(w.session, front, plan.id, {"service_id": w.facial.id})  # still version 2 until sent
    assert finance.get_plan(w.session, front, plan.id)["version"] == 2
    finance.send_quote(w.session, front, plan.id, valid_until=date(2026, 12, 20))
    assert finance.plan_version(w.session, front, plan.id, 1)["lines"][0]["unit_price_vnd"] == 500_000
    v2 = finance.plan_version(w.session, front, plan.id, 2)
    assert (v2["total_vnd"], len(v2["lines"]), v2["lines"][1]["unit_price_vnd"]) == (2_950_000, 2, 650_000)
    with pytest.raises(InvalidRequest):
        finance.send_quote(w.session, front, _quote(w, front).id, valid_until=date(2026, 12, 1))

    finance.accept_plan(w.session, front, plan.id)
    accepted = finance.get_plan(w.session, front, plan.id)
    assert (accepted["quote_state"], accepted["accepted_version"]) == ("accepted", 2)
    assert [v["version"] for v in accepted["versions"]] == [1, 2]


def test_quote_follow_up_in_crm(world, clock):
    w = world
    clock.set(vn(9))
    customer = w.customers[0]
    customer.lead_status = "contacted"
    w.session.commit()
    plan = _quote(w)
    finance.send_quote(w.session, w.owner, plan.id, valid_until=date(2026, 12, 18))
    w.session.refresh(customer)
    assert (customer.lead_status, customer.next_follow_up_on) == ("follow_up", date(2026, 12, 18))
    waiting = finance.quotes(w.session, w.owner, w.branch_id, "waiting")
    assert [r["id"] for r in waiting] == [plan.id] and waiting[0]["days_waiting"] == 0

    clock.set(vn(9, day=19))
    assert finance.quotes(w.session, w.owner, w.branch_id)[0]["state"] == "expired"
    finance.cancel_plan(w.session, w.owner, plan.id, "Giá cao")
    w.session.refresh(customer)
    assert customer.lead_status == "declined"
    assert finance.quotes(w.session, w.owner, w.branch_id, "declined")[0]["cancel_reason"] == "Giá cao"

    second = _quote(w)
    finance.accept_plan(w.session, w.owner, second.id)  # agreed at the desk without sending: copy made then
    w.session.refresh(customer)
    assert customer.lead_status == "booked"
    assert finance.plan_version(w.session, w.owner, second.id, 1)["reason"] == "accepted"
    history = _activities(w)
    assert any(h.startswith("Gửi báo giá «Liệu trình da 5 buổi» bản 1: 2.500.000 đ") for h in history)
    assert any(h.startswith("Khách không làm theo báo giá") and "Giá cao" in h for h in history)
    assert any(h.startswith("Khách chốt báo giá") for h in history)
    assert "Trạng thái: Cần gọi lại → Từ chối (từ chối báo giá)" in history


def test_refund_needs_someone_to_approve(world, clock):
    w = world
    clock.set(vn(9))
    front = w.ctx_for("receptionist")
    clerk = w.ctx_for("accountant")  # Excel: refunds are asked for by accounting, never by the front desk
    manager = w.ctx_for("chief_accountant")  # …and approved by the chief accountant (managers: never)
    accountant = w.ctx_for("accountant")
    _pay(w, 2_000_000, ctx=front)
    with pytest.raises(Forbidden):
        finance.request_refund(w.session, front, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               amount_vnd=500_000, method="cash", reason="Lễ tân không hoàn tiền")
    with pytest.raises(InvalidRequest):
        finance.request_refund(w.session, clerk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               amount_vnd=500_000, method="cash", reason=" ")
    request = finance.request_refund(w.session, clerk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                     amount_vnd=1_500_000, method="cash", reason="Khách hủy 3 buổi")
    # Waiting for approval: nothing changes yet, and a second request cannot take more than is left.
    assert finance.customer_account(w.session, w.owner, w.customers[0].id)["paid_vnd"] == 2_000_000
    with pytest.raises(Conflict) as err:
        finance.request_refund(w.session, clerk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               amount_vnd=600_000, method="cash", reason="Thêm")
    assert err.value.details == {"paid_vnd": 500_000}
    with pytest.raises(Forbidden):
        finance.approve_refund(w.session, front, request.id)

    own = finance.request_refund(w.session, manager, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                 amount_vnd=100_000, method="cash", reason="Thối nhầm")
    with pytest.raises(Forbidden):
        finance.approve_refund(w.session, manager, own.id)  # not one's own request
    finance.reject_refund(w.session, manager, own.id, None)  # withdrawn by who asked
    assert w.session.get(type(own), own.id).status == "cancelled"

    payment = finance.approve_refund(w.session, accountant, request.id, "Đã kiểm tra")
    assert (payment.kind, payment.amount_vnd, payment.receipt_no) == ("refund", 1_500_000, "PC2026-00001")
    assert finance.customer_account(w.session, w.owner, w.customers[0].id)["paid_vnd"] == 500_000
    with pytest.raises(Conflict):
        finance.approve_refund(w.session, manager, request.id)
    done = finance.refund_requests(w.session, clerk, w.branch_id, "approved")[0]
    assert (done["receipt_no"], done["decision_note"]) == ("PC2026-00001", "Đã kiểm tra")

    rejected = finance.request_refund(w.session, clerk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                      amount_vnd=200_000, method="cash", reason="Khách xin")
    with pytest.raises(InvalidRequest):
        finance.reject_refund(w.session, manager, rejected.id, "")
    finance.reject_refund(w.session, manager, rejected.id, "Đã dùng dịch vụ")
    changes = w.session.query(ConfigChange).filter_by(entity_type="refund_request").all()
    assert {c.action for c in changes} == {"create", "update"}


def test_refunds_only_through_approval_in_the_api(client, spa):
    # A new spa: the Excel defaults. The cashier takes money, an accountant asks, the chief accountant approves.
    def account(email, name, role):
        res = client.post(f"{API}/staff-accounts", headers=spa["owner"], json={
            "email": email, "full_name": name, "password": "Spa-test-pass-26", "role": role, "branch_id": spa["b1"]})
        assert res.status_code == 201, res.text
        return login(client, email)

    cashier = account("thungan@spa.test", "Thu ngân Bảo", "cashier")
    clerk = account("ketoan@spa.test", "Kế toán Mỹ", "accountant")
    chief = account("ktt@spa.test", "Kế toán trưởng Hà", "chief_accountant")
    customer = new_customer(client, spa["reception"])
    body = {"branch_id": spa["b1"], "customer_id": customer["id"], "amount_vnd": 300_000, "method": "cash"}
    assert client.post(f"{API}/finance/payments", headers=spa["reception"], json=body).status_code == 403
    assert client.post(f"{API}/finance/payments", headers=cashier, json=body).status_code == 201
    reception, manager = clerk, chief
    r = client.post(f"{API}/finance/refund-requests", headers=spa["manager"],
                    json={**body, "amount_vnd": 100_000, "reason": "Quản lý không hoàn tiền"})
    assert r.status_code == 403
    r = client.post(f"{API}/finance/payments", headers=manager, json={**body, "amount_vnd": 100_000, "kind": "refund"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "refund_needs_approval"
    r = client.post(f"{API}/finance/refund-requests", headers=reception,
                    json={**body, "amount_vnd": 100_000, "reason": "Khách đổi dịch vụ"})
    assert r.status_code == 201, r.text
    request = r.json()
    assert request["can_approve"] is False and request["own"] is True
    listed = client.get(f"{API}/finance/refund-requests", headers=manager, params={"branch_id": spa["b1"]}).json()
    assert [x["id"] for x in listed] == [request["id"]] and listed[0]["can_approve"] is True
    r = client.post(f"{API}/finance/refund-requests/{request['id']}/approve", headers=manager, json={})
    assert r.status_code == 200, r.text
    assert (r.json()["kind"], r.json()["received_by"]) == ("refund", "Kế toán trưởng Hà")
    account = client.get(f"{API}/finance/customers/{customer['id']}", headers=reception).json()
    assert account["paid_vnd"] == 200_000 and account["refund_requests"] == []


def _complete(w, clock, start, employee, customer=0):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                         service_id=w.facial.id, start_at=start, employee_id=w.employees[employee].id,
                                         idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(booking.end_at)
    bookings.complete(w.session, w.owner, booking.id)


def test_receivables_report_matches_its_lines(world, clock):
    w = world
    front = w.ctx_for("receptionist")
    second = setup.create_branch(w.session, w.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh", address=None,
                                 phone=None)
    # Before the period: a visit not fully paid, 300k owed at the start.
    clock.set(vn(8, day=10))
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=10),
                                               "end_at": vn(17, day=10)}])
    _complete(w, clock, vn(9, day=10), "Hoa")
    _pay(w, 200_000, ctx=front)
    # In the period: a deposit on a plan, work done, payments in several parts and methods, a refund.
    clock.set(vn(9))
    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                               title="Liệu trình", items=[{"service_id": w.facial.id, "quantity": 4}])
    finance.accept_plan(w.session, w.owner, plan.id)
    _pay(w, 1_000_000, ctx=front, customer=1, plan_id=plan.id)  # deposit
    item = finance.get_plan(w.session, w.owner, plan.id)["items"][0]
    finance.complete_item(w.session, w.owner, item["id"], employee_id=w.employees["Mai"].id)
    _complete(w, clock, vn(10), "Hoa", customer=2)
    _pay(w, 300_000, method="bank_transfer", ctx=front, customer=0)
    _pay(w, 250_000, method="card", ctx=front, customer=2)
    _pay(w, 250_000, method="cash", customer=2)
    request = finance.request_refund(w.session, w.ctx_for("accountant"), branch_id=w.branch_id,
                                     customer_id=w.customers[1].id, amount_vnd=100_000, method="cash",
                                     reason="Giảm giá thêm")
    pending = receivables.report(w.session, w.owner, start_day=DAY, end_day=DAY)
    assert pending["totals"]["refunds_vnd"] == 0  # not approved yet
    finance.approve_refund(w.session, w.owner, request.id)
    voided = _pay(w, 50_000, ctx=front, customer=2)
    finance.void_payment(w.session, w.owner, voided.id, "Nhập nhầm")

    data = receivables.report(w.session, w.ctx_for("accountant"), start_day=DAY, end_day=DAY)
    t = data["totals"]
    assert t["opening_vnd"] == 300_000
    assert t["work_vnd"] == 2_000_000 + 500_000  # 4 sessions plan line + one visit
    assert (t["collected_vnd"], t["refunds_vnd"], t["net_collected_vnd"]) == (1_800_000, 100_000, 1_700_000)
    assert t["closing_vnd"] == 300_000 + 2_500_000 - 1_700_000
    assert sum(line["work_vnd"] for line in data["lines"]) == t["work_vnd"]
    assert sum(line["money_vnd"] for line in data["lines"]) == t["net_collected_vnd"]
    # The closing figure is what customers really owe (all at this branch).
    balances = finance.balances(w.session, w.org_id)
    assert sum(b["balance"] for b in balances.values()) == t["closing_vnd"]
    by_branch = {b["branch_name"]: b for b in data["branches"]}
    assert by_branch["Chi nhánh 2"]["work_vnd"] == 0 and second.id in {b["branch_id"] for b in data["branches"]}
    assert {r["employee_name"]: r["work_vnd"] for r in data["by_employee"]} == {"Mai": 2_000_000, "Hoa": 500_000}
    collectors = {r["user_name"]: r for r in data["by_collector"]}
    assert collectors["Chủ spa"]["refunds_vnd"] == 100_000 and collectors["Chủ spa"]["collected_vnd"] == 250_000
    assert data["by_method"] == {"cash": 1_000_000 - 100_000 + 250_000, "bank_transfer": 300_000, "card": 250_000,
                                 "ewallet": 0}

    with pytest.raises(Forbidden):
        receivables.report(w.session, front, start_day=DAY, end_day=DAY)
    text = receivables.export_csv(w.session, w.owner, start_day=DAY, end_day=DAY)
    assert text.startswith("﻿Thời gian") and "Cuối kỳ còn phải thu,1100000" in text
    with pytest.raises(Forbidden):
        receivables.export_csv(w.session, w.ctx_for("marketing"), start_day=DAY, end_day=DAY)
