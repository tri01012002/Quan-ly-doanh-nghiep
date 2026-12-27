"""Quản lý công và hoa hồng nhân viên (yêu cầu bổ sung cho Kế toán), the referrer (TC-KT-006), one person in
several roles, the CTV module, refunds per transaction:

- who took part in each service, saved with the service (tư vấn, thực hiện, giới thiệu, phụ tá, CTV), one person in
  several roles, the customer's referrer credited on their services;
- the timesheet (bảng công) from check-ins, leave, holidays and shifts, corrected with a reason, logged, and the
  payslip counting the same days;
- the month: closed by the accountant (chờ duyệt), approved by someone else (đã duyệt), paid (đã thanh toán), with
  adjustments only by permission and only in an open month, the summary table, reports and the Excel file;
- CTV: add with a referral code, edit, lock, their customers and what they earned / were paid / are owed;
- a refund for a chosen transaction, partial or full, not more than that transaction.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.main import create_app
from spa.models import Attendance, Booking, ConfigChange, LeaveRequest, PayrollAdjustment, User
from spa.services import (
    bookings,
    collaborators,
    commissions,
    customers,
    finance,
    payroll,
    timesheet,
)
from tests.conftest import VN, vn
from tests.test_accounting_roles import _excel_defaults, _people, _service
from tests.test_api import API, auth, login

MONTH = "2026-12"


def _setup(w):
    _excel_defaults(w)
    people = _people(w)
    service = _service(w)
    commissions.set_rule(w.session, w.owner, role="seller", kind="percent", percent=5)
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10)
    commissions.set_rule(w.session, w.owner, role="referrer", kind="percent", percent=2)
    commissions.set_rule(w.session, w.owner, role="collaborator", kind="percent", percent=3)
    return w.ctx_for("accountant"), people, service


def _record(w, ctx, customer, performer, service, staff=None, **kw):
    return bookings.record_service(w.session, ctx, branch_id=w.branch_id, customer_id=customer.id,
                                   employee_id=performer.id, service_id=service.id, staff=staff, **kw)


def _pay(w, ctx, customer, amount, **kw):
    return finance.record_payment(w.session, ctx, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=amount,
                                  method="cash", **kw)


def _after_month(clock):
    clock.set(datetime(2027, 1, 2, 9, tzinfo=VN))


# --------------------------------------------------------------------------- roles in a transaction

def test_referrer_on_the_customer_and_one_person_in_several_roles(world):
    """TC-KT-006: "Nhân viên giới thiệu" chosen from the staff, saved on the customer, credited on their services;
    one employee can be consultant and referrer in the same transaction, each role on its own line."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    customer = customers.create_customer(s, accountant, full_name="Khách giới thiệu", phone="0912000111")

    # A CTV is put by their code, not as the staff referrer; an employee who left cannot be chosen.
    with pytest.raises(InvalidRequest) as err:
        customers.set_referrer(s, accountant, customer.id, p["CTV001"].id)
    assert err.value.code == "referrer_is_collaborator"
    cashier = w.ctx_for("cashier")
    with pytest.raises(Forbidden):
        customers.set_referrer(s, cashier, customer.id, p["NV003"].id)
    customers.set_referrer(s, accountant, customer.id, p["NV003"].id)
    out = customers.to_out(s, accountant, [customer])[0]
    assert (out["referrer_code"], out["referrer_name"]) == ("NV003", "Chi giới thiệu")

    # Recorded with who took part in one go; the customer's referrer is credited without being listed again.
    booking = _record(w, accountant, customer, p["NV002"], service, staff=[
        {"role": "performer", "employee_id": p["NV002"].id},
        {"role": "seller", "employee_id": p["NV001"].id},
    ])
    _pay(w, accountant, customer, 1_000_000)
    lines = {(l["role"], l["employee_code"]): l["commission_vnd"]
             for l in commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)["lines"]
             if l["booking_id"] == booking.id}
    assert lines == {("performer", "NV002"): 100_000, ("seller", "NV001"): 50_000, ("referrer", "NV003"): 20_000}

    # The same person consults and refers on another service: two lines, each on its own rate.
    other = customers.create_customer(s, accountant, full_name="Khách hai vai trò", phone="0912000222")
    second = _record(w, accountant, other, p["NV002"], service, staff=[
        {"role": "performer", "employee_id": p["NV002"].id},
        {"role": "seller", "employee_id": p["NV001"].id},
        {"role": "referrer", "employee_id": p["NV001"].id},
    ])
    _pay(w, accountant, other, 1_000_000)
    data = commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)
    mine = [(l["role"], l["commission_vnd"]) for l in data["lines"]
            if l["booking_id"] == second.id and l["employee_code"] == "NV001"]
    assert sorted(mine) == [("referrer", 20_000), ("seller", 50_000)]
    # Who else took part in the service, with their part and amount, for the accountant's drill-down.
    line = next(l for l in data["lines"] if l["booking_id"] == second.id and l["role"] == "performer")
    assert {(x["code"], x["role"], x["commission_vnd"]) for x in line["participants"]} == {
        ("NV002", "performer", 100_000), ("NV001", "seller", 50_000), ("NV001", "referrer", 20_000)}

    # The summary counts the revenue of a service once for a person in two roles (no double counting).
    table = {r["code"]: r for r in commissions.summary(s, accountant, branch_id=w.branch_id, month=MONTH)["rows"]}
    assert table["NV001"]["revenue_vnd"] == 2_000_000 and table["NV001"]["seller_vnd"] == 100_000
    assert table["NV001"]["referrer_vnd"] == 20_000 and table["NV001"]["total_vnd"] == 120_000
    assert data["reconcile"]["ok"]


