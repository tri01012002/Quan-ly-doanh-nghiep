"""The accountant's own work, end to end, against the Excel "Nghiệp vụ kế toán" (sheet 5, Luồng 1-6 and the error
cases), acting AS the accountant (not as the owner): record a service done with its price and discount, record
who took part, take the money in one or several payments, deposits on a plan, receipts, commission on what was
paid, and the reports. Also the defects found while running those flows on the demo:

- a role left with no part (``share`` null, as the screen sends it) was refused;
- commission "trả bao nhiêu trích bấy nhiêu" let one customer's money pay another customer's older work;
- the per-employee report credited only the performer of a plan line done in a visit;
- the cashier could not open a customer's account to take the money.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.main import create_app
from spa.models import Booking, BookingStaff, Customer, User
from spa.services import audit, bookings, catalog, commissions, customers, employees, finance, periods, revenue_reports
from tests.conftest import vn
from tests.test_accounting_roles import _excel_defaults
from tests.test_api import API, auth, login

MONTH = "2026-12"


def _setup(w):
    """Excel defaults, the accountant, a CTV and the staff who take part (codes as in the Excel test data)."""
    _excel_defaults(w)
    s, o = w.session, w.owner
    people = {code: employees.create_employee(s, o, branch_id=w.branch_id, code=code, full_name=name, department=dept)
              for code, name, dept in (("NV001", "An tư vấn", "reception"), ("NV002", "Bình bác sĩ", "doctor"),
                                       ("NV003", "Chi giới thiệu", "telesale"), ("NV004", "Dung phụ tá", "assistant"),
                                       ("CTV001", "Em CTV", "collaborator"))}
    service = catalog.create_service(s, o, code="DVA", name="Dịch vụ A", category="spa", duration_minutes=60,
                                     buffer_minutes=0, price_vnd=1_200_000, resource_types=["room"])
    return w.ctx_for("accountant"), people, service


def _lines(w, ctx, booking_id):
    out = commissions.statement(w.session, ctx, branch_id=w.branch_id, month=MONTH)
    return {(l["role"], l["employee_code"]): l for l in out["lines"] if l["booking_id"] == booking_id}


# --------------------------------------------------------------------------- Luồng 1, 5, 6

def test_accountant_records_a_service_who_took_part_and_takes_the_money(world):
    """Luồng 1 / 5 / 6 as the accountant: TC-KT-001 (khách), 002 (mã CTV), 003 (doanh thu, giảm giá), 004-009
    (nhân viên, 60/40, một người hai vai trò), 010 (tiền mặt), 015 (phiếu thu có chữ ký), 016-019 (hoa hồng)."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    customer = customers.create_customer(s, accountant, full_name="Khách hàng A", phone="0911222333")
    customers.set_collaborator(s, accountant, customer.id, "CTV001")
    commissions.set_rule(s, w.owner, role="seller", kind="percent", percent=5, service_id=service.id)
    commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=10, service_id=service.id)
    commissions.set_rule(s, w.owner, role="collaborator", kind="percent", percent=3, service_id=service.id)

    booking = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=customer.id,
                                      employee_id=p["NV002"].id, service_id=service.id, discount_vnd=200_000,
                                      idempotency_key="rec-1")
    assert (booking.status, booking.price_vnd, booking.charged_vnd) == ("completed", 1_200_000, 1_000_000)
    assert booking.created_by_user_id == accountant.user_id
    # The same request again (a double click) gives the same visit, not a second one.
    again = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=customer.id,
                                    employee_id=p["NV002"].id, service_id=service.id, discount_vnd=200_000,
                                    idempotency_key="rec-1", done_at=booking.start_at)
    assert again.id == booking.id
    assert s.execute(select(Booking).where(Booking.customer_id == customer.id)).scalars().all() == [booking]

    account = finance.customer_account(s, accountant, customer.id)
    assert (account["charged_vnd"], account["paid_vnd"], account["balance_vnd"]) == (1_000_000, 0, 1_000_000)
    assert [h["booking_id"] for h in account["history"] if h["type"] == "visit"] == [booking.id]

    # Who took part, as the screen sends it: no part for a role with one person (share null).
    staff = commissions.set_booking_staff(s, accountant, booking.id, [
        {"role": "performer", "employee_id": p["NV002"].id, "share": None},
        {"role": "seller", "employee_id": p["NV001"].id, "share": 60},
        {"role": "seller", "employee_id": p["NV003"].id, "share": 40},
        {"role": "referrer", "employee_id": p["NV001"].id, "share": None},
        {"role": "assistant", "employee_id": p["NV004"].id, "share": None},
    ])
    roles = {r["role"]: [(x["code"], x["share_pct"]) for x in r["people"]] for r in staff["roles"]}
    assert roles == {"performer": [("NV002", 100)], "seller": [("NV001", 60), ("NV003", 40)],
                     "referrer": [("NV001", 100)], "assistant": [("NV004", 100)],
                     "collaborator": [("CTV001", 100)]}  # the customer's CTV, without being entered

    # Not paid yet: nothing earned (commission on payment).
    assert all(l["commission_vnd"] == 0 for l in _lines(w, accountant, booking.id).values())

    payment = finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=customer.id,
                                     amount_vnd=1_000_000, method="cash", purpose="service")
    receipt = finance.receipt(s, accountant, payment.id)
    assert receipt["receipt_no"].startswith("PT") and receipt["amount_vnd"] == 1_000_000
    assert receipt["customer_name"] == "Khách hàng A" and receipt["customer_phone"] == "0911222333"
    assert receipt["amount_in_words"] == "Một triệu đồng" and receipt["balance_after_vnd"] == 0

    lines = _lines(w, accountant, booking.id)
    assert lines[("performer", "NV002")]["commission_vnd"] == 100_000  # 10% of 1.000.000
    assert lines[("seller", "NV001")]["commission_vnd"] == 30_000      # 5% of 1.000.000, 60%
    assert lines[("seller", "NV003")]["commission_vnd"] == 20_000      # 40%
    assert lines[("collaborator", "CTV001")]["commission_vnd"] == 30_000
    assert lines[("referrer", "NV001")]["rule_scope"] is None  # no policy for that role: 0, shown as missing
    assert lines[("referrer", "NV001")]["commission_vnd"] == 0

    # Reports of the day: revenue after discount, money in, each person's part, the CTV's customers.
    day = vn(0).date()
    totals = revenue_reports.revenue(s, accountant, start_day=day, end_day=day)["totals"]
    assert (totals["list_vnd"], totals["discount_vnd"], totals["revenue_vnd"]) == (1_200_000, 200_000, 1_000_000)
    assert (totals["collected_vnd"], totals["cash_vnd"]) == (1_000_000, 1_000_000)
    rows = {r["code"]: r for r in revenue_reports.by_employee(s, accountant, start_day=day, end_day=day)["rows"]}
    assert (rows["NV001"]["seller_vnd"], rows["NV001"]["referrer_vnd"], rows["NV003"]["seller_vnd"]) == \
        (600_000, 1_000_000, 400_000)
    ctv = revenue_reports.by_collaborator(s, accountant, start_day=day, end_day=day)["rows"]
    assert [(r["code"], r["revenue_vnd"]) for r in ctv] == [("CTV001", 1_000_000)]

    # Logged for the history (TC-KT-028; who did it is checked over HTTP, where the request names the user).
    chief = w.ctx_for("chief_accountant")
    recorded = audit.list_changes(s, chief, entity_type="booking_recorded")
    assert [r.entity_id for r in recorded] == [booking.id] and recorded[0].created_at is not None


