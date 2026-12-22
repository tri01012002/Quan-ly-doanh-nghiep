"""Monthly payroll: days from check-ins and leave, insurance, income tax, bonuses / advances, closing and payslips."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.main import create_app
from spa.models import Attendance, ConfigChange, LeaveRequest
from spa.services import audit, commissions, expenses, payroll

VN = ZoneInfo("Asia/Ho_Chi_Minh")
MONTH = "2026-12"


def _at(day: int, hour: int) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=VN)


def _worked(w, name: str, days, *, late: int = 0) -> None:
    for i, day in enumerate(days):
        w.session.add(Attendance(organization_id=w.org_id, employee_id=w.employees[name].id,
                                 check_in_at=_at(day, 9), check_out_at=_at(day, 17), method="manual",
                                 late_minutes=late if i == 0 else 0))
    w.session.commit()


def _leave(w, name: str, leave_type: str, first: int, last: int) -> None:
    w.session.add(LeaveRequest(organization_id=w.org_id, branch_id=w.branch_id, employee_id=w.employees[name].id,
                               leave_type=leave_type, start_day=date(2026, 12, first), end_day=date(2026, 12, last),
                               days=last - first + 1, status="approved"))
    w.session.commit()


def _slip(statement: dict, name: str) -> dict:
    return next(s for s in statement["slips"] if s["full_name"] == name)


def _month(w) -> None:
    """Hoa monthly, Mai hourly casual, Tuấn high earner, Lan monthly with no check-ins."""
    o, s = w.owner, w.session
    payroll.update_settings(s, o, holidays=["2026-12-25"])
    payroll.set_pay(s, o, w.employees["Hoa"].id, pay_type="monthly", base_salary_vnd=13_000_000,
                    allowance_vnd=1_000_000, insurance_salary_vnd=13_000_000, dependents=1)
    payroll.set_pay(s, o, w.employees["Mai"].id, pay_type="hourly", hourly_rate_vnd=50_000, tax_mode="flat10")
    payroll.set_pay(s, o, w.employees["Tuấn"].id, pay_type="monthly", base_salary_vnd=40_000_000,
                    insurance_salary_vnd=40_000_000)
    _worked(w, "Hoa", range(1, 21), late=15)
    _leave(w, "Hoa", "annual", 21, 22)
    _leave(w, "Hoa", "sick", 23, 23)
    _worked(w, "Mai", range(1, 11))
    _leave(w, "Mai", "annual", 11, 11)
    _worked(w, "Tuấn", [*range(1, 25), 26, 27])
    payroll.add_adjustment(s, o, branch_id=w.branch_id, month=MONTH, employee_id=w.employees["Hoa"].id,
                           kind="bonus", amount_vnd=500_000, note="Thưởng khách khen")
    payroll.add_adjustment(s, o, branch_id=w.branch_id, month=MONTH, employee_id=w.employees["Hoa"].id,
                           kind="advance", amount_vnd=2_000_000, note="Tạm ứng 10/12")


def test_progressive_tax_brackets():
    assert payroll.progressive_tax(0) == 0
    assert payroll.progressive_tax(10_000_000) == 500_000
    assert payroll.progressive_tax(25_000_000) == 2_000_000
    assert payroll.progressive_tax(120_000_000) == 500_000 + 2_000_000 + 6_000_000 + 12_000_000 + 7_000_000


def test_payslips_from_check_ins_leave_insurance_and_tax(world):
    w = world
    _month(w)
    st = payroll.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert st["status"] == "open" and not st["month_over"]

    hoa = _slip(st, "Hoa")
    # 20 days worked + 2 annual leave + the holiday; sick leave is paid by social insurance, not the spa.
    assert (hoa["worked_days"], hoa["paid_leave_days"], hoa["holiday_days"], hoa["sick_days"]) == (20, 2, 1, 1)
    assert hoa["paid_days"] == 23
    assert hoa["base_pay_vnd"] == 13_000_000 * 23 // 26 == 11_500_000
    assert hoa["late_minutes"] == 15  # shown, never deducted (art. 127)
    assert hoa["gross_vnd"] == 11_500_000 + 1_000_000 + 500_000
    assert hoa["insurance"] == {"bhxh": 1_040_000, "bhyt": 195_000, "bhtn": 130_000}
    assert hoa["tax_vnd"] == 0  # under the family deductions (15.5M + 6.2M)
    assert hoa["net_vnd"] == 13_000_000 - 1_365_000 - 2_000_000
    assert hoa["employer_insurance_vnd"] == 2_795_000 and hoa["cost_vnd"] == 15_795_000

    mai = _slip(st, "Mai")
    # 80 hours + 1 day annual leave + the holiday at 8 hours each; casual work: 10% withheld.
    assert mai["base_pay_vnd"] == 80 * 50_000 + 2 * 8 * 50_000
    assert mai["insurance_vnd"] == 0 and mai["tax_vnd"] == 480_000 and mai["net_vnd"] == 4_320_000

    tuan = _slip(st, "Tuấn")
    assert tuan["paid_days"] == 27 and tuan["base_pay_vnd"] == 40_000_000 and "extra_days" in tuan["warnings"]
    assert tuan["insurance_vnd"] == 4_200_000
    assert tuan["taxable_vnd"] == 40_000_000 - 4_200_000 - 15_500_000
    assert tuan["tax_vnd"] == 500_000 + 1_030_000 and tuan["net_vnd"] == 34_270_000

    assert "no_pay_terms" in _slip(st, "Lan")["warnings"]
    assert st["totals"]["net_vnd"] == sum(s["net_vnd"] for s in st["slips"])


def test_long_unpaid_leave_means_no_insurance_that_month(world):
    w = world
    payroll.set_pay(w.session, w.owner, w.employees["Hoa"].id, pay_type="monthly", base_salary_vnd=10_000_000,
                    insurance_salary_vnd=10_000_000)
    _leave(w, "Hoa", "unpaid", 1, 14)
    _worked(w, "Hoa", range(15, 20))
    hoa = _slip(payroll.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH), "Hoa")
    assert hoa["insurance_vnd"] == 0 and "no_insurance_long_leave" in hoa["warnings"]
    assert hoa["base_pay_vnd"] == 10_000_000 * 5 // 26


def test_who_sees_pay_and_validation(world):
    w = world
    manager = w.ctx_for("manager")
    hoa = w.ctx_for("technician", w.employees["Hoa"])
    for ctx in (manager, hoa):
        with pytest.raises(Forbidden):
            payroll.statement(w.session, ctx, branch_id=w.branch_id, month=MONTH)
        with pytest.raises(Forbidden):
            payroll.list_pay(w.session, ctx, branch_id=w.branch_id)
    accountant = w.ctx_for("accountant")
    payroll.set_pay(w.session, accountant, w.employees["Lan"].id, pay_type="monthly", base_salary_vnd=8_000_000)
    with pytest.raises(InvalidRequest):
        payroll.set_pay(w.session, accountant, w.employees["Mai"].id, pay_type="hourly")
    with pytest.raises(InvalidRequest):
        payroll.update_settings(w.session, accountant, standard_workdays=31)
    with pytest.raises(InvalidRequest):
        payroll.add_adjustment(w.session, accountant, branch_id=w.branch_id, month=MONTH,
                               employee_id=w.employees["Lan"].id, kind="bonus", amount_vnd=100_000, note=" ")

    # Pay changes are logged, but only the owner sees them in the change log.
    assert w.session.execute(select(ConfigChange).where(ConfigChange.entity_type == "employee_pay")).first()
    assert any(c.entity_type == "employee_pay" for c in audit.list_changes(w.session, w.owner))
    assert not any(c.entity_type == "employee_pay" for c in audit.list_changes(w.session, manager))


def test_closing_freezes_payslips_staff_see_their_own(world, clock):
    w = world
    _month(w)
    accountant = w.ctx_for("accountant")
    with pytest.raises(Conflict) as e:
        payroll.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert e.value.code == "month_not_over"

    clock.set(datetime(2027, 1, 3, 9, tzinfo=VN))
    with pytest.raises(Conflict) as e:
        payroll.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert e.value.code == "commission_not_closed"
    commissions.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Conflict) as e:  # closed by the accountant, approved by someone else before payroll
        payroll.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert e.value.code == "commission_not_approved"
    commissions.approve_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Conflict) as e:
        payroll.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert e.value.code == "pay_terms_missing" and e.value.details["employees"] == ["Lan"]
    payroll.set_pay(w.session, accountant, w.employees["Lan"].id, pay_type="monthly", base_salary_vnd=8_000_000)

    closed = payroll.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert closed["status"] == "closed"
    net = _slip(closed, "Hoa")["net_vnd"]
    # Later changes do not touch a closed month.
    payroll.set_pay(w.session, w.owner, w.employees["Hoa"].id, base_salary_vnd=20_000_000)
    assert _slip(payroll.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH), "Hoa")["net_vnd"] == net
    with pytest.raises(Conflict) as e:
        payroll.add_adjustment(w.session, w.owner, branch_id=w.branch_id, month=MONTH,
                               employee_id=w.employees["Hoa"].id, kind="bonus", amount_vnd=1, note="x")
    assert e.value.code == "payroll_month_closed"

    hoa = w.ctx_for("technician", w.employees["Hoa"])
    mine = payroll.my_slips(w.session, hoa)
    assert [(s["month"], s["full_name"], s["net_vnd"]) for s in mine] == [(MONTH, "Hoa", net)]
    assert [s["full_name"] for s in payroll.my_slips(w.session, w.ctx_for("technician", w.employees["Mai"]))] == ["Mai"]

    # One salary expense: pay without commission + the employer's insurance.
    recorded = payroll.record_expense(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert recorded["expense"]["amount_vnd"] == recorded["expense_amount_vnd"] == \
        sum(s["cost_vnd"] - s["commission_vnd"] for s in closed["slips"])
    with pytest.raises(Conflict):
        payroll.record_expense(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Forbidden):
        payroll.reopen_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    with pytest.raises(Conflict) as e:
        payroll.reopen_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert e.value.code == "payroll_expense_recorded"
    expenses.void_expense(w.session, w.owner, recorded["expense"]["id"], "Ghi lại sau khi sửa lương")
    reopened = payroll.reopen_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert reopened["status"] == "open" and _slip(reopened, "Hoa")["net_vnd"] != net
    assert payroll.my_slips(w.session, hoa) == []


def test_routes_exist():
    paths = create_app().openapi()["paths"]
    for path in ("/api/v1/payroll", "/api/v1/payroll/settings", "/api/v1/payroll/pay", "/api/v1/payroll/pay/{employee_id}",
                 "/api/v1/payroll/adjustments", "/api/v1/payroll/close", "/api/v1/payroll/reopen",
                 "/api/v1/payroll/expense", "/api/v1/payroll/mine"):
        assert path in paths, path