def test_recording_with_wrong_participants_saves_nothing(world):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    customer = w.customers[0]
    with pytest.raises(InvalidRequest) as err:  # the performer above is not among the performers listed
        _record(w, accountant, customer, p["NV002"], service,
                staff=[{"role": "performer", "employee_id": p["NV004"].id}])
    assert err.value.code == "performer_not_listed"
    with pytest.raises(InvalidRequest):  # a CTV in a staff role
        _record(w, accountant, customer, p["NV002"], service,
                staff=[{"role": "seller", "employee_id": p["CTV001"].id}])
    s.rollback()
    assert s.execute(select(Booking).where(Booking.customer_id == customer.id)).scalars().all() == []


# --------------------------------------------------------------------------- timesheet

def test_timesheet_from_check_ins_leave_shifts_corrected_with_a_reason(world, clock):
    w = world
    s = w.session
    accountant, _, _ = _setup(w)
    hoa, mai = w.employees["Hoa"], w.employees["Mai"]
    for day in (1, 2, 3):
        s.add(Attendance(organization_id=w.org_id, employee_id=hoa.id, check_in_at=datetime(2026, 12, day, 9, tzinfo=VN),
                         check_out_at=datetime(2026, 12, day, 17, tzinfo=VN), method="manual", late_minutes=0))
    s.add(LeaveRequest(organization_id=w.org_id, branch_id=w.branch_id, employee_id=hoa.id, leave_type="annual",
                       start_day=date(2026, 12, 4), end_day=date(2026, 12, 4), days=1, status="approved"))
    s.commit()
    payroll.update_settings(s, w.owner, holidays=["2026-12-25"])
    clock.set(vn(10, day=15))  # the shifts of the 14th are over: Mai did not come
    sheet = timesheet.sheet(s, accountant, branch_id=w.branch_id, start_day=date(2026, 12, 1),
                            end_day=date(2026, 12, 31))
    rows = {r["full_name"]: r for r in sheet["employees"]}
    assert rows["Hoa"]["days"]["2026-12-01"]["code"] == "work"
    assert rows["Hoa"]["days"]["2026-12-04"]["code"] == "annual"
    assert rows["Hoa"]["days"]["2026-12-25"]["code"] == "holiday"
    assert rows["Mai"]["days"]["2026-12-14"]["code"] == "absent"
    assert rows["Hoa"]["totals"]["worked_units"] == 3 and rows["Hoa"]["totals"]["paid_units"] == 5
    assert sheet["can_edit"]

    # Corrected only with a reason, not a day ahead, by who may (accountant yes, cashier no).
    with pytest.raises(InvalidRequest) as err:
        timesheet.set_day(s, accountant, branch_id=w.branch_id, employee_id=hoa.id, day=date(2026, 12, 3),
                          code="half", reason="")
    assert err.value.code == "timesheet_reason_required"
    with pytest.raises(InvalidRequest):
        timesheet.set_day(s, accountant, branch_id=w.branch_id, employee_id=hoa.id, day=date(2026, 12, 20),
                          code="work", reason="Làm bù")
    with pytest.raises(Forbidden):
        timesheet.set_day(s, w.ctx_for("cashier"), branch_id=w.branch_id, employee_id=hoa.id,
                          day=date(2026, 12, 3), code="half", reason="Về sớm")
    timesheet.set_day(s, accountant, branch_id=w.branch_id, employee_id=hoa.id, day=date(2026, 12, 3),
                      code="half", reason="Về sớm buổi chiều")
    timesheet.set_day(s, accountant, branch_id=w.branch_id, employee_id=mai.id, day=date(2026, 12, 14),
                      code="work", reason="Quên chấm công, quản lý xác nhận")
    rows = {r["full_name"]: r for r in timesheet.sheet(s, accountant, branch_id=w.branch_id,
                                                         start_day=date(2026, 12, 1),
                                                         end_day=date(2026, 12, 31))["employees"]}
    assert rows["Hoa"]["totals"]["worked_units"] == 2.5 and rows["Hoa"]["totals"]["adjusted_days"] == 1
    assert rows["Hoa"]["days"]["2026-12-03"]["auto_code"] == "work"
    assert rows["Mai"]["days"]["2026-12-14"]["code"] == "work"
    log = [c for c in timesheet.history(s, accountant, branch_id=w.branch_id) if c["entity_type"] == "timesheet"]
    assert len(log) == 2
    hoa_log = next(c for c in log if "Hoa" in c["label"])
    assert hoa_log["changes"]["day_kind"] == ["Đi làm", "Nửa công (sửa tay)"]
    assert hoa_log["changes"]["reason"] == [None, "Về sớm buổi chiều"]

    # The payslip counts the same days: half a day is half of a day's pay.
    payroll.set_pay(s, w.owner, hoa.id, pay_type="monthly", base_salary_vnd=2_600_000)
    slip = next(x for x in payroll.statement(s, w.owner, branch_id=w.branch_id, month=MONTH)["slips"]
                if x["full_name"] == "Hoa")
    assert slip["paid_days"] == 4.5  # 2.5 worked + 1 annual leave + the holiday
    assert slip["base_pay_vnd"] == 2_600_000 * 9 // 52  # 26 standard days, in half days

    # Back to what the system records.
    timesheet.set_day(s, accountant, branch_id=w.branch_id, employee_id=hoa.id, day=date(2026, 12, 3), code=None,
                      reason="Đã có giờ ra")
    rows = {r["full_name"]: r for r in timesheet.sheet(s, accountant, branch_id=w.branch_id,
                                                         start_day=date(2026, 12, 1),
                                                         end_day=date(2026, 12, 31))["employees"]}
    assert rows["Hoa"]["totals"]["worked_units"] == 3


