"""Money logic checked on 26/12/2026: each test is a case that gave a wrong figure before."""

from __future__ import annotations

import json
from datetime import date, datetime

import pytest
from sqlalchemy import select

from spa.errors import DomainError, Forbidden, InvalidRequest, NotFound
from spa.models import Branch, LedgerRecord, StockLot
from spa.services import (
    accounting, attendance, auto_invoices, bookings, catalog, collaborators, commissions, customer_lifecycle, customers,
    employees, expenses, finance, inventory, invoices, leave, packages, payroll, periods, profit, receivables, reports,
    setup, shifts, tax,
)
from spa.tenancy import resolve_context
from tests.conftest import VN, vn
from tests.test_accounting import _setup as setup_invoices
from tests.test_accounting_roles import _service
from tests.test_workdays_commission import MONTH, _after_month, _pay, _record, _setup

JAN = "2027-01"


def _total(w, ctx, month, branch_id=None):
    return commissions.statement(w.session, ctx, branch_id=branch_id or w.branch_id, month=month)["total_vnd"]


def _close(w, accountant, chief, branch_id=None):
    commissions.close_month(w.session, accountant, branch_id=branch_id or w.branch_id, month=MONTH)
    commissions.approve_month(w.session, chief, branch_id=branch_id or w.branch_id, month=MONTH)


def _no_pay(w, ctx, people, *more):
    for e in [*more, *w.employees.values(), *[p for code, p in people.items() if code != "CTV001"]]:
        payroll.set_pay(w.session, ctx, e.id, pay_type="none", tax_mode="none")


def _code(call):
    with pytest.raises(DomainError) as err:
        call()
    return err.value.code


# ---------------------------------------------------------------- commission