def test_recording_a_service_is_checked(world, clock):
    """Error cases of KT-003: wrong employee, a CTV as performer, discount above the price, a time later than now,
    a closed period, and roles without "revenue.record" (Thu ngân: "Không mặc định")."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    c = w.customers[0]
    common = {"branch_id": w.branch_id, "customer_id": c.id, "service_id": service.id}
    with pytest.raises(NotFound) as err:
        bookings.record_service(s, accountant, employee_id=p["CTV001"].id, **common)
    assert err.value.code == "employee_not_found"
    with pytest.raises(InvalidRequest) as err:
        bookings.record_service(s, accountant, employee_id=p["NV002"].id, discount_vnd=1_200_001, **common)
    assert err.value.code == "invalid_discount"
    with pytest.raises(InvalidRequest) as err:
        bookings.record_service(s, accountant, employee_id=p["NV002"].id, done_at=vn(9), **common)  # now is 7:00
    assert err.value.code == "done_in_future"
    with pytest.raises(Forbidden):
        bookings.record_service(s, w.ctx_for("cashier"), employee_id=p["NV002"].id, **common)

    clock.set(vn(8, day=16))
    periods.set_lock(s, w.ctx_for("chief_accountant"), vn(0, day=15).date(), None)
    with pytest.raises(Conflict) as err:  # 14/12 is in the closed books
        bookings.record_service(s, accountant, employee_id=p["NV002"].id, done_at=vn(10), **common)
    assert err.value.code == "period_locked"
    done = bookings.record_service(s, accountant, employee_id=p["NV002"].id, done_at=vn(7, day=16), **common)
    assert done.start_at == vn(7, day=16)


def test_parts_of_a_role(world):
    """Quy tắc hoa hồng "Nhiều nhân viên cùng vai trò": parts given (60/40 or 2 and 1) are kept; none given means
    equal parts; some given and some not is refused; nobody twice in one role; a CTV only in the CTV role."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    booking = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                      employee_id=p["NV002"].id, service_id=service.id)

    def parts():
        s.expire_all()
        return sorted((r.role, r.share_bp) for r in s.execute(
            select(BookingStaff).where(BookingStaff.booking_id == booking.id)).scalars())

    commissions.set_booking_staff(s, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id, "share": None},
        {"role": "seller", "employee_id": p["NV003"].id, "share": None}])
    assert parts() == [("seller", 5000), ("seller", 5000)]
    commissions.set_booking_staff(s, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id},
        {"role": "seller", "employee_id": p["NV003"].id},
        {"role": "seller", "employee_id": p["NV004"].id}])
    assert parts() == [("seller", 3333), ("seller", 3333), ("seller", 3334)]
    for staff, code in (
        ([{"role": "seller", "employee_id": p["NV001"].id, "share": 60},
          {"role": "seller", "employee_id": p["NV003"].id, "share": None}], "invalid_share"),
        ([{"role": "seller", "employee_id": p["NV001"].id}, {"role": "seller", "employee_id": p["NV001"].id}],
         "staff_duplicate"),
        ([{"role": "collaborator", "employee_id": p["NV001"].id}], "collaborator_role_mismatch"),
        ([{"role": "performer", "employee_id": p["CTV001"].id}], "collaborator_role_mismatch"),
    ):
        with pytest.raises(InvalidRequest) as err:
            commissions.set_booking_staff(s, accountant, booking.id, staff)
        assert err.value.code == code
    assert parts() == [("seller", 3333), ("seller", 3333), ("seller", 3334)]  # refusals change nothing