# --------------------------------------------------------------------------- the month: close, approve, pay

def test_close_approve_pay_and_adjust_by_permission(world, clock):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    chief = w.ctx_for("chief_accountant")
    customer = w.customers[0]
    _record(w, accountant, customer, p["NV002"], service, staff=[
        {"role": "performer", "employee_id": p["NV002"].id}, {"role": "seller", "employee_id": p["NV001"].id}])
    _pay(w, accountant, customer, 1_000_000)

    # Adjustments: the accountant and the chief accountant (not the cashier), a reason, only while the month is open.
    with pytest.raises(Forbidden):
        commissions.add_adjustment(s, w.ctx_for("cashier"), branch_id=w.branch_id, month=MONTH,
                                   employee_id=p["NV001"].id, amount_vnd=10_000, reason="Thưởng")
    with pytest.raises(InvalidRequest):
        commissions.add_adjustment(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV001"].id,
                                   amount_vnd=10_000, reason="")
    data = commissions.add_adjustment(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV001"].id,
                                      amount_vnd=-5_000, reason="Trừ sai sót hồ sơ", role="seller")
    nv1 = next(e for e in data["employees"] if e["code"] == "NV001")
    assert (nv1["seller_vnd"], nv1["manual_vnd"], nv1["total_vnd"]) == (50_000, -5_000, 45_000)
    assert data["reconcile"] == {"lines_vnd": 150_000, "adjustments_vnd": -5_000, "employees_vnd": 145_000, "ok": True}

    _after_month(clock)
    closed = commissions.close_month(s, accountant, branch_id=w.branch_id, month=MONTH)
    assert (closed["state"], closed["state_label"]) == ("pending", "Chờ duyệt")
    assert closed["total_vnd"] == 145_000
    with pytest.raises(Conflict):  # closed figures are not changed freely
        commissions.add_adjustment(s, chief, branch_id=w.branch_id, month=MONTH, employee_id=p["NV001"].id,
                                   amount_vnd=1_000, reason="Thêm")
    with pytest.raises(Forbidden):  # the accountant confirms, someone else approves
        commissions.approve_month(s, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Conflict) as err:
        commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                                  amount_vnd=50_000, method="cash")
    assert err.value.code == "commission_not_approved"
    approved = commissions.approve_month(s, chief, branch_id=w.branch_id, month=MONTH, note="Đã đối chiếu")
    assert approved["state"] == "approved" and approved["approved_by"] and approved["approval_note"] == "Đã đối chiếu"

    # Paid in cash while payroll is open: an advance on the payroll, so the payslip does not pay it twice.
    with pytest.raises(InvalidRequest) as err:
        commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                                  amount_vnd=100_001, method="cash")
    assert err.value.code == "payout_exceeds_remaining" and err.value.details["remaining_vnd"] == 100_000
    with pytest.raises(Conflict):  # with the salary: once the payroll is closed
        commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                                  amount_vnd=10_000, method="salary")
    data = commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                                     amount_vnd=60_000, method="cash", reference="PC-01")
    nv2 = next(e for e in data["employees"] if e["code"] == "NV002")
    assert (nv2["paid_vnd"], nv2["remaining_vnd"], nv2["state"]) == (60_000, 40_000, "partly_paid")
    advance = s.execute(select(PayrollAdjustment).where(PayrollAdjustment.employee_id == p["NV002"].id)).scalar_one()
    assert (advance.kind, advance.amount_vnd) == ("advance", 60_000)
    data = commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                                     amount_vnd=40_000, method="bank_transfer")
    assert next(e for e in data["employees"] if e["code"] == "NV002")["state_label"] == "Đã thanh toán"

    # A payout recorded by mistake is cancelled with a reason; its advance goes too; the history keeps it.
    first = next(x for x in data["payouts"] if x["amount_vnd"] == 60_000)
    with pytest.raises(InvalidRequest):
        commissions.void_payout(s, accountant, first["id"], "")
    data = commissions.void_payout(s, accountant, first["id"], "Ghi nhầm người nhận")
    assert next(x for x in data["payouts"] if x["id"] == first["id"])["voided_at"] is not None
    assert s.execute(select(PayrollAdjustment).where(PayrollAdjustment.amount_vnd == 60_000)).first() is None

    # Reopening: owner or chief accountant, a reason, and not while some of it is paid.
    with pytest.raises(Forbidden):
        commissions.reopen_month(s, accountant, branch_id=w.branch_id, month=MONTH, reason="Sai")
    with pytest.raises(Conflict) as err:
        commissions.reopen_month(s, chief, branch_id=w.branch_id, month=MONTH, reason="Sai tỷ lệ")
    assert err.value.code == "commission_paid"

    history = {c["entity_type"] for c in timesheet.history(s, accountant, branch_id=w.branch_id)}
    assert {"commission_month", "commission_payout", "commission_adjustment", "booking_staff"} <= history


