"""Accounting module against the Excel "Nghiệp vụ kế toán" (D:/Nghiep_Vu_Ke_Toan.xlsx): its permission matrix,
commission rules and test cases TC-KT-001 … TC-KT-028. Each test names the cases it covers.

The world fixture is an existing spa (front desk keeps taking payments, see conftest); the matrix test resets the
permissions to the Excel defaults first.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.main import create_app
from spa.models import BookingStaff, Customer, Payment, RolePermission
from spa.services import (
    audit,
    bookings,
    catalog,
    commissions,
    customers,
    employees,
    finance,
    periods,
    permissions,
    revenue_reports,
    shifts,
)
from tests.conftest import vn
from tests.test_api import API, auth, login

MONTH = "2026-12"

# Excel sheet "Phân quyền": role -> permission -> expected by default. "Theo quyền" / "Không mặc định" = False by
# default but grantable; "Không" = never (see NEVER_EXPECTED). Changed by the later request (22/12/2026, TC-KT-036,
# 037): the accountant locks the books and sees the history by default.
EXCEL_DEFAULTS = {
    "customers.view": {"cashier": True, "accountant": True, "chief_accountant": True, "receptionist": True},
    "customers.contact": {"cashier": True, "accountant": True, "chief_accountant": True, "receptionist": True},
    "customers.collaborator": {"cashier": False, "accountant": True, "chief_accountant": True, "receptionist": True},
    "revenue.record": {"cashier": False, "accountant": True, "chief_accountant": True},
    "payments.collect": {"cashier": True, "accountant": True, "chief_accountant": True, "manager": False,
                         "receptionist": False},
    "refunds.request": {"cashier": False, "accountant": True, "chief_accountant": True, "manager": False,
                        "receptionist": False},
    "refunds.approve": {"cashier": False, "accountant": False, "chief_accountant": True, "manager": False,
                        "receptionist": False},
    "commissions.configure": {"cashier": False, "accountant": False, "chief_accountant": True, "manager": False,
                              "receptionist": False},
    "reports.accounting": {"cashier": False, "accountant": True, "chief_accountant": True, "manager": True,
                           "receptionist": False},
    "books.lock": {"cashier": False, "accountant": True, "chief_accountant": True, "manager": False,
                   "receptionist": False},
    "audit.view": {"cashier": False, "accountant": True, "chief_accountant": True, "manager": False,
                   "receptionist": False},
}
NEVER_EXPECTED = {
    "refunds.request": ("cashier", "manager", "receptionist"),
    "refunds.approve": ("cashier", "manager", "receptionist"),
    "commissions.configure": ("cashier", "receptionist"),
    "books.lock": ("cashier", "manager", "receptionist"),
    "audit.view": ("receptionist",),
}


def _excel_defaults(w) -> None:
    """Drop the existing-spa overrides: the spa starts from the Excel matrix."""
    for row in w.session.execute(select(RolePermission).where(RolePermission.organization_id == w.org_id)).scalars():
        w.session.delete(row)
    w.session.commit()
    w.session.info.pop("permissions_cache", None)


def _service(w, code="DVA", price=1_000_000):
    service = catalog.create_service(w.session, w.owner, code=code, name=f"Dịch vụ {code}", category="spa",
                                     duration_minutes=60, buffer_minutes=0, price_vnd=price, resource_types=["room"])
    w.extra_services = [*getattr(w, "extra_services", []), service.id]  # set_skills replaces the whole list
    for e in (w.employees["Hoa"], w.employees["Mai"], w.employees.get("NV002")):
        if e is not None:
            employees.set_skills(w.session, w.owner, e.id, [(w.facial.id, 2), (w.laser.id, 1)]
                                 + [(sid, 1) for sid in w.extra_services])
    return service


def _people(w):
    """NV001 tư vấn, NV002 thực hiện, NV003 giới thiệu, NV004 phụ tá, CTV001 cộng tác viên (Excel test data)."""
    s, o = w.session, w.owner
    out = {}
    for code, name, dept in (("NV001", "An tư vấn", "reception"), ("NV002", "Bình KTV", "technician"),
                             ("NV003", "Chi giới thiệu", "telesale"), ("NV004", "Dung phụ tá", "assistant"),
                             ("CTV001", "Em CTV", "collaborator")):
        out[code] = employees.create_employee(s, o, branch_id=w.branch_id, code=code, full_name=name, department=dept)
    w.employees["NV002"] = out["NV002"]
    # Hoa, Mai and NV002 work 8:00-18:00 from three days before to a day after the test day.
    shifts.create_shifts(s, o, [{"employee_id": e.id, "start_at": vn(8) + timedelta(days=d),
                                 "end_at": vn(18) + timedelta(days=d)}
                                for e in (w.employees["Hoa"], w.employees["Mai"], out["NV002"])
                                for d in (-3, -2, -1, 1) if not (e is not out["NV002"] and d == 0)])
    shifts.create_shifts(s, o, [{"employee_id": out["NV002"].id, "start_at": vn(8), "end_at": vn(18)}])
    return out


def _done_booking(w, service, customer=0, performer=None, start=None, charged=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id,
                                         customer_id=w.customers[customer].id, service_id=service.id,
                                         start_at=start or vn(9), employee_id=performer or w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    bookings.check_in(w.session, w.owner, booking.id)
    return bookings.complete(w.session, w.owner, booking.id, charged_vnd=charged)


# --------------------------------------------------------------------------- TC-KT-026: permission matrix

def test_permission_matrix_follows_excel_and_is_enforced_on_the_server(world):
    """TC-KT-026 (KT-034, KT-035): every role gets only what the matrix grants, "Không" cannot be granted, and a
    direct API call is refused like the screen."""
    w = world
    _excel_defaults(w)
    for key, expected in EXCEL_DEFAULTS.items():
        for role, allowed in expected.items():
            assert (key in permissions.allowed_for(w.session, w.org_id, role)) is allowed, (key, role)
    for key, roles in NEVER_EXPECTED.items():
        for role in roles:
            with pytest.raises(Forbidden) as err:
                permissions.set_matrix(w.session, w.owner, [{"permission": key, "role": role, "allowed": True}])
            assert err.value.code == "permission_never_allowed"
    # "Theo quyền": the owner may grant it, e.g. commission policies to an accountant.
    permissions.set_matrix(w.session, w.owner, [{"permission": "commissions.configure", "role": "accountant",
                                                 "allowed": True}])
    assert "commissions.configure" in permissions.allowed_for(w.session, w.org_id, "accountant")

    cashier, reception = w.ctx_for("cashier"), w.ctx_for("receptionist", w.employees["Lan"])
    accountant, chief = w.ctx_for("accountant"), w.ctx_for("chief_accountant")
    finance.record_payment(w.session, cashier, branch_id=w.branch_id, customer_id=w.customers[0].id,
                           amount_vnd=200_000, method="cash", purpose="advance")
    with pytest.raises(Forbidden):  # Lễ tân: thu tiền "Không mặc định"
        finance.record_payment(w.session, reception, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               amount_vnd=100_000, method="cash", purpose="advance")
    with pytest.raises(Forbidden):  # Thu ngân: hoàn tiền "Không"
        finance.request_refund(w.session, cashier, branch_id=w.branch_id, customer_id=w.customers[0].id,
                               amount_vnd=50_000, method="cash", reason="Khách đổi ý")
    with pytest.raises(Forbidden):  # Thu ngân: khóa sổ "Không"
        periods.set_lock(w.session, cashier, vn(0).date() - timedelta(days=1), None)
    with pytest.raises(Forbidden):  # Thu ngân: lịch sử thao tác, not by default
        audit.list_changes(w.session, cashier)
    assert periods.set_lock(w.session, accountant, vn(0).date() - timedelta(days=2), None)["locked_through"]
    assert periods.set_lock(w.session, chief, vn(0).date() - timedelta(days=1), None)["locked_through"]
    assert audit.list_changes(w.session, accountant) is not None
    assert audit.list_changes(w.session, chief) is not None

    # Same answers over HTTP, for a URL typed by hand.
    w.session.commit()
    app = create_app()
    with TestClient(app) as client:
        users = {}
        for role in ("cashier", "receptionist"):
            ctx = w.ctx_for(role)
            from spa.models import User  # noqa: PLC0415

            users[role] = w.session.get(User, ctx.user_id).email
        w.session.commit()
        token = login(client, users["cashier"], "Spa-test-pass-26")
        assert client.get(f"{API}/config-changes", headers=auth(token)).status_code == 403
        assert client.post(f"{API}/finance/refund-requests", headers=auth(token), json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "amount_vnd": 10_000, "method": "cash",
            "reason": "thử"}).status_code == 403
        token = login(client, users["receptionist"], "Spa-test-pass-26")
        assert client.post(f"{API}/finance/payments", headers=auth(token), json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "amount_vnd": 10_000,
            "method": "cash"}).status_code == 403
        me = client.get(f"{API}/auth/me", headers=auth(token)).json()
        assert "payments.collect" not in me["permissions"] and "customers.collaborator" in me["permissions"]


# --------------------------------------------------------------------------- TC-KT-001, 002

def test_accountant_creates_customer_and_records_the_ctv_code(world):
    """TC-KT-001 (tạo khách hàng), TC-KT-002 (gắn mã CTV001, lưu đúng mã)."""
    w = world
    _excel_defaults(w)
    people = _people(w)
    accountant = w.ctx_for("accountant")
    a = customers.create_customer(w.session, accountant, full_name="Khách hàng A", phone="0911222333", source="referral")
    assert a.code and w.session.get(Customer, a.id).full_name == "Khách hàng A"

    customers.set_collaborator(w.session, accountant, a.id, "ctv001")
    w.session.expire_all()
    out = customers.to_out(w.session, accountant, [w.session.get(Customer, a.id)])[0]
    assert (out["collaborator_code"], out["collaborator_name"]) == ("CTV001", "Em CTV")
    assert w.session.get(Customer, a.id).collaborator_id == people["CTV001"].id
    with pytest.raises(NotFound) as err:  # wrong code
        customers.set_collaborator(w.session, accountant, a.id, "CTV999")
    assert err.value.code == "collaborator_not_found"
    with pytest.raises(InvalidRequest) as err:  # a staff code is not a CTV code
        customers.set_collaborator(w.session, accountant, a.id, "NV001")
    assert err.value.code == "not_a_collaborator"
    assert w.session.get(Customer, a.id).collaborator_id == people["CTV001"].id  # unchanged by the refusals
    with pytest.raises(Forbidden):  # Thu ngân: gắn mã CTV "Không mặc định"
        customers.set_collaborator(w.session, w.ctx_for("cashier"), a.id, None)


# --------------------------------------------------------------------------- TC-KT-003 … 009

def test_revenue_and_everyone_who_took_part(world, clock):
    """TC-KT-003 (doanh thu dịch vụ A 1 triệu), 004 (tư vấn NV001), 005 (thực hiện NV002), 006 (giới thiệu NV003),
    007 (phụ tá NV004), 008 (NV001 60% / NV002 40%), 009 (NV001 vừa tư vấn vừa giới thiệu)."""
    w = world
    _excel_defaults(w)
    p = _people(w)
    service = _service(w)
    clock.set(vn(8))
    booking = _done_booking(w, service, performer=w.employees["Hoa"].id)
    accountant = w.ctx_for("accountant")
    bookings.set_charged(w.session, accountant, booking.id, 900_000)  # 10% giảm giá
    out = commissions.set_booking_staff(w.session, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id},
        {"role": "performer", "employee_id": p["NV002"].id},
        {"role": "referrer", "employee_id": p["NV003"].id},
        {"role": "assistant", "employee_id": p["NV004"].id},
    ])
    roles = {r["role"]: [(x["code"], x["share_pct"]) for x in r["people"]] for r in out["roles"]}
    assert roles == {"seller": [("NV001", 100)], "performer": [("NV002", 100)], "referrer": [("NV003", 100)],
                     "assistant": [("NV004", 100)]}

    # Several in one role (60 / 40) and one person in two roles.
    commissions.set_booking_staff(w.session, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id, "share": 60},
        {"role": "seller", "employee_id": p["NV002"].id, "share": 40},
        {"role": "referrer", "employee_id": p["NV001"].id},
        {"role": "performer", "employee_id": p["NV002"].id},
    ])
    w.session.expire_all()
    rows = {(r.role, r.employee_id): r.share_bp for r in w.session.execute(
        select(BookingStaff).where(BookingStaff.booking_id == booking.id)).scalars()}
    assert rows == {("seller", p["NV001"].id): 6000, ("seller", p["NV002"].id): 4000,
                    ("referrer", p["NV001"].id): 10000, ("performer", p["NV002"].id): 10000}
    # Parts given as 2 parts / 1 part.
    commissions.set_booking_staff(w.session, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id, "share": 2},
        {"role": "seller", "employee_id": p["NV002"].id, "share": 1}])
    assert sorted(r.share_bp for r in w.session.execute(select(BookingStaff)).scalars()) == [3333, 6667]

    with pytest.raises(InvalidRequest) as err:  # the same person twice in a role
        commissions.set_booking_staff(w.session, accountant, booking.id, [
            {"role": "seller", "employee_id": p["NV001"].id, "share": 50},
            {"role": "seller", "employee_id": p["NV001"].id, "share": 50}])
    assert err.value.code == "staff_duplicate"
    with pytest.raises(InvalidRequest) as err:  # a staff member is not a CTV
        commissions.set_booking_staff(w.session, accountant, booking.id, [
            {"role": "collaborator", "employee_id": p["NV001"].id}])
    assert err.value.code == "collaborator_role_mismatch"
    with pytest.raises(Forbidden):  # Thu ngân: ghi nhận doanh thu "Không mặc định"
        commissions.set_booking_staff(w.session, w.ctx_for("cashier"), booking.id, [])

    day = revenue_reports.revenue(w.session, accountant, start_day=vn(0).date(), end_day=vn(0).date())
    assert (day["totals"]["revenue_vnd"], day["totals"]["list_vnd"], day["totals"]["discount_vnd"]) == \
        (900_000, 1_000_000, 100_000)


# --------------------------------------------------------------------------- TC-KT-010 … 014

def test_cash_deposit_advance_installments_and_debt(world, clock):
    """TC-KT-010 (thu tiền mặt 1 triệu), 011 (đặt cọc 500.000), 012 (tạm ứng 2 triệu), 013 (3 triệu trả 1 + 2),
    014 (tổng 3 triệu, đã thu 1 triệu: còn nợ 2 triệu); thu trùng và thu vượt bị chặn."""
    w = world
    _excel_defaults(w)
    clock.set(vn(8))
    cashier = w.ctx_for("cashier")
    s = w.session
    service = _service(w)
    big = _service(w, "DV3", 3_000_000)
    c0, c1, c2 = (w.customers[i].id for i in range(3))

    # TC-010: a service of 1 million done, paid in cash.
    _done_booking(w, service, customer=0)
    paid = finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c0, amount_vnd=1_000_000,
                                  method="cash", purpose="service")
    assert (paid.kind, paid.purpose, paid.amount_vnd, paid.receipt_no[:2]) == ("payment", "service", 1_000_000, "PT")
    assert finance.balances(s, w.org_id, [c0])[c0]["balance"] == 0
    with pytest.raises(Conflict) as err:  # nothing more is owed
        finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c0, amount_vnd=1_000, method="cash",
                               purpose="service")
    assert err.value.code == "payment_exceeds_due"

    # TC-011: a deposit for a booked service, before it is done; used up when it is done.
    booked, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, customer_id=c1, service_id=service.id,
                                        start_at=vn(14), employee_id=w.employees["Mai"].id, idempotency_key=w.key())
    deposit = finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c1, amount_vnd=500_000,
                                     method="bank_transfer", booking_id=booked.id, purpose="deposit", reference="FT1")
    assert (deposit.purpose, deposit.booking_id) == ("deposit", booked.id)
    assert finance.balances(s, w.org_id, [c1])[c1]["balance"] == -500_000  # paid ahead
    clock.set(vn(15))
    bookings.check_in(s, w.owner, booked.id)
    bookings.complete(s, w.owner, booked.id)
    assert finance.balances(s, w.org_id, [c1])[c1]["balance"] == 500_000  # deposit used up, 500.000 left
    finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c1, amount_vnd=500_000, method="card",
                           booking_id=booked.id, purpose="service", reference="4242")
    assert finance.balances(s, w.org_id, [c1])[c1]["balance"] == 0

    # TC-012: an advance of 2 million.
    advance = finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c2, amount_vnd=2_000_000,
                                     method="cash", purpose="advance")
    assert advance.purpose == "advance" and finance.balances(s, w.org_id, [c2])[c2]["balance"] == -2_000_000
    with pytest.raises(Conflict) as err:  # double click
        finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c2, amount_vnd=2_000_000,
                               method="cash", purpose="advance")
    assert err.value.code == "payment_duplicate"
    finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c2, amount_vnd=2_000_000, method="cash",
                           purpose="advance", allow_duplicate=True)  # really a second one
    with pytest.raises(InvalidRequest):
        finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c2, amount_vnd=10_000, method="cash",
                               purpose="deposit")  # a deposit is for a service

    # TC-013 / 014: a transaction of 3 million paid in two goes.
    c3 = w.customers[3].id
    _done_booking(w, big, customer=3, start=vn(16))
    finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c3, amount_vnd=1_000_000, method="cash",
                           purpose="service")
    debts = finance.debts(s, w.ctx_for("accountant"), w.branch_id)
    row = next(r for r in debts["owing"] if r["customer_id"] == c3)
    assert (row["charged_vnd"], row["paid_vnd"], row["balance_vnd"]) == (3_000_000, 1_000_000, 2_000_000)
    with pytest.raises(Conflict):  # more than the 2 million still owed
        finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c3, amount_vnd=2_500_000,
                               method="cash", purpose="service")
    finance.record_payment(s, cashier, branch_id=w.branch_id, customer_id=c3, amount_vnd=2_000_000,
                           method="bank_transfer", purpose="service", reference="FT2")
    account = finance.customer_account(s, w.owner, c3)
    assert (account["charged_vnd"], account["paid_vnd"], account["balance_vnd"]) == (3_000_000, 3_000_000, 0)
    assert len([h for h in account["history"] if h["type"] == "payment"]) == 2


# --------------------------------------------------------------------------- TC-KT-015

def test_receipt_has_the_details_and_a_place_for_the_customer_to_sign(world, clock):
    """TC-KT-015: phiếu thu 1 triệu có thông tin và khu vực chữ ký khách hàng."""
    w = world
    clock.set(vn(8))
    service = _service(w)
    _done_booking(w, service)
    accountant = w.ctx_for("accountant")
    paid = finance.record_payment(w.session, accountant, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                  amount_vnd=1_000_000, method="cash")
    r = finance.receipt(w.session, accountant, paid.id)
    assert r["receipt_no"] == paid.receipt_no and r["amount_vnd"] == 1_000_000
    assert r["amount_in_words"].lower().startswith("một triệu")
    assert r["customer_name"] == "Khách 1" and r["customer_code"] and r["purpose_label"] == "Thu tiền dịch vụ"
    assert r["received_by"] and r["spa_name"]
    page = open("web/src/features/cashier/PaymentDialogs.jsx", encoding="utf-8").read()
    assert "receipt-signatures" in page and "(Ký, ghi rõ họ tên)" in page and "Khách hàng {refund ? 'nhận tiền' : 'nộp tiền'}" in page


# --------------------------------------------------------------------------- TC-KT-016 … 019, commission rules

def test_commission_per_role_split_ctv_and_policy_dates(world, clock):
    """TC-KT-016 (hoa hồng tư vấn), 017 (thực hiện), 018 (CTV001), 019 (chia 60% / 40%, tổng đúng); một người hai vai
    trò, chính sách đổi có ngày hiệu lực, không tính trùng, không bỏ sót."""
    w = world
    _excel_defaults(w)
    p = _people(w)
    service = _service(w)
    chief = w.ctx_for("chief_accountant")
    accountant = w.ctx_for("accountant")
    with pytest.raises(Forbidden):  # Kế toán: cấu hình hoa hồng "Theo quyền"
        commissions.set_rule(w.session, accountant, role="seller", kind="percent", percent=5)
    s = w.session
    commissions.set_rule(s, chief, role="seller", kind="percent", percent=5)        # tư vấn 5%
    commissions.set_rule(s, chief, role="performer", kind="percent", percent=10)    # thực hiện 10%
    commissions.set_rule(s, chief, role="referrer", kind="fixed", amount_vnd=30_000)  # giới thiệu 30.000
    commissions.set_rule(s, chief, role="assistant", kind="percent", percent=2)
    commissions.set_rule(s, chief, role="collaborator", kind="percent", percent=3)  # CTV 3%
    # From the 10th the consultants get 6%: services before keep 5%.
    commissions.set_rule(s, chief, role="seller", kind="percent", percent=6, effective_from=vn(0).date())

    customers.set_collaborator(s, accountant, w.customers[0].id, "CTV001")
    clock.set(vn(8))
    booking = _done_booking(w, service, customer=0, performer=p["NV002"].id, charged=1_000_001)
    commissions.set_booking_staff(s, accountant, booking.id, [
        {"role": "seller", "employee_id": p["NV001"].id, "share": 60},
        {"role": "seller", "employee_id": p["NV003"].id, "share": 40},
        {"role": "performer", "employee_id": p["NV002"].id},
        {"role": "referrer", "employee_id": p["NV001"].id},                 # NV001 also brought the customer
        {"role": "assistant", "employee_id": p["NV004"].id},
    ])
    # Commission on payment (trả bao nhiêu trích bấy nhiêu): nothing until the customer pays, all once paid in full.
    report = commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)
    assert report["total_vnd"] == 0 and len(report["lines"]) == 6
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[0].id,
                           amount_vnd=1_000_001, method="cash")
    report = commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)
    lines = {(l["role"], l["employee_code"]): l for l in report["lines"]}
    # Seller 6% of 1.000.001 = 60.000,06 -> 60.000, split 60/40 -> 36.000 / 24.000 (adds up exactly).
    assert lines[("seller", "NV001")]["commission_vnd"] == 36_000
    assert lines[("seller", "NV003")]["commission_vnd"] == 24_000
    assert lines[("performer", "NV002")]["commission_vnd"] == 100_000
    assert lines[("referrer", "NV001")]["commission_vnd"] == 30_000      # second role of NV001, paid separately
    assert lines[("assistant", "NV004")]["commission_vnd"] == 20_000
    assert lines[("collaborator", "CTV001")]["commission_vnd"] == 30_000  # the CTV code on the customer
    assert len(report["lines"]) == 6  # nobody twice, nobody missing
    nv001 = next(e for e in report["employees"] if e["code"] == "NV001")
    assert (nv001["seller_vnd"], nv001["referrer_vnd"], nv001["total_vnd"]) == (36_000, 30_000, 66_000)
    assert report["total_vnd"] == 36_000 + 24_000 + 100_000 + 30_000 + 20_000 + 30_000

    # Odd split rounding: 3 people on 100.000 at 5% (5.000) -> parts add up to 5.000.
    assert commissions.split(5_000, [3334, 3333, 3333]) == [1_667, 1_667, 1_666]
    assert sum(commissions.split(1_001, [6000, 4000])) == 1_001

    # A service done before the new policy keeps the old rate (5%).
    clock.set(vn(8) - timedelta(days=3))
    early = _done_booking(w, service, customer=1, performer=p["NV002"].id, start=vn(9) - timedelta(days=3))
    commissions.set_booking_staff(s, accountant, early.id, [{"role": "seller", "employee_id": p["NV001"].id},
                                                            {"role": "performer", "employee_id": p["NV002"].id}])
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[1].id,
                           amount_vnd=1_000_000, method="cash")
    clock.set(vn(10))
    report = commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)
    assert next(l for l in report["lines"] if l["booking_id"] == early.id and l["role"] == "seller")[
        "commission_vnd"] == 50_000


def test_refunds_partial_and_full_with_approval_and_commission_adjusted(world, clock):
    """TC-KT-020 (hoàn một phần 300.000), TC-KT-021 (hoàn toàn bộ 1 triệu, kế toán trưởng phê duyệt); hoàn vượt số đã
    thu bị chặn; hoa hồng của dịch vụ được điều chỉnh theo số hoàn."""
    w = world
    _excel_defaults(w)
    p = _people(w)
    s = w.session
    service = _service(w)
    accountant, chief = w.ctx_for("accountant"), w.ctx_for("chief_accountant")
    commissions.set_rule(s, chief, role="performer", kind="percent", percent=10)
    clock.set(vn(8))
    booking = _done_booking(w, service, customer=0, performer=p["NV002"].id)
    c0 = w.customers[0].id
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c0, amount_vnd=1_000_000, method="cash")

    partial = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c0, amount_vnd=300_000,
                                     method="cash", reason="Khách không hài lòng một phần", booking_id=booking.id)
    with pytest.raises(Forbidden):  # an accountant does not approve (Kế toán trưởng: Phê duyệt)
        finance.approve_refund(s, accountant, partial.id)
    payment = finance.approve_refund(s, chief, partial.id)
    assert (payment.kind, payment.amount_vnd, payment.booking_id) == ("refund", 300_000, booking.id)
    assert finance.balances(s, w.org_id, [c0])[c0]["paid"] == 700_000
    line = next(l for l in commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)["lines"]
                if l["role"] == "performer")
    assert (line["base_vnd"], line["commission_vnd"]) == (700_000, 70_000)  # 10% of what was kept

    with pytest.raises(Conflict) as err:  # more than what is left
        finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c0, amount_vnd=800_000,
                               method="cash", reason="Hoàn quá số đã thu")
    assert err.value.code == "refund_exceeds_paid"
    full = finance.request_refund(s, chief, branch_id=w.branch_id, customer_id=c0, amount_vnd=700_000,
                                  method="cash", reason="Hoàn nốt toàn bộ", booking_id=booking.id)
    with pytest.raises(Forbidden) as err:  # nobody approves their own request
        finance.approve_refund(s, chief, full.id)
    assert err.value.code == "refund_self_approval"
    finance.approve_refund(s, w.owner, full.id)
    assert finance.balances(s, w.org_id, [c0])[c0]["paid"] == 0
    refunds = s.execute(select(Payment).where(Payment.kind == "refund")).scalars().all()
    assert sum(r.amount_vnd for r in refunds) == 1_000_000  # 300.000 + 700.000 = toàn bộ 1 triệu
    line = next(l for l in commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)["lines"]
                if l["role"] == "performer")
    assert line["commission_vnd"] == 0  # all given back: no commission

    # A refund in a later month leaves that month alone and makes a negative line then (less is paid).
    clock.set(vn(8) + timedelta(days=1))
    other = _done_booking(w, service, customer=1, performer=p["NV002"].id, start=vn(9) + timedelta(days=1))
    c1 = w.customers[1].id
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=c1, amount_vnd=1_000_000, method="cash")
    clock.set(vn(10) + timedelta(days=25))  # January
    req = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=c1, amount_vnd=400_000,
                                 method="cash", reason="Bảo hành", booking_id=other.id)
    finance.approve_refund(s, chief, req.id)
    january = commissions.statement(s, chief, branch_id=w.branch_id, month="2027-01")
    adj = [l for l in january["lines"] if l["earlier"]]
    assert [(l["paid_vnd"], l["base_vnd"], l["commission_vnd"]) for l in adj] == [(-400_000, -400_000, -40_000)]
    assert january["employees"][0]["adjustments_vnd"] == -40_000
    december = commissions.statement(s, chief, branch_id=w.branch_id, month=MONTH)
    assert next(l for l in december["lines"] if l["booking_id"] == other.id)["commission_vnd"] == 100_000


# --------------------------------------------------------------------------- TC-KT-022 … 025

def test_reports_day_month_employee_ctv_commission_and_cash_count(world, clock):
    """TC-KT-022 (doanh thu ngày), 023 (doanh thu tháng), 024 (báo cáo hoa hồng), KT-029 (theo nhân viên), KT-030
    (theo CTV), TC-KT-025 (đối soát tiền mặt 2 triệu, hiển thị đúng chênh lệch)."""
    w = world
    _excel_defaults(w)
    p = _people(w)
    s = w.session
    service = _service(w)
    accountant, chief = w.ctx_for("accountant"), w.ctx_for("chief_accountant")
    commissions.set_rule(s, chief, role="performer", kind="percent", percent=10)
    customers.set_collaborator(s, accountant, w.customers[1].id, "CTV001")
    clock.set(vn(8) - timedelta(days=1))
    _done_booking(w, service, customer=0, performer=p["NV002"].id, start=vn(9) - timedelta(days=1))
    clock.set(vn(8))
    _done_booking(w, service, customer=1, performer=p["NV002"].id, charged=800_000)
    _done_booking(w, service, customer=2, performer=w.employees["Hoa"].id, start=vn(11))
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[1].id, amount_vnd=800_000,
                           method="cash")
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[2].id,
                           amount_vnd=1_000_000, method="cash")
    finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[0].id,
                           amount_vnd=200_000, method="cash")

    today = vn(0).date()
    day = revenue_reports.revenue(s, accountant, start_day=today, end_day=today)
    assert (day["totals"]["services"], day["totals"]["revenue_vnd"], day["totals"]["collected_vnd"]) == \
        (2, 1_800_000, 2_000_000)
    month = revenue_reports.revenue(s, accountant, start_day=today.replace(day=1), end_day=today, group="month")
    assert [(r["period"], r["revenue_vnd"]) for r in month["rows"]] == [(MONTH, 2_800_000)]
    people = {r["code"]: r for r in revenue_reports.by_employee(s, accountant, start_day=today.replace(day=1),
                                                                 end_day=today)["rows"]}
    assert people["NV002"]["performer_vnd"] == 1_800_000 and people["KTV01"]["performer_vnd"] == 1_000_000
    ctv = revenue_reports.by_collaborator(s, accountant, start_day=today.replace(day=1), end_day=today)
    assert [(r["code"], r["customers_total"], r["revenue_vnd"]) for r in ctv["rows"]] == [("CTV001", 1, 800_000)]
    statement = commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)
    earned = {e["code"]: e["performer_vnd"] for e in statement["employees"]}
    # Commission on what each customer paid: NV002 10% of 200.000 (customer 0, paid in part) + 800.000; Hoa 10% of
    # the 1.000.000 customer 2 paid (that money never pays customer 0's older work).
    assert (earned["NV002"], earned["KTV01"]) == (100_000, 100_000)
    with pytest.raises(Forbidden):  # Lễ tân: xem báo cáo "Không mặc định"
        revenue_reports.revenue(s, w.ctx_for("receptionist"), start_day=today, end_day=today)

    # Cash count: 2 million taken in cash today; 1.950.000 counted -> 50.000 short, shown and explained.
    drawer = finance.drawer(s, accountant, w.branch_id)
    assert drawer["expected_cash_vnd"] == 2_000_000
    with pytest.raises(InvalidRequest):  # a difference needs a note
        finance.close_drawer(s, accountant, w.branch_id, counted_cash_vnd=1_950_000, kept_cash_vnd=0,
                             payment_count=drawer["payment_count"])
    closing = finance.close_drawer(s, accountant, w.branch_id, counted_cash_vnd=1_950_000, kept_cash_vnd=0,
                                   payment_count=drawer["payment_count"], note="Thiếu 50.000, đang kiểm tra")
    assert closing.difference_vnd == -50_000


# --------------------------------------------------------------------------- TC-KT-027, 028

def test_closed_books_refuse_changes_and_every_change_is_logged(world, clock):
    """TC-KT-027 (khóa kỳ: không sửa được dữ liệu kỳ đã khóa trái quyền), TC-KT-028 (lịch sử thao tác: người sửa và
    thời gian)."""
    w = world
    _excel_defaults(w)
    _people(w)
    s = w.session
    service = _service(w)
    accountant, chief = w.ctx_for("accountant"), w.ctx_for("chief_accountant")
    clock.set(vn(8) - timedelta(days=2))
    old = _done_booking(w, service, start=vn(9) - timedelta(days=2))
    clock.set(vn(8))
    booking = _done_booking(w, service, customer=1)

    audit.set_actor(s, accountant)
    bookings.set_charged(s, accountant, booking.id, 950_000)  # a correction today
    paid = finance.record_payment(s, accountant, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                  amount_vnd=950_000, method="cash")
    audit.set_actor(s, chief)
    log = audit.list_changes(s, chief)
    charged = next(r for r in log if r.entity_type == "booking_charged")
    assert charged.actor_name == s.get(type(s.get(__import__("spa.models", fromlist=["User"]).User, accountant.user_id)),
                                       accountant.user_id).full_name
    assert charged.created_at is not None and '"charged_vnd": [1000000, 950000]' in charged.changes_json
    assert any(r.entity_type == "payment" and r.entity_id == paid.id for r in log)

    with pytest.raises(Forbidden):  # Thu ngân: khóa sổ "Không"
        periods.set_lock(s, w.ctx_for("cashier"), vn(0).date() - timedelta(days=1), None)
    periods.set_lock(s, accountant, vn(0).date() - timedelta(days=1), None)  # kế toán khóa sổ (TC-KT-036)
    with pytest.raises(Conflict) as err:  # the closed day cannot be changed
        bookings.set_charged(s, accountant, old.id, 500_000)
    assert err.value.code == "period_locked"
    assert bookings.set_charged(s, accountant, booking.id, 900_000).charged_vnd == 900_000  # today is still open
    with pytest.raises(InvalidRequest):  # reopening needs a reason
        periods.set_lock(s, chief, None, None)
    assert periods.set_lock(s, chief, None, "Sửa sai số liệu ngày 17")["locked_through"] is None