def test_receipt_counted_by_a_closed_month_is_refunded_not_voided(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    chief = w.ctx_for("chief_accountant")
    b = _record(w, acc, w.customers[0], p["NV002"], service)
    receipt = finance.record_payment(s, acc, branch_id=w.branch_id, customer_id=w.customers[0].id, amount_vnd=1_000_000,
                                     method="bank_transfer", booking_id=b.id)
    spare = finance.record_payment(s, acc, branch_id=w.branch_id, customer_id=w.customers[1].id, amount_vnd=70_000,
                                   method="bank_transfer", purpose="advance")
    _after_month(clock)
    _close(w, acc, chief)
    assert _code(lambda: finance.void_payment(s, chief, receipt.id, "nhập nhầm")) == "commission_month_closed"
    assert finance.void_payment(s, chief, spare.id, "nhập nhầm").voided_at  # no commission came from it


def test_refund_takes_back_the_tier_and_the_people_of_the_closed_month(world, clock):
    w, s = world, world.session
    acc, p, _ = _setup(w)
    chief = w.ctx_for("chief_accountant")
    commissions.set_rule(s, w.owner, role="referrer", kind="tiered", employee_id=p["NV003"].id, tiers=[
        {"from_vnd": 0, "percent": 2.5}, {"from_vnd": 100_000_000, "percent": 4}])
    big = _service(w, "BIG", 100_000_000)
    customer = w.customers[0]
    customers.set_collaborator(s, acc, customer.id, p["CTV001"].code)
    b = _record(w, acc, customer, p["NV002"], big, staff=[
        {"role": "performer", "employee_id": p["NV002"].id}, {"role": "referrer", "employee_id": p["NV003"].id}])
    _pay(w, acc, customer, 100_000_000, booking_id=b.id)
    _after_month(clock)
    _close(w, acc, chief)
    earned = _total(w, acc, MONTH)
    assert earned == 10_000_000 + 4_000_000 + 3_000_000
    customers.set_collaborator(s, w.owner, customer.id, None)
    refund = finance.request_refund(s, acc, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=100_000_000,
                                    method="cash", reason="hoàn", booking_id=b.id)
    finance.approve_refund(s, chief, refund.id)
    lines = commissions.statement(s, acc, branch_id=w.branch_id, month=JAN)["lines"]
    assert {l["role"]: l["commission_vnd"] for l in lines} == {
        "performer": -10_000_000, "referrer": -4_000_000, "collaborator": -3_000_000}
    # Work of this month keeps the tier it reaches by itself.
    _record(w, acc, w.customers[1], p["NV002"], _service(w, "MID", 50_000_000), staff=[
        {"role": "performer", "employee_id": p["NV002"].id}, {"role": "referrer", "employee_id": p["NV003"].id}])
    _pay(w, acc, w.customers[1], 50_000_000)
    lines = commissions.statement(s, acc, branch_id=w.branch_id, month=JAN)["lines"]
    assert sorted(l["commission_vnd"] for l in lines if l["role"] == "referrer") == [-4_000_000, 1_250_000]


def test_deposit_freed_by_a_cancelled_booking_earns_when_it_pays(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    chief = w.ctx_for("chief_accountant")
    customer = w.customers[0]
    _record(w, acc, customer, p["NV002"], service)
    shifts.create_shifts(s, w.owner, [{"employee_id": p["NV002"].id, "start_at": datetime(2027, 1, 5, 8, tzinfo=VN),
                                       "end_at": datetime(2027, 1, 5, 18, tzinfo=VN)}])
    later, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, customer_id=customer.id, service_id=service.id,
                                       start_at=datetime(2027, 1, 5, 9, tzinfo=VN), employee_id=p["NV002"].id,
                                       idempotency_key=w.key())
    _pay(w, acc, customer, 1_000_000, booking_id=later.id, purpose="deposit")
    _after_month(clock)
    _close(w, acc, chief)
    assert _total(w, acc, MONTH) == 0
    bookings.cancel(s, w.owner, later.id, "khách đổi ý")
    assert _total(w, acc, JAN) == 100_000


def test_month_closed_on_charged_is_not_paid_again_on_payment(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    commissions.set_basis(s, w.owner, "charged")
    _record(w, acc, w.customers[0], p["NV002"], service)
    _after_month(clock)
    _close(w, acc, w.ctx_for("chief_accountant"))
    commissions.set_basis(s, w.owner, "paid")
    _pay(w, acc, w.customers[0], 1_000_000)
    assert (_total(w, acc, MONTH), _total(w, acc, JAN)) == (100_000, 0)


def test_commission_paid_in_cash_cannot_be_paid_again_with_the_salary(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    _record(w, acc, w.customers[0], p["NV002"], service)
    _pay(w, acc, w.customers[0], 1_000_000)
    _after_month(clock)
    _close(w, acc, w.ctx_for("chief_accountant"))
    _no_pay(w, acc, p)
    commissions.record_payout(s, acc, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                              amount_vnd=100_000, method="cash")

    def slip():
        rows = payroll.statement(s, acc, branch_id=w.branch_id, month=MONTH)["slips"]
        return next(x for x in rows if x["employee_id"] == p["NV002"].id)

    advance = slip()["adjustments"][0]["id"]
    assert _code(lambda: payroll.delete_adjustment(s, acc, advance)) == "advance_from_commission_payout"
    assert slip()["net_vnd"] == 0


def test_commission_earned_at_another_branch_is_paid_apart(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    chief = w.ctx_for("chief_accountant")
    other = setup.create_branch(s, w.owner, name="CN2", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    seller = employees.create_employee(s, w.owner, branch_id=other.id, code="CN2A", full_name="Vy", department="telesale")
    _record(w, acc, w.customers[0], p["NV002"], service, staff=[
        {"role": "performer", "employee_id": p["NV002"].id}, {"role": "seller", "employee_id": seller.id}])
    _pay(w, acc, w.customers[0], 1_000_000)
    _after_month(clock)
    _close(w, acc, chief)
    _no_pay(w, acc, p)
    payroll.close_month(s, acc, branch_id=w.branch_id, month=MONTH)
    pay = {"branch_id": w.branch_id, "month": MONTH, "employee_id": seller.id, "amount_vnd": 50_000}
    assert _code(lambda: commissions.record_payout(s, acc, method="salary", **pay)) == "commission_not_on_payslip"
    rows = commissions.record_payout(s, acc, method="cash", **pay)["employees"]
    assert next(r for r in rows if r["employee_id"] == seller.id)["remaining_vnd"] == 0


# ---------------------------------------------------------------- profit, reports, payroll


def test_corrections_by_hand_are_a_cost_and_show_in_the_ctv_month(world, clock):
    w, s = world, world.session
    acc, p, service = _setup(w)
    customers.set_collaborator(s, acc, w.customers[0].id, p["CTV001"].code)
    _record(w, acc, w.customers[0], p["NV002"], service)
    _pay(w, acc, w.customers[0], 1_000_000)
    for who, amount in (("NV002", 300_000), ("CTV001", 20_000)):
        commissions.add_adjustment(s, acc, branch_id=w.branch_id, month=MONTH, employee_id=p[who].id, amount_vnd=amount,
                                   reason="bù thêm")
    _after_month(clock)
    _close(w, acc, w.ctx_for("chief_accountant"))
    month = collaborators.detail(s, acc, p["CTV001"].id)["months"][0]
    assert month["accrued_vnd"] == 50_000
    _no_pay(w, acc, p)
    payroll.close_month(s, acc, branch_id=w.branch_id, month=MONTH)
    done = payroll.record_expense(s, acc, branch_id=w.branch_id, month=MONTH, paid_on=date(2026, 12, 31))
    report = profit.report(s, w.owner, w.branch_id, date(2026, 12, 1), date(2026, 12, 31))
    assert report["commission_vnd"] + report["expenses_vnd"] == done["totals"]["cost_vnd"]


def test_tier_in_the_profit_report_does_not_depend_on_the_range(world, clock):
    w, s = world, world.session
    acc, p, _ = _setup(w)
    commissions.set_rule(s, w.owner, role="referrer", kind="tiered", employee_id=p["NV003"].id, tiers=[
        {"from_vnd": 0, "percent": 2.5}, {"from_vnd": 100_000_000, "percent": 4}])
    big = _service(w, "BIG", 60_000_000)
    clock.set(datetime(2026, 12, 20, 9, tzinfo=VN))
    for customer, month, day in ((0, 10, 14), (1, 11, 14), (2, 12, 14), (3, 12, 15)):
        _record(w, acc, w.customers[customer], p["NV002"], big, done_at=datetime(2026, month, day, 9, tzinfo=VN), staff=[
            {"role": "performer", "employee_id": p["NV002"].id}, {"role": "referrer", "employee_id": p["NV003"].id}])

    def cost(first, last):
        return profit.report(s, w.owner, w.branch_id, first, last)["commission_referrer_vnd"]

    assert cost(date(2026, 10, 1), date(2026, 12, 31)) == 1_500_000 * 2 + 4_800_000
    assert cost(date(2026, 12, 14), date(2026, 12, 14)) == 2_400_000  # December reached the higher tier


def test_kpi_revenue_is_what_was_charged(world, clock):
    w = world
    acc, p, service = _setup(w)
    _record(w, acc, w.customers[0], p["NV002"], service, discount_vnd=400_000)
    day = date(2026, 12, 14)
    report = reports.kpi(w.session, w.owner, branch_id=w.branch_id, start_day=day, end_day=day)
    assert report["performers"][0]["revenue_vnd"] == report["channels"][0]["revenue_vnd"] == 600_000


def test_hours_are_not_in_the_future_twice_or_in_a_closed_month(world, clock):
    w, s = world, world.session
    acc, p, _ = _setup(w)
    manager, hoa = w.ctx_for("manager"), w.employees["Hoa"]
    clock.set(vn(9))
    attendance.check_in(s, manager, employee_id=hoa.id, method="manual")
    clock.set(vn(12))
    with pytest.raises(InvalidRequest):
        attendance.check_out(s, manager, employee_id=hoa.id, method="manual", at=vn(23))
    attendance.check_out(s, manager, employee_id=hoa.id, method="manual")
    clock.set(vn(20))
    assert _code(lambda: attendance.check_in(s, manager, employee_id=hoa.id, method="manual", at=vn(11))) == \
        "attendance_overlap"
    _after_month(clock)
    _close(w, acc, w.ctx_for("chief_accountant"))
    _no_pay(w, acc, p)
    payroll.close_month(s, acc, branch_id=w.branch_id, month=MONTH)
    assert _code(lambda: attendance.check_in(s, manager, employee_id=hoa.id, method="manual", at=vn(9, day=28))) == \
        "payroll_month_closed"
    assert _code(lambda: leave.create_request(s, manager, employee_id=hoa.id, leave_type="annual",
                                              start_day=date(2026, 12, 29), end_day=date(2026, 12, 30))) == \
        "payroll_month_closed"


def test_branch_accountant_does_not_change_the_whole_company(world, clock):
    w, s = world, world.session
    clock.set(vn(10))
    other = setup.create_branch(s, w.owner, name="CN2", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    user = setup.create_staff_account(s, w.owner, email="kt@spa.test", full_name="KT", password="Spa-test-pass-26",
                                      role="accountant", branch_id=w.branch_id, employee_id=None)
    local = resolve_context(s, user.id, None)
    periods.set_lock(s, w.owner, date(2026, 12, 12), None)
    with pytest.raises(Forbidden):
        periods.set_lock(s, local, None, "mở lại sổ")
    assert periods.status(s, local)["can_edit"] is False
    with pytest.raises(Forbidden):
        payroll.update_settings(s, local, standard_workdays=20)
    rent = expenses.create_recurring(s, w.owner, branch_id=other.id, name="Thuê", category="rent",
                                     amount_vnd=15_000_000, day_of_month=5)
    with pytest.raises(NotFound):
        expenses.record_expense(s, local, branch_id=w.branch_id, category="rent", description="x", amount_vnd=1_000,
                                method="cash", recurring_id=rent.id)


# ---------------------------------------------------------------- taking money, plans


def _done(w, n=0, **kw):
    return bookings.record_service(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[n].id,
                                   employee_id=w.employees["Hoa"].id, service_id=w.facial.id, **kw)


def _plan(w, n=0, items=None):
    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[n].id, title="KH",
                               items=items or [{"service_id": w.facial.id}])
    finance.accept_plan(w.session, w.owner, plan.id)
    return plan, [i["id"] for i in finance.get_plan(w.session, w.owner, plan.id)["items"]]


def _take(w, amount, n=0, **kw):
    return finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[n].id,
                                  amount_vnd=amount, method="cash", **kw)


def test_the_same_work_is_not_collected_twice(world, clock):
    w = world
    clock.set(vn(10))
    visit = _done(w)
    _take(w, 500_000)
    assert _code(lambda: _take(w, 500_000, purpose="service", booking_id=visit.id)) == "payment_exceeds_due"
    plan, (line,) = _plan(w, 1)
    finance.complete_item(w.session, w.owner, line)
    _take(w, 500_000, 1)
    assert _code(lambda: _take(w, 500_000, 1, plan_id=plan.id)) == "payment_exceeds_due"
    # Money kept for a plan does not stop them paying for a visit, nor another plan's instalments.
    plan, _ = _plan(w, 2)
    _take(w, 500_000, 2, plan_id=plan.id)
    visit = _done(w, 2)
    assert _take(w, 500_000, 2, booking_id=visit.id).purpose == "service"
    second, _ = _plan(w, 2, [{"service_id": w.laser.id}])
    assert _take(w, 1_200_000, 2, plan_id=second.id).purpose == "service"


def test_visit_tied_to_a_plan_line_stays_in_its_day(world, clock):
    w, s = world, world.session
    clock.set(vn(10, day=10))
    visit = _done(w)
    clock.set(vn(10))

    def work():
        return receivables.report(s, w.owner, start_day=date(2026, 12, 1), end_day=date(2026, 12, 12))["totals"]["work_vnd"]

    _, (line,) = _plan(w)
    finance.complete_item(s, w.owner, line, booking_id=visit.id)
    assert work() == 500_000  # still on 10/12, not today
    assert _code(lambda: bookings.set_charged(s, w.owner, visit.id, 100_000)) == "charged_by_plan_line"
    periods.set_lock(s, w.owner, date(2026, 12, 12), None)
    assert _code(lambda: finance.undo_item(s, w.owner, line)) == "period_locked"


def test_stopped_plan_and_refund_waiting_elsewhere(world, clock):
    w, s = world, world.session
    clock.set(vn(10))
    plan, lines = _plan(w, items=[{"service_id": w.facial.id}, {"service_id": w.laser.id}])
    finance.complete_item(s, w.owner, lines[0])
    finance.cancel_plan(s, w.owner, plan.id, "dừng")
    finance.undo_item(s, w.owner, lines[0])
    out = finance.get_plan(s, w.owner, plan.id)
    assert out["status"] == "cancelled" and {i["status"] for i in out["items"]} == {"cancelled"}
    accountant = w.ctx_for("accountant")
    plan, _ = _plan(w, 1)
    _take(w, 500_000, 1, plan_id=plan.id)
    _take(w, 2_000_000, 1, purpose="advance")
    ask = {"branch_id": w.branch_id, "customer_id": w.customers[1].id, "method": "cash", "reason": "khách đổi ý"}
    finance.request_refund(s, accountant, amount_vnd=1_000_000, **ask)
    assert finance.request_refund(s, accountant, amount_vnd=500_000, plan_id=plan.id, **ask).amount_vnd == 500_000


def test_hidden_customer_buys_no_package(world, clock):
    w, s = world, world.session
    package = packages.create_package(s, w.owner, code="G", name="Gói", price_vnd=1_000_000,
                                      items=[{"service_id": w.facial.id, "sessions": 2}])
    customer_lifecycle.hide(s, w.owner, w.customers[0].id, "trùng")
    with pytest.raises(NotFound):
        packages.sell(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, package_id=package.id)


# ---------------------------------------------------------------- invoices


def test_a_visit_is_billed_once_and_later_work_is_billed(world, clock):
    w, s = world, world.session
    setup_invoices(w, clock)
    invoices.save_settings(s, w.owner, auto_issue="completed")
    clock.set(vn(10))
    visit = _done(w)
    auto_invoices.after_change(s, w.org_id, w.branch_id, w.customers[0].id)
    _, (line,) = _plan(w)
    finance.complete_item(s, w.owner, line, booking_id=visit.id)
    auto_invoices.after_change(s, w.org_id, w.branch_id, w.customers[0].id)
    assert tax.vat(s, w.owner, "2026-12")["output_vat_vnd"] == 45_455
    finance.undo_item(s, w.owner, line)
    invoices.save_settings(s, w.owner, auto_issue="off")
    _done(w, plan_item_id=line)
    assert invoices.unbilled(s, w.owner, w.branch_id)["amount_vnd"] == 500_000


def test_outdated_draft_is_not_issued_and_a_replaced_invoice_leaves_the_ledger(world, clock):
    w, s = world, world.session
    setup_invoices(w, clock)
    clock.set(vn(10))
    visit = _done(w)

    def draft():
        keys = [x["key"] for x in invoices.unbilled(s, w.owner, w.branch_id)["work"]]
        return invoices.create_for_customer(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, work_keys=keys)

    stale = draft()
    bookings.set_charged(s, w.owner, visit.id, 300_000)
    assert _code(lambda: invoices.issue(s, w.owner, stale.id)) == "invoice_draft_outdated"
    s.rollback()
    invoices.delete_draft(s, w.owner, stale.id)
    first = invoices.issue(s, w.owner, draft().id)
    assert first.total_vnd == 300_000
    accounting.run(s, w.org_id)
    again = invoices.replace(s, w.owner, first.id, reason="sai", agreement_note=None)
    invoices.issue(s, w.owner, again.id)
    clock.advance(minutes=1)
    accounting.run(s, w.org_id)
    posted = [json.loads(r.lines_json) for r in s.execute(select(LedgerRecord).where(
        LedgerRecord.entity == "invoice")).scalars()]
    assert sorted(len(lines) > 0 for lines in posted) == [False, True]


# ---------------------------------------------------------------- stock


@pytest.fixture
def goods(world, clock):
    w, s = world, world.session
    clock.set(vn(10))
    w.other = setup.create_branch(s, w.owner, name="CN2", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    w.supplier = expenses.create_supplier(s, w.owner, name="NCC")
    w.oil = inventory.create_material(s, w.owner, code="DAU", name="Dầu", unit="chai")
    w.receive = lambda branch_id, quantity, cost=50_000: inventory.receive_goods(
        s, w.owner, branch_id=branch_id, supplier_id=w.supplier.id,
        lines=[{"material_id": w.oil.id, "quantity": quantity, "unit_cost_vnd": cost}])
    w.shelf = lambda branch_id: next((r["on_hand"], r["value_vnd"], sum(l["left"] for l in r["lots"]))
                                     for r in inventory.stock(s, w.owner, branch_id)["materials"])
    return w


def test_goods_received_after_negative_stock_settle_it(goods):
    w, s = goods, goods.session
    inventory.use_manually(s, w.owner, branch_id=w.branch_id, material_id=w.oil.id, quantity=4)
    w.receive(w.branch_id, 10)
    assert w.shelf(w.branch_id) == (6.0, 300_000, 6.0)
    inventory.use_manually(s, w.owner, branch_id=w.branch_id, material_id=w.oil.id, quantity=6)
    assert w.shelf(w.branch_id) == (0.0, 0, 0)


def test_stock_leaves_the_branch_that_did_the_work(goods):
    w, s = goods, goods.session
    w.receive(w.branch_id, 10)
    w.receive(w.other.id, 10)
    lot = s.execute(select(StockLot).where(StockLot.branch_id == w.branch_id)).scalar_one()
    with pytest.raises(NotFound):
        inventory.use_manually(s, w.owner, branch_id=w.other.id, material_id=w.oil.id, quantity=4, lot_id=lot.id)
    inventory.set_norms(s, w.owner, w.facial.id, [{"material_id": w.oil.id, "quantity": 1}])
    catalog.create_resource(s, w.owner, branch_id=w.other.id, name="Phòng", resource_type="room")
    mai = employees.create_employee(s, w.owner, branch_id=w.other.id, code="K9", full_name="Vy", department="technician")
    employees.set_skills(s, w.owner, mai.id, [(w.facial.id, 1)])
    _, (line,) = _plan(w)
    visit = bookings.record_service(s, w.owner, branch_id=w.other.id, customer_id=w.customers[0].id, employee_id=mai.id,
                                    service_id=w.facial.id)
    finance.complete_item(s, w.owner, line, booking_id=visit.id)
    assert (w.shelf(w.branch_id)[0], w.shelf(w.other.id)[0]) == (10.0, 9.0)
    # The evening report counts it once, although the visit's own usage was put back first.
    facts = inventory.report_facts(s, s.get(Branch, w.other.id), date(2026, 12, 14))
    assert facts["material_cost_vnd"] == 50_000


def test_voided_receipt_price_and_other_customers_plan_line(goods):
    w, s = goods, goods.session
    w.receive(w.branch_id, 10)
    wrong = w.receive(w.branch_id, 1, 5_000_000)
    inventory.void_goods_receipt(s, w.owner, wrong.id, "nhầm giá")
    assert w.oil.last_cost_vnd == 50_000
    lab = expenses.create_supplier(s, w.owner, name="Labo", kind="lab")
    _, (line,) = _plan(w, 1)
    with pytest.raises(NotFound):
        inventory.create_lab_order(s, w.owner, branch_id=w.branch_id, supplier_id=lab.id, customer_id=w.customers[0].id,
                                   description="Mão sứ", due_day=date(2026, 12, 20), plan_item_id=line)