def test_approver_sends_back_and_old_closed_months_stay(world, clock):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    manager = w.ctx_for("manager")
    _record(w, accountant, w.customers[0], p["NV002"], service)
    _pay(w, accountant, w.customers[0], 1_000_000)
    _after_month(clock)
    commissions.close_month(s, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(InvalidRequest):
        commissions.return_month(s, manager, branch_id=w.branch_id, month=MONTH, reason="")
    back = commissions.return_month(s, manager, branch_id=w.branch_id, month=MONTH, reason="Thiếu người tư vấn")
    assert back["state"] == "open" and back["total_vnd"] == 100_000  # live again, nothing lost
    log = s.execute(select(ConfigChange).where(ConfigChange.entity_type == "commission_month")
                    .order_by(ConfigChange.id)).scalars().all()
    assert any("Thiếu người tư vấn" in c.changes_json for c in log)


def test_money_paid_ahead_earns_nothing_until_the_service_is_done_refund_reduces_it(world):
    """Commission on what was actually paid for services done: money paid ahead earns nothing yet; a refund
    takes back its part of the commission."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    customer = w.customers[1]
    _pay(w, accountant, customer, 500_000, purpose="advance")
    data = commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)
    assert data["total_vnd"] == 0 and data["lines"] == []
    booking = _record(w, accountant, customer, p["NV002"], service)
    data = commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)
    assert sum(l["commission_vnd"] for l in data["lines"] if l["booking_id"] == booking.id) == 50_000  # half paid
    refund = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=customer.id,
                                    amount_vnd=100_000, method="cash", reason="Hoàn một phần", booking_id=booking.id)
    finance.approve_refund(s, w.ctx_for("chief_accountant"), refund.id)
    data = commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)
    assert sum(l["commission_vnd"] for l in data["lines"] if l["booking_id"] == booking.id) == 40_000


# --------------------------------------------------------------------------- reports and Excel

def test_summary_reports_and_excel_export(world, clock):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    _record(w, accountant, w.customers[0], p["NV002"], service,
            staff=[{"role": "performer", "employee_id": p["NV002"].id},
                   {"role": "seller", "employee_id": p["NV001"].id}])
    _pay(w, accountant, w.customers[0], 1_000_000)
    table = commissions.summary(s, accountant, branch_id=w.branch_id, month=MONTH)
    row = next(r for r in table["rows"] if r["code"] == "NV002")
    assert {"code", "full_name", "department", "workdays", "services", "revenue_vnd", "seller_vnd",
            "performer_vnd", "total_vnd", "state_label"} <= set(row)
    assert (row["services"], row["revenue_vnd"], row["performer_vnd"], row["state_label"]) == \
        (1, 1_000_000, 100_000, "Chưa chốt")
    assert table["totals"]["total_vnd"] == 150_000
    # Two people took part in one service of 1,000,000: the total line counts it once, not once per person.
    seller = next(r for r in table["rows"] if r["code"] == "NV001")
    assert seller["revenue_vnd"] == 1_000_000
    assert (table["totals"]["revenue_vnd"], table["totals"]["services"]) == (1_000_000, 1)
    per_service = commissions.by_service(s, accountant, branch_id=w.branch_id, month=MONTH)
    assert per_service["rows"][0]["service_name"] == service.name and per_service["rows"][0]["total_vnd"] == 150_000
    months = commissions.by_month(s, accountant, branch_id=w.branch_id, month=MONTH, months=3)
    assert [m["month"] for m in months["rows"]] == ["2026-12", "2026-11", "2026-10"]

    body = commissions.export_xlsx(s, accountant, branch_id=w.branch_id, month=MONTH)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        names = z.namelist()
        book = z.read("xl/workbook.xml").decode()
        detail = z.read("xl/worksheets/sheet2.xml").decode()
    assert "xl/worksheets/sheet6.xml" in names
    for title in ("Tổng hợp", "Phân bổ chi tiết", "Theo dịch vụ", "Bảng công", "Điều chỉnh", "Thanh toán"):
        assert title in book
    assert "Bình KTV" in detail and "An tư vấn" in detail

    # Not for the cashier: the backend checks, not only the screen.
    with pytest.raises(Forbidden):
        commissions.summary(s, w.ctx_for("cashier"), branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Forbidden):
        commissions.export_xlsx(s, w.ctx_for("cashier"), branch_id=w.branch_id, month=MONTH)


# --------------------------------------------------------------------------- CTV

def test_collaborators_managed_with_codes_locked_and_owed(world, clock):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    new = collaborators.create(s, accountant, branch_id=w.branch_id, full_name="Phương CTV", phone="0988 111 222")
    assert new["code"] == "CTV002" and new["is_active"]
    with pytest.raises(Conflict):
        collaborators.create(s, accountant, branch_id=w.branch_id, full_name="Trùng mã", code="ctv002")
    with pytest.raises(Forbidden):
        collaborators.create(s, w.ctx_for("cashier"), branch_id=w.branch_id, full_name="Không được")
    collaborators.update(s, accountant, new["employee_id"], phone="0988111333")

    customer = w.customers[2]
    customers.set_collaborator(s, accountant, customer.id, "CTV002")
    _record(w, accountant, customer, p["NV002"], service)
    _pay(w, accountant, customer, 1_000_000)
    listing = {r["code"]: r for r in collaborators.list_collaborators(s, accountant, branch_id=w.branch_id,
                                                                       month=MONTH)["rows"]}
    assert listing["CTV002"]["customers_total"] == 1 and listing["CTV002"]["revenue_vnd"] == 1_000_000
    assert listing["CTV002"]["month_commission_vnd"] == 30_000 and listing["CTV002"]["owed_vnd"] == 0

    with pytest.raises(InvalidRequest):
        collaborators.set_active(s, accountant, new["employee_id"], False)
    collaborators.set_active(s, accountant, new["employee_id"], False, reason="Ngừng hợp tác")
    with pytest.raises(Conflict) as err:  # locked: no new customer on their code
        customers.set_collaborator(s, accountant, w.customers[3].id, "CTV002")
    assert err.value.code == "collaborator_inactive"

    _after_month(clock)
    commissions.close_month(s, accountant, branch_id=w.branch_id, month=MONTH)
    commissions.approve_month(s, w.ctx_for("chief_accountant"), branch_id=w.branch_id, month=MONTH)
    detail = collaborators.detail(s, accountant, new["employee_id"])
    assert (detail["accrued_vnd"], detail["paid_vnd"], detail["owed_vnd"]) == (30_000, 0, 30_000)
    assert [c["id"] for c in detail["customers"]] == [customer.id]
    commissions.record_payout(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=new["employee_id"],
                              amount_vnd=30_000, method="bank_transfer")
    assert collaborators.detail(s, accountant, new["employee_id"])["owed_vnd"] == 0
    tx = collaborators.transactions(s, accountant, new["employee_id"], start_day=date(2026, 12, 1),
                                    end_day=date(2026, 12, 31))
    assert tx["total_vnd"] == 1_000_000 and len(tx["rows"]) == 1


# --------------------------------------------------------------------------- refunds per transaction

def test_refund_request_for_a_chosen_transaction_partial_or_full(world):
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    customer = w.customers[4]
    booking = _record(w, accountant, customer, p["NV002"], service)
    _pay(w, accountant, customer, 600_000, booking_id=booking.id)
    _pay(w, accountant, customer, 400_000)  # on the account
    options = finance.refund_options(s, accountant, customer.id)
    assert options["refundable_vnd"] == 1_000_000
    service_option = next(o for o in options["options"] if o["booking_id"] == booking.id)
    assert (service_option["paid_vnd"], service_option["refundable_vnd"]) == (600_000, 600_000)
    with pytest.raises(Conflict) as err:  # not more than the transaction chosen
        finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=700_000,
                               method="cash", reason="Khách không hài lòng", booking_id=booking.id)
    assert err.value.code == "refund_exceeds_transaction"
    with pytest.raises(InvalidRequest):  # the reason is required
        finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=100_000,
                               method="cash", reason="", booking_id=booking.id)
    partial = finance.request_refund(s, accountant, branch_id=w.branch_id, customer_id=customer.id,
                                     amount_vnd=200_000, method="cash", reason="Hoàn một phần",
                                     booking_id=booking.id)
    assert partial.status == "pending"
    again = next(o for o in finance.refund_options(s, accountant, customer.id)["options"]
                 if o["booking_id"] == booking.id)
    assert (again["pending_vnd"], again["refundable_vnd"]) == (200_000, 400_000)
    with pytest.raises(Forbidden):  # approved by the chief accountant, not by who asked
        finance.approve_refund(s, accountant, partial.id)
    finance.approve_refund(s, w.ctx_for("chief_accountant"), partial.id)
    after = next(o for o in finance.refund_options(s, accountant, customer.id)["options"]
                 if o["booking_id"] == booking.id)
    assert (after["refunded_vnd"], after["refundable_vnd"]) == (200_000, 400_000)


# --------------------------------------------------------------------------- API and permissions

def test_api_routes_and_permissions(world, clock):
    w = world
    accountant, p, service = _setup(w)
    cashier_ctx = w.ctx_for("cashier")
    email = {u.id: u.email for u in w.session.execute(select(User)).scalars()}
    client = TestClient(create_app())
    acc = auth(login(client, email[accountant.user_id]))
    month = {"branch_id": w.branch_id, "month": MONTH}
    res = client.get(f"{API}/commissions/summary", headers=acc, params=month)
    assert res.status_code == 200 and "rows" in res.json()
    res = client.get(f"{API}/timesheet", headers=acc,
                     params={"branch_id": w.branch_id, "start_day": "2026-12-01", "end_day": "2026-12-31"})
    assert res.status_code == 200 and res.json()["can_edit"]
    res = client.get(f"{API}/commissions/export.xlsx", headers={**acc, "X-Export-Reason": "Kiem thu"}, params=month)
    assert res.status_code == 200 and res.content[:2] == b"PK"
    assert "spreadsheetml" in res.headers["content-type"]
    res = client.post(f"{API}/collaborators", headers=acc, json={"branch_id": w.branch_id, "full_name": "Quân CTV"})
    assert res.status_code == 201 and res.json()["code"].startswith("CTV")
    res = client.put(f"{API}/customers/{w.customers[0].id}/referrer", headers=acc,
                     json={"employee_id": p["NV003"].id})
    assert res.status_code == 200 and res.json()["referrer_name"] == "Chi giới thiệu"
    res = client.get(f"{API}/finance/customers/{w.customers[0].id}/refund-options", headers=acc)
    assert res.status_code == 200
    res = client.get(f"{API}/commissions/history", headers=acc, params={"branch_id": w.branch_id})
    assert res.status_code == 200

    cashier = auth(login(client, email[cashier_ctx.user_id]))
    for path, params in (("/commissions/summary", month), ("/commissions/export.xlsx", month),
                         ("/collaborators/overview", month)):
        assert client.get(f"{API}{path}", headers={**cashier, "X-Export-Reason": "Kiem thu"}, params=params).status_code == 403, path
    res = client.put(f"{API}/timesheet/day", headers=cashier,
                     json={"branch_id": w.branch_id, "employee_id": w.employees["Hoa"].id, "day": "2026-12-01",
                           "code": "work", "reason": "Thử"})
    assert res.status_code == 403

    # Bản bổ sung: tỷ lệ CTV trong phân hệ CTV, công theo kỳ, mức theo chức danh, khóa sổ và lịch sử cho kế toán.
    res = client.put(f"{API}/collaborators/rates", headers=acc, json={"kind": "percent", "percent": 4})
    assert res.status_code == 200, res.text
    res = client.get(f"{API}/collaborators/rates", headers=acc)  # not taken for a CTV id
    assert res.status_code == 200 and [r["percent"] for r in res.json()["rules"]] == [4.0]  # replaced the 3%
    assert client.delete(f"{API}/collaborators/rates/{res.json()['rules'][-1]['id']}", headers=acc).status_code == 204
    assert client.put(f"{API}/collaborators/rates", headers=cashier, json={"kind": "percent", "percent": 9}).status_code == 403
    res = client.get(f"{API}/timesheet/period", headers=acc,
                     params={"branch_id": w.branch_id, "start_day": "2026-10-01", "end_day": "2026-12-31"})
    assert res.status_code == 200 and res.json()["months"] == ["2026-10", "2026-11", "2026-12"]
    owner = auth(login(client, email[w.owner.user_id]))
    res = client.put(f"{API}/commission-rules", headers=owner,
                     json={"role": "performer", "kind": "percent", "percent": 15, "department": "doctor"})
    assert res.status_code == 200 and res.json()["department_label"] == "Bác sĩ"
    assert client.put(f"{API}/commission-rules", headers=acc,  # policies: by permission (chief accountant)
                      json={"role": "performer", "kind": "percent", "percent": 1}).status_code == 403
    assert client.get(f"{API}/config-changes", headers=acc).status_code == 200
    assert client.put(f"{API}/finance/period-lock", headers=acc,
                      json={"locked_through": "2026-11-30", "reason": "Khóa sổ tháng 11"}).status_code == 200
    assert client.put(f"{API}/finance/period-lock", headers=cashier,
                      json={"locked_through": "2026-11-30", "reason": None}).status_code == 403


def test_revenue_report_per_service_links_services_and_customers(world):
    """The reports page shows revenue (it showed no data): per service, with services done and customers."""
    from spa.services import revenue_reports

    w = world
    s = w.session
    accountant, p, service = _setup(w)
    _record(w, accountant, w.customers[0], p["NV002"], service, discount_vnd=100_000)
    _record(w, accountant, w.customers[1], p["NV002"], service)
    out = revenue_reports.by_service(s, accountant, start_day=date(2026, 12, 1), end_day=date(2026, 12, 31),
                                     branch_id=w.branch_id)
    row = next(r for r in out["rows"] if r["service_id"] == service.id)
    assert (row["services"], row["customers"], row["list_vnd"], row["discount_vnd"], row["revenue_vnd"]) == \
        (2, 2, 2_000_000, 100_000, 1_900_000)
    with pytest.raises(Forbidden):
        revenue_reports.by_service(s, w.ctx_for("receptionist"), start_day=date(2026, 12, 1),
                                   end_day=date(2026, 12, 31))


# --------------------------------------------------------------------------- yêu cầu bổ sung (bản đầy đủ)

def test_rates_by_job_title_before_the_rate_for_every_title(world):
    """Mức theo chức danh: a doctor and a technician doing the same service earn their title's rate; a rate for the
    person themselves still comes first; the line says which rate applied."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    doctor = commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=15, department="doctor")
    assert (doctor["department"], doctor["department_label"]) == ("doctor", "Bác sĩ")
    with pytest.raises(InvalidRequest):
        commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=1, department="pilot")
    with pytest.raises(InvalidRequest):  # one person or one title, not both
        commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=1, department="doctor",
                             employee_id=p["NV002"].id)
    from spa.services import employees  # noqa: PLC0415

    bac_si = employees.create_employee(s, w.owner, branch_id=w.branch_id, code="BS09", full_name="BS. Thử",
                                       department="doctor")
    first = _record(w, accountant, w.customers[0], p["NV002"], service)  # KTV: 10% for every title
    _pay(w, accountant, w.customers[0], 1_000_000)
    second = _record(w, accountant, w.customers[1], bac_si, service)  # Bác sĩ: 15%
    _pay(w, accountant, w.customers[1], 1_000_000)
    lines = {l["booking_id"]: l for l in commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)["lines"]
             if l["role"] == "performer"}
    assert (lines[first.id]["commission_vnd"], lines[first.id]["rule_scope"]) == (100_000, "default")
    assert (lines[second.id]["commission_vnd"], lines[second.id]["rule_scope"]) == (150_000, "title")
    commissions.set_rule(s, w.owner, role="performer", kind="percent", percent=12, employee_id=bac_si.id)
    line = next(l for l in commissions.statement(s, accountant, branch_id=w.branch_id, month=MONTH)["lines"]
                if l["booking_id"] == second.id and l["role"] == "performer")
    assert (line["commission_vnd"], line["rule_scope"]) == (120_000, "employee")


