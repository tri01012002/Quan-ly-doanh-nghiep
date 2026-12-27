"""Managers limited to a branch and marketing: what they reach by calling the API directly (review of 26/12/2026)."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Forbidden
from spa.models import Customer, CustomerNote
from spa.services import crm, employees, expenses, permissions, setup
from spa.tenancy import resolve_context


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