# --------------------------------------------------------------------------- Luồng 4, error cases

def test_several_payments_debt_and_commission_on_what_was_paid(world):
    """Luồng 4: TC-KT-013 (giao dịch 3 triệu trả 1 + 2 triệu), TC-KT-014 (còn nợ 2 triệu), thu trùng, thu vượt số
    phải thu, and commission only on the part paid (no commission on a service not paid)."""
    w = world
    s = w.session
    accountant, p, _ = _setup(w)
    service = catalog.create_service(s, w.owner, code="SU", name="Bọc sứ", category="dental", duration_minutes=60,
                                     buffer_minutes=0, price_vnd=4_500_000, resource_types=["room"])
    commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=10, service_id=service.id)
    c = w.customers[1]
    booking = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=c.id,
                                      employee_id=p["NV002"].id, service_id=service.id, discount_vnd=1_500_000)
    pay = {"branch_id": w.branch_id, "customer_id": c.id, "purpose": "service"}
    finance.record_payment(s, accountant, amount_vnd=1_000_000, method="cash", **pay)
    assert finance.customer_account(s, accountant, c.id)["balance_vnd"] == 2_000_000
    assert _lines(w, accountant, booking.id)[("performer", "NV002")]["commission_vnd"] == 100_000  # 1/3 paid

    with pytest.raises(Conflict) as err:
        finance.record_payment(s, accountant, amount_vnd=1_000_000, method="cash", **pay)
    assert err.value.code == "payment_duplicate"
    with pytest.raises(Conflict) as err:
        finance.record_payment(s, accountant, amount_vnd=2_000_001, method="bank_transfer", **pay)
    assert (err.value.code, err.value.details["due_vnd"]) == ("payment_exceeds_due", 2_000_000)

    finance.record_payment(s, accountant, amount_vnd=2_000_000, method="bank_transfer", reference="CK01", **pay)
    account = finance.customer_account(s, accountant, c.id)
    assert (account["charged_vnd"], account["paid_vnd"], account["balance_vnd"]) == (3_000_000, 3_000_000, 0)
    assert _lines(w, accountant, booking.id)[("performer", "NV002")]["commission_vnd"] == 300_000