def test_accountant_locks_books_reads_history_adjusts_and_reopens_when_granted(world, clock):
    """Kế toán: khóa sổ theo kỳ (TC-KT-036), lịch sử thao tác (TC-KT-037), điều chỉnh hoa hồng; mở lại tháng đã
    chốt chỉ khi được cấp quyền, và vẫn bắt buộc lý do."""
    from spa.services import audit, periods, permissions  # noqa: PLC0415

    w = world
    s = w.session
    accountant, p, service = _setup(w)
    for key in ("books.lock", "audit.view", "commissions.adjust", "timesheet.manage", "commissions.close",
                "commissions.pay", "collaborators.edit", "reports.export", "refunds.request"):
        assert key in permissions.allowed_for(s, w.org_id, "accountant"), key
    assert "commissions.reopen" not in permissions.allowed_for(s, w.org_id, "accountant")

    _record(w, accountant, w.customers[0], p["NV002"], service)
    _pay(w, accountant, w.customers[0], 1_000_000)
    commissions.add_adjustment(s, accountant, branch_id=w.branch_id, month=MONTH, employee_id=p["NV002"].id,
                               amount_vnd=-10_000, reason="Trừ khách phàn nàn")
    assert audit.list_changes(s, accountant)  # who did what, when, before → after
    with pytest.raises(Forbidden):
        audit.list_changes(s, w.ctx_for("cashier"))

    _after_month(clock)
    commissions.close_month(s, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Forbidden):
        commissions.reopen_month(s, accountant, branch_id=w.branch_id, month=MONTH, reason="Sai tỷ lệ")
    permissions.set_matrix(s, w.owner, [{"permission": "commissions.reopen", "role": "accountant", "allowed": True}])
    s.info.pop("permissions_cache", None)
    with pytest.raises(InvalidRequest):
        commissions.reopen_month(s, accountant, branch_id=w.branch_id, month=MONTH, reason="")
    assert commissions.reopen_month(s, accountant, branch_id=w.branch_id, month=MONTH, reason="Sai tỷ lệ")["state"] == "open"

    # The books: closed through the end of December by the accountant; a December payment can no longer change.
    out = periods.set_lock(s, accountant, date(2026, 12, 31), "Khóa sổ tháng 12/2026")
    assert out["locked_through"] == date(2026, 12, 31)
    with pytest.raises(Conflict):  # a service dated in the closed period is refused for everyone
        _record(w, accountant, w.customers[1], p["NV002"], service, done_at=datetime(2026, 12, 20, 9, tzinfo=VN))
    with pytest.raises(Forbidden):
        periods.set_lock(s, w.ctx_for("cashier"), date(2026, 12, 31), None)


