"""Managers limited to a branch and marketing: what they reach by calling the API directly (review of 26/12/2026)."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from spa.errors import Forbidden
from spa.models import CommissionAdjustment, Customer, CustomerNote
from spa.services import (
    bookings, commissions, crm, employees, expenses, finance, payroll, permissions, setup, timesheet,
)
from spa.tenancy import resolve_context
from tests.conftest import vn


@pytest.fixture
def two(world):
    w = world
    w.apec = setup.create_branch(w.session, w.owner, name="APEC", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    user = setup.create_staff_account(w.session, w.owner, email="ql@spa.test", full_name="Hà", role="manager",
                                      password="Spa-test-pass-26", branch_id=w.branch_id, employee_id=None)
    w.manager = resolve_context(w.session, user.id, None)
    return w


def test_branch_manager_leaves_the_other_branch_alone(two):
    w, s = two, two.session
    rent = expenses.create_recurring(s, w.owner, branch_id=w.apec.id, name="Mặt bằng", category="rent",
                                     amount_vnd=50_000_000, day_of_month=5)
    with pytest.raises(Forbidden):
        expenses.update_recurring(s, w.manager, rent.id, amount_vnd=1_000)
    permissions.set_matrix(s, w.owner, [{"permission": "staff.manage", "role": "manager", "allowed": True}])
    away = employees.create_employee(s, w.owner, branch_id=w.apec.id, code="BS09", full_name="BS. An", department="doctor")
    with pytest.raises(Forbidden):  # a login tied to that person would see their schedule, pay and customers
        setup.create_staff_account(s, w.manager, email="x@spa.test", full_name="X", role="doctor",
                                   password="Spa-test-pass-26", branch_id=w.branch_id, employee_id=away.id)


def test_marketing_sees_masked_contacts_on_both_customer_screens(two):
    w, s = two, two.session
    customer = s.get(Customer, w.customers[0].id)
    customer.date_of_birth, customer.email = date(1990, 5, 6), "khach@mail.test"
    s.add(CustomerNote(organization_id=w.org_id, customer_id=customer.id, kind="call", body="Số nhà 0912345678",
                       author_user_id=w.owner.user_id))
    s.commit()
    mkt = w.ctx_for("marketing")
    customer.assigned_user_id = mkt.user_id  # staff see only the customers given to them
    s.commit()
    row = next(r for r in crm.list_customers(s, mkt)["items"] if r["id"] == customer.id)
    page = crm.profile(s, mkt, customer.id)
    assert "*" in row["phone"] and "*" in page["phone"]
    assert row["email"] is None and page["date_of_birth"] is None
    assert crm.list_customers(s, mkt, q=customer.phone[-6:])["items"] == []
    assert crm.list_customers(s, mkt, q="khach@mail")["items"] == []
    assert not any("0912345678" in (i.get("detail") or "") for i in crm.timeline(s, mkt, customer.id))
    # The owner may give marketing the numbers back; the front desk has them anyway.
    permissions.set_matrix(s, w.owner, [{"permission": "customers.contact", "role": "marketing", "allowed": True}])
    assert crm.profile(s, mkt, customer.id)["phone"] == customer.phone
    assert crm.profile(s, w.ctx_for("receptionist"), customer.id)["phone"] == customer.phone


def _refused(call):
    with pytest.raises(Forbidden) as err:
        call()
    return err.value.code


def test_the_desk_does_not_lower_prices_past_the_free_discount(world, clock):
    w, s = world, world.session
    clock.set(vn(10))
    desk, manager, accountant = (w.ctx_for(role) for role in ("receptionist", "manager", "accountant"))
    customer = w.customers[0]
    customer.assigned_user_id = desk.user_id
    s.commit()

    def quote(ctx, **item):
        return finance.create_plan(s, ctx, branch_id=w.branch_id, customer_id=customer.id, title="KH",
                                   items=[{"service_id": w.facial.id, **item}])

    def done(ctx, **kw):
        return bookings.record_service(s, ctx, branch_id=w.branch_id, customer_id=customer.id,
                                       employee_id=w.employees["Hoa"].id, service_id=w.facial.id, **kw)

    for ctx in (desk, accountant):
        assert _refused(lambda ctx=ctx: quote(ctx, unit_price_vnd=1)) == "unit_price_needs_manager"
        s.rollback()
        assert _refused(lambda ctx=ctx: quote(ctx, discount_vnd=60_000)) == "discount_needs_manager"
        s.rollback()
    assert _refused(lambda: done(desk, discount_vnd=300_000)) == "discount_needs_manager"
    s.rollback()
    visit = done(desk, discount_vnd=50_000)  # 10%
    assert _refused(lambda: bookings.set_charged(s, desk, visit.id, 100_000)) == "discount_needs_manager"
    s.rollback()
    bookings.set_charged(s, manager, visit.id, 300_000)
    assert bookings.set_charged(s, desk, visit.id, 350_000).charged_vnd == 350_000  # up from what a manager allowed
    assert done(accountant, discount_vnd=300_000).charged_vnd == 200_000  # KT-003
    booked, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, service_id=w.facial.id, customer_id=customer.id,
                                        start_at=vn(11), employee_id=w.employees["Mai"].id, idempotency_key=w.key())
    clock.set(vn(11))
    bookings.check_in(s, w.owner, booked.id)
    assert _refused(lambda: bookings.complete(s, desk, booked.id, charged_vnd=1)) == "discount_needs_manager"
    s.rollback()
    # The way that is left: ask, and a manager decides.
    plan = quote(desk)
    line = finance.get_plan(s, desk, plan.id)["items"][0]["id"]
    asked = finance.request_discount(s, desk, line, discount_vnd=250_000, reason="Khách cũ giới thiệu")
    finance.decide_discount(s, manager, asked["id"], approve=True, note=None)
    assert finance.get_plan(s, desk, plan.id)["value_vnd"] == 250_000


@pytest.mark.parametrize("role", ["accountant", "chief_accountant"])
def test_nobody_enters_their_own_pay(world, clock, role):
    w, s = world, world.session
    clock.set(vn(10))
    me = employees.create_employee(s, w.owner, branch_id=w.branch_id, code="KT09", full_name="Linh", department="accounting")
    ctx, other = w.ctx_for(role, me), w.employees["Lan"]
    permissions.set_matrix(s, w.owner, [{"permission": "commissions.configure", "role": role, "allowed": True}])
    month = {"branch_id": w.branch_id, "month": "2026-12"}
    bonus = {**month, "kind": "bonus", "amount_vnd": 5_000_000, "note": "thưởng"}
    extra = {**month, "amount_vnd": 5_000_000, "reason": "bù thêm"}
    day = {"branch_id": w.branch_id, "day": date(2026, 12, 12), "code": "work", "reason": "quên chấm"}
    given = payroll.add_adjustment(s, w.owner, employee_id=me.id, **{**bonus, "kind": "deduction"})
    commissions.add_adjustment(s, w.owner, employee_id=me.id, **{**extra, "amount_vnd": -100_000})
    cut = s.execute(select(CommissionAdjustment.id)).scalar_one()
    rate = commissions.set_rule(s, w.owner, role="seller", kind="percent", percent=1, employee_id=me.id)["id"]
    for call in (
        lambda: payroll.set_pay(s, ctx, me.id, pay_type="monthly", base_salary_vnd=99_000_000),
        lambda: payroll.add_adjustment(s, ctx, employee_id=me.id, **bonus),
        lambda: payroll.delete_adjustment(s, ctx, given.id),
        lambda: commissions.add_adjustment(s, ctx, employee_id=me.id, **extra),
        lambda: commissions.delete_adjustment(s, ctx, cut),
        lambda: commissions.set_rule(s, ctx, role="seller", kind="percent", percent=50, employee_id=me.id),
        lambda: commissions.delete_rule(s, ctx, rate),
        lambda: timesheet.set_day(s, ctx, employee_id=me.id, **day),
    ):
        assert _refused(call) == "own_pay"
        s.rollback()
    # Everyone else's is still their job, and the owner enters anybody's.
    payroll.set_pay(s, ctx, other.id, pay_type="monthly", base_salary_vnd=9_000_000)
    payroll.add_adjustment(s, ctx, employee_id=other.id, **bonus)
    commissions.add_adjustment(s, ctx, employee_id=other.id, **extra)
    timesheet.set_day(s, ctx, employee_id=other.id, **day)
    payroll.set_pay(s, w.owner, me.id, pay_type="monthly", base_salary_vnd=12_000_000)