def test_one_customers_money_never_pays_another_customers_work(world, clock):
    """Commission on payment: money a customer pays (not tied to a service) pays that customer's oldest work, not
    an older unpaid service of someone else."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=10, service_id=service.id)
    clock.set(vn(8, day=10))
    old = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                  employee_id=p["NV002"].id, service_id=service.id)  # never paid
    clock.set(vn(8, day=14))
    new = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                  employee_id=p["NV002"].id, service_id=service.id)
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[1].id,
                           amount_vnd=1_200_000, method="cash")
    old_line = _lines(w, accountant, old.id)[("performer", "NV002")]
    new_line = _lines(w, accountant, new.id)[("performer", "NV002")]
    assert (old_line["paid_vnd"], old_line["commission_vnd"]) == (0, 0)
    assert (new_line["paid_vnd"], new_line["commission_vnd"]) == (1_200_000, 120_000)


# --------------------------------------------------------------------------- Luồng 3

def test_accountant_plan_deposit_line_done_and_the_rest(world):
    """Luồng 3: the accountant makes the transaction (quote / plan), the customer agrees, a 500.000đ deposit
    (TC-KT-011), the line is recorded as done in a visit with who took part, the deposit is set off and the rest
    taken; the reports credit everyone recorded on that visit."""
    w = world
    s = w.session
    accountant, p, _ = _setup(w)
    service = catalog.create_service(s, w.owner, code="TT", name="Tẩy trắng", category="dental", duration_minutes=60,
                                     buffer_minutes=0, price_vnd=2_500_000, resource_types=["room"])
    c = w.customers[2]
    customers.set_collaborator(s, accountant, c.id, "CTV001")
    with pytest.raises(InvalidRequest) as err:  # a deposit is for a plan or a booked service
        finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=500_000,
                               method="cash", purpose="deposit")
    assert err.value.code == "deposit_needs_service"

    plan = finance.create_plan(s, accountant, branch_id=w.branch_id, customer_id=c.id, title="Tẩy trắng",
                               items=[{"service_id": service.id, "quantity": 1}])
    finance.accept_plan(s, accountant, plan.id)
    deposit = finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=500_000,
                                     method="cash", purpose="deposit", plan_id=plan.id)
    assert deposit.purpose == "deposit"
    item_id = finance.get_plan(s, accountant, plan.id)["items"][0]["id"]

    with pytest.raises(InvalidRequest) as err:
        bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=c.id, employee_id=p["NV002"].id,
                                plan_item_id=item_id, discount_vnd=100_000)
    assert err.value.code == "discount_with_plan_item"
    visit = bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=c.id,
                                    employee_id=p["NV002"].id, plan_item_id=item_id)
    with pytest.raises(Conflict) as err:  # the line is done once (its only line done, the plan is completed)
        bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=c.id, employee_id=p["NV002"].id,
                                plan_item_id=item_id)
    assert err.value.code == "plan_not_accepted"
    assert finance.get_plan(s, accountant, plan.id)["status"] == "completed"
    commissions.set_booking_staff(s, accountant, visit.id, [
        {"role": "performer", "employee_id": p["NV002"].id}, {"role": "seller", "employee_id": p["NV001"].id}])

    out = finance.get_plan(s, accountant, plan.id)
    assert out["items"][0]["status"] == "done" and out["items"][0]["booking_id"] == visit.id
    assert (out["value_vnd"], out["paid_vnd"], out["remaining_vnd"]) == (2_500_000, 500_000, 2_000_000)
    assert finance.customer_account(s, accountant, c.id)["balance_vnd"] == 2_000_000  # the deposit is set off
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=2_000_000,
                           method="cash", purpose="service", plan_id=plan.id)
    assert finance.get_plan(s, accountant, plan.id)["remaining_vnd"] == 0
    assert finance.customer_account(s, accountant, c.id)["balance_vnd"] == 0

    day = vn(0).date()
    rows = {r["code"]: r for r in revenue_reports.by_employee(s, accountant, start_day=day, end_day=day)["rows"]}
    assert rows["NV002"]["performer_vnd"] == 2_500_000
    assert rows["NV001"]["seller_vnd"] == 2_500_000          # was left out for a plan line done in a visit
    assert rows["CTV001"]["collaborator_vnd"] == 2_500_000   # and agrees with the CTV report
    ctv = revenue_reports.by_collaborator(s, accountant, start_day=day, end_day=day)["rows"]
    assert [(r["code"], r["revenue_vnd"]) for r in ctv] == [("CTV001", 2_500_000)]


# --------------------------------------------------------------------------- roles around the money desk

def test_cashier_opens_the_account_to_take_money_but_does_not_refund(world):
    """Phân quyền, Thu ngân: xem khách, thu tiền, phiếu thu "Có" (so the customer's account and plans open); ghi
    nhận doanh thu "Không mặc định", hoàn tiền "Không". A role with neither cannot read accounts."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    c = w.customers[3]
    plan = finance.create_plan(s, accountant, branch_id=w.branch_id, customer_id=c.id, title="Gói",
                               items=[{"service_id": service.id}])
    finance.accept_plan(s, accountant, plan.id)
    cashier = w.ctx_for("cashier")
    assert finance.customer_account(s, cashier, c.id)["customer"]["id"] == c.id
    assert finance.get_plan(s, cashier, plan.id)["id"] == plan.id
    assert finance.quotes(s, cashier, w.branch_id) is not None
    payment = finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c.id, amount_vnd=300_000,
                                     method="cash", purpose="deposit", plan_id=plan.id)
    assert finance.receipt(s, cashier, payment.id)["receipt_no"] == payment.receipt_no
    with pytest.raises(Forbidden):
        finance.request_refund(s, cashier, branch_id=w.branch_id, customer_id=c.id, amount_vnd=10_000,
                               method="cash", reason="Khách đổi ý")
    with pytest.raises(Forbidden):
        finance.refund_requests(s, cashier, w.branch_id)
    with pytest.raises(Forbidden):
        bookings.record_service(s, cashier, branch_id=w.branch_id, customer_id=c.id, employee_id=p["NV002"].id,
                                service_id=service.id)
    with pytest.raises(Forbidden):  # telesale: not a planner, takes no money, records no revenue
        finance.customer_account(s, w.ctx_for("telesale"), c.id)