def test_ctv_rates_managed_in_the_ctv_module(world):
    """Phân hệ CTV: tỷ lệ cho mọi CTV và mức riêng một CTV, đặt bởi người quản lý CTV (kế toán), có lịch sử; chỉ
    mức của vai trò CTV, không đụng mức của vai trò khác."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    everyone = collaborators.set_rate(s, accountant, kind="percent", percent=4)
    own = collaborators.set_rate(s, accountant, kind="percent", percent=6, employee_id=p["CTV001"].id)
    with pytest.raises(Exception) as err:  # only one of the CTV
        collaborators.set_rate(s, accountant, kind="percent", percent=6, employee_id=p["NV002"].id)
    assert getattr(err.value, "code", "") == "collaborator_not_found"
    with pytest.raises(Forbidden):
        collaborators.set_rate(s, w.ctx_for("cashier"), kind="percent", percent=9)
    listed = collaborators.rates(s, accountant)
    assert {(r["employee_code"], r["percent"]) for r in listed["rules"]} == {(None, 4.0), ("CTV001", 6.0)}
    assert listed["can_edit"]
    performer_rule = next(r for r in commissions.list_rules(s, accountant) if r["role"] == "performer")
    with pytest.raises(Exception):  # not a CTV rate
        collaborators.delete_rate(s, accountant, performer_rule["id"])
    collaborators.delete_rate(s, accountant, own["id"])
    assert [r["id"] for r in collaborators.rates(s, accountant)["rules"]] == [everyone["id"]]
    logged = {c["entity_type"] for c in timesheet.history(s, accountant, branch_id=w.branch_id)}
    assert "commission_rule" in logged


def test_workdays_over_an_accounting_period(world, clock):
    """Tổng hợp số công theo kỳ kế toán (quý / năm / khoảng tùy chọn): totals and each month."""
    w = world
    s = w.session
    accountant, p, service = _setup(w)
    out = timesheet.period_totals(s, accountant, branch_id=w.branch_id, start_day=date(2026, 10, 1),
                                  end_day=date(2026, 12, 31))
    assert out["months"] == ["2026-10", "2026-11", "2026-12"]
    row = next(r for r in out["rows"] if r["code"] == "NV002")
    assert sum(row["months"].values()) == row["totals"]["paid_units"]
    month = timesheet.sheet(s, accountant, branch_id=w.branch_id, start_day=date(2026, 12, 1),
                            end_day=date(2026, 12, 31))
    assert next(r for r in month["employees"] if r["code"] == "NV002")["totals"]["paid_units"] == row["months"]["2026-12"]
    with pytest.raises(InvalidRequest):
        timesheet.period_totals(s, accountant, branch_id=w.branch_id, start_day=date(2026, 1, 1),
                                end_day=date(2027, 3, 1))
    with pytest.raises(Forbidden):
        timesheet.period_totals(s, w.ctx_for("cashier"), branch_id=w.branch_id, start_day=date(2026, 10, 1),
                                end_day=date(2026, 12, 31))