def test_accounting_roles_see_the_customers_contact_details(world):
    """Phân quyền "Xem thông tin khách hàng": thu ngân, kế toán, kế toán trưởng "Có" (phone not masked)."""
    w = world
    _excel_defaults(w)
    c = w.session.get(Customer, w.customers[0].id)
    # Since 26/12/2026: of the customers with a visit, a receipt or a plan at the branch; the front desk of its own.
    assert customers.to_out(w.session, w.ctx_for("cashier"), [c])[0]["phone"] != c.phone
    bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=c.id, service_id=w.facial.id,
                            start_at=vn(10), idempotency_key=w.key())
    for role in ("cashier", "accountant", "chief_accountant"):
        assert customers.to_out(w.session, w.ctx_for(role), [c])[0]["phone"] == c.phone, role
    front = w.ctx_for("receptionist")
    assert customers.to_out(w.session, front, [c])[0]["phone"] != c.phone
    c.assigned_user_id = front.user_id
    w.session.commit()
    assert customers.to_out(w.session, front, [c])[0]["phone"] == c.phone
    assert customers.to_out(w.session, w.ctx_for("assistant"), [c])[0]["phone"] != c.phone


def test_refund_asked_by_the_accountant_approved_by_the_chief(world):
    """TC-KT-020 (hoàn 300.000đ), TC-KT-021 (hoàn toàn bộ): Kế toán lập, Kế toán trưởng phê duyệt; nobody approves
    their own; not more than was paid."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    c = w.customers[4]
    bookings.record_service(s, accountant, branch_id=w.branch_id, customer_id=c.id, employee_id=p["NV002"].id,
                            service_id=service.id, discount_vnd=200_000)
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=1_000_000,
                           method="cash")
    chief = w.ctx_for("chief_accountant")
    with pytest.raises(Conflict) as err:
        finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=1_000_001,
                               method="cash", reason="Vượt")
    assert err.value.code == "refund_exceeds_paid"
    partial = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=300_000,
                                     method="cash", reason="Hoàn một phần")
    with pytest.raises(Forbidden):
        finance.approve_refund(s, accountant, partial.id)
    finance.approve_refund(s, chief, partial.id)
    assert finance.customer_account(s, accountant, c.id)["paid_vnd"] == 700_000
    rest = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c.id, amount_vnd=700_000,
                                  method="bank_transfer", reason="Hoàn toàn bộ phần còn lại")
    finance.approve_refund(s, chief, rest.id)
    assert finance.customer_account(s, accountant, c.id)["paid_vnd"] == 0


# --------------------------------------------------------------------------- over HTTP

def test_record_and_staff_over_http(world):
    """POST /bookings/record and PUT /bookings/{id}/staff with "share": null, as the screen sends them; the
    cashier is refused by the server, not only by a hidden button."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    cashier, chief = w.ctx_for("cashier"), w.ctx_for("chief_accountant")
    emails = {name: s.get(User, ctx.user_id).email
              for name, ctx in (("acc", accountant), ("cash", cashier), ("chief", chief))}
    s.commit()
    with TestClient(create_app()) as client:
        token = login(client, emails["acc"])
        body = {"branch_id": w.branch_id, "customer_id": w.customers[0].id, "employee_id": p["NV002"].id,
                "service_id": service.id, "discount_vnd": 200_000, "idempotency_key": "http-1"}
        r = client.post(f"{API}/bookings/record", headers=auth(token), json=body)
        assert r.status_code == 201, r.text
        booking = r.json()
        assert (booking["status"], booking["charged_vnd"]) == ("completed", 1_000_000)
        r = client.put(f"{API}/bookings/{booking['id']}/staff", headers=auth(token), json={"staff": [
            {"role": "performer", "employee_id": p["NV002"].id, "share": None},
            {"role": "seller", "employee_id": p["NV001"].id, "share": 60},
            {"role": "seller", "employee_id": p["NV003"].id, "share": 40}]})
        assert r.status_code == 200, r.text
        assert {x["code"]: x["share_pct"] for role in r.json()["roles"] if role["role"] == "seller"
                for x in role["people"]} == {"NV001": 60, "NV003": 40}
        r = client.post(f"{API}/bookings/record", headers=auth(token),
                        json={**body, "idempotency_key": "http-2", "done_at": (vn(9)).isoformat()})
        assert (r.status_code, r.json()["error"]["code"]) == (422, "done_in_future")

        # The history shows who recorded it and when (TC-KT-028, 037): the accountant and the chief accountant.
        assert client.get(f"{API}/config-changes", headers=auth(token)).status_code == 200
        token_chief = login(client, emails["chief"])
        rows = client.get(f"{API}/config-changes", headers=auth(token_chief),
                          params={"entity_type": "booking_recorded"}).json()
        assert [(r["entity_id"], r["user_id"]) for r in rows] == [(booking["id"], accountant.user_id)]
        assert rows[0]["actor_name"] and rows[0]["created_at"]

        token = login(client, emails["cash"])
        r = client.post(f"{API}/bookings/record", headers=auth(token), json={**body, "idempotency_key": "http-3"})
        assert r.status_code == 403
        assert client.get(f"{API}/finance/customers/{w.customers[0].id}", headers=auth(token)).status_code == 200
