"""Monthly payroll, built from what the system already knows.

For each employee of a branch and a month:

- days: the timesheet (timesheet.py): check-ins (a day with a check-in is a worked day), approved leave (annual and
  personal leave are paid, sick leave is paid by social insurance, unpaid is not), the public holidays in the payroll
  settings (paid, Labour Code art. 112), and the days the accountant corrected by hand (half a day counts half);
  hours only from closed check-in / check-out pairs;
- salary: monthly pay x paid days / standard workdays of the month (workdays.py; capped at a full month), or hourly rate x hours worked plus
  paid days off at ``hours_per_day``;
- fixed allowances, commission (the month's commission statement), one-off bonuses / allowances;
- employee social, health and unemployment insurance (8% + 1.5% + 1%) on the declared insurance salary up to the
  caps, and what the employer pays on top (17.5% + 3% + 1%). No insurance for a month with 14 days or more of
  unpaid or sick leave;
- personal income tax withheld: 5-bracket progressive table after family deductions, or 10% for casual work;
- deductions (damage compensation) and advances already paid, taken from net pay.

Lateness is shown but never deducted: the Labour Code (art. 127) forbids fining workers by cutting wages.

An open month is always worked out live. Closing it (after its commission is closed) freezes every payslip;
employees then see their own payslip. The owner can reopen a month unless its salary expense is recorded.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Attendance,
    Branch,
    CommissionPayout,
    Employee,
    EmployeePay,
    Expense,
    PayrollAdjustment,
    PayrollPeriod,
    PayrollSetting,
    PayrollSlip,
    User,
)
from spa.models.payroll import ADJUSTMENT_KINDS, PAY_TYPES, TAX_MODES
from spa.services import commissions, expenses, permissions, timesheet, workdays
from spa.services.attendance import MAX_SESSION
from spa.tenancy import TenantContext, load_branch

# Who sees and prepares payroll. Managers do not: pay is confidential.
PAYROLL_ROLES = ("owner", "accountant")
MAX_VND = 10_000_000_000

# Employee share of insurance (basis points): social 8%, health 1.5%, unemployment 1%.
EMPLOYEE_RATES = {"bhxh": 800, "bhyt": 150, "bhtn": 100}
# Employer share: social 17% + work accident 0.5%, health 3%, unemployment 1%.
EMPLOYER_RATES = {"bhxh": 1750, "bhyt": 300, "bhtn": 100}
# No insurance for the month when off without pay (unpaid or sick) this many days or more.
NO_INSURANCE_DAYS = 14
# Personal income tax on salary, monthly taxable income (Law 109/2025/QH15): upper bound, rate in basis points.
TAX_BRACKETS = ((10_000_000, 500), (30_000_000, 1000), (60_000_000, 2000), (100_000_000, 3000), (None, 3500))
FLAT_TAX_BP = 1000

DEFAULTS = {"standard_workdays": 26, "hours_per_day": 8, "insurance_cap_vnd": 50_600_000,
            "unemployment_cap_vnd": 106_200_000, "personal_deduction_vnd": 15_500_000,
            "dependent_deduction_vnd": 6_200_000, "flat_tax_threshold_vnd": 2_000_000}
PAY_DEFAULTS = {"pay_type": "monthly", "base_salary_vnd": 0, "hourly_rate_vnd": 0, "allowance_vnd": 0,
                "insurance_salary_vnd": 0, "tax_mode": "progressive", "dependents": 0}


def _bp(amount: int, bp: int) -> int:
    return (amount * bp + 5000) // 10000


def _money(value, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > MAX_VND:
        raise InvalidRequest(f"{field} must be a whole number of đồng", code="invalid_amount", details={"field": field})
    return value


def progressive_tax(taxable: int) -> int:
    tax, lower = 0, 0
    for upper, bp in TAX_BRACKETS:
        if taxable <= lower:
            break
        top = taxable if upper is None else min(taxable, upper)
        tax += _bp(top - lower, bp)
        lower = upper or lower
    return tax


# --------------------------------------------------------------------------- settings

def _settings_row(session: Session, organization_id: str) -> PayrollSetting | None:
    return session.execute(select(PayrollSetting).where(
        PayrollSetting.organization_id == organization_id)).scalar_one_or_none()


def _settings(session: Session, organization_id: str) -> dict:
    row = _settings_row(session, organization_id)
    out = {k: getattr(row, k) for k in DEFAULTS} if row else dict(DEFAULTS)
    out["holidays"] = sorted(json.loads(row.holidays_json)) if row else []
    return out


def get_settings(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "payroll.view")
    return _settings(session, ctx.organization_id)


def update_settings(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "payroll.configure")
    if ctx.branch_ids is not None:  # they apply to every branch's payroll
        raise Forbidden("Payroll settings are for the whole company", code="branch_forbidden")
    row = _settings_row(session, ctx.organization_id)
    if row is None:
        row = PayrollSetting(organization_id=ctx.organization_id, holidays_json="[]", **DEFAULTS)
        session.add(row)
    for key, value in fields.items():
        if value is None:
            continue
        if key == "holidays":
            days = []
            for text in value:
                try:
                    days.append(date.fromisoformat(text).isoformat())
                except (TypeError, ValueError):
                    raise InvalidRequest("Holidays are dates like 2027-01-01", code="invalid_holiday") from None
            row.holidays_json = json.dumps(sorted(set(days)))
        elif key == "standard_workdays":
            if not isinstance(value, int) or not 20 <= value <= 27:
                raise InvalidRequest("Standard workdays are between 20 and 27", code="invalid_workdays")
            row.standard_workdays = value
        elif key == "hours_per_day":
            if not isinstance(value, int) or not 1 <= value <= 10:
                raise InvalidRequest("Hours per day are between 1 and 10", code="invalid_hours_per_day")
            row.hours_per_day = value
        elif key in DEFAULTS:
            setattr(row, key, _money(value, key))
    row.updated_at = timeutil.now()
    session.commit()
    return _settings(session, ctx.organization_id)


# --------------------------------------------------------------------------- pay terms

def _employee(session: Session, ctx: TenantContext, employee_id: str) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found", code="employee_not_found")
    ctx.check_branch(employee.branch_id)
    return employee


def _terms(pay: EmployeePay | None, employee: Employee) -> dict:
    if pay is None:
        # Collaborators are paid commission only; everyone else needs terms entered.
        return {**PAY_DEFAULTS, "pay_type": "none", "tax_mode": "flat10"} if employee.department == "collaborator" \
            else {**PAY_DEFAULTS, "missing": True}
    return {k: getattr(pay, k) for k in PAY_DEFAULTS}


def list_pay(session: Session, ctx: TenantContext, *, branch_id: str) -> list[dict]:
    ctx = permissions.require(session, ctx, "payroll.view")
    load_branch(session, ctx, branch_id)
    rows = session.execute(
        select(Employee, EmployeePay).outerjoin(EmployeePay, EmployeePay.employee_id == Employee.id)
        .where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch_id,
               Employee.is_active.is_(True))
        .order_by(Employee.full_name)
    ).all()
    return [{"employee_id": e.id, "code": e.code, "full_name": e.full_name, "department": e.department,
             "updated_at": p.updated_at if p else None, **_terms(p, e)} for e, p in rows]


def set_pay(session: Session, ctx: TenantContext, employee_id: str, **fields) -> dict:
    ctx = permissions.require(session, ctx, "payroll.salary")
    employee = _employee(session, ctx, employee_id)
    permissions.refuse_own(ctx, employee.id)
    pay = session.execute(select(EmployeePay).where(EmployeePay.employee_id == employee.id)).scalar_one_or_none()
    if pay is None:
        pay = EmployeePay(organization_id=ctx.organization_id, employee_id=employee.id, **PAY_DEFAULTS)
        session.add(pay)
    for key, value in fields.items():
        if value is None:
            continue
        if key == "pay_type":
            if value not in PAY_TYPES:
                raise InvalidRequest("Unknown pay type", code="invalid_pay_type")
        elif key == "tax_mode":
            if value not in TAX_MODES:
                raise InvalidRequest("Unknown tax mode", code="invalid_tax_mode")
        elif key == "dependents":
            if not isinstance(value, int) or not 0 <= value <= 20:
                raise InvalidRequest("Dependents are between 0 and 20", code="invalid_dependents")
        elif key in PAY_DEFAULTS:
            _money(value, key)
        else:
            continue
        setattr(pay, key, value)
    if pay.pay_type == "monthly" and pay.base_salary_vnd <= 0:
        raise InvalidRequest("Enter the monthly salary", code="salary_required")
    if pay.pay_type == "hourly" and pay.hourly_rate_vnd <= 0:
        raise InvalidRequest("Enter the hourly rate", code="hourly_rate_required")
    pay.updated_at = timeutil.now()
    session.commit()
    return {"employee_id": employee.id, "full_name": employee.full_name, "updated_at": pay.updated_at,
            **_terms(pay, employee)}


# --------------------------------------------------------------------------- adjustments

def _period(session: Session, branch_id: str, month: str) -> PayrollPeriod | None:
    return session.execute(select(PayrollPeriod).where(
        PayrollPeriod.branch_id == branch_id, PayrollPeriod.month == month)).scalar_one_or_none()


def _ensure_open(session: Session, branch_id: str, month: str) -> None:
    if _period(session, branch_id, month) is not None:
        raise Conflict("Payroll for this month is closed", code="payroll_month_closed", details={"month": month})


def add_adjustment(session: Session, ctx: TenantContext, *, branch_id: str, month: str, employee_id: str,
                   kind: str, amount_vnd: int, note: str) -> PayrollAdjustment:
    ctx = permissions.require(session, ctx, "payroll.adjust")
    load_branch(session, ctx, branch_id)
    commissions.parse_month(month)
    employee = _employee(session, ctx, employee_id)
    if employee.branch_id != branch_id:
        raise InvalidRequest("This employee belongs to another branch", code="employee_other_branch")
    permissions.refuse_own(ctx, employee.id)
    if kind not in ADJUSTMENT_KINDS:
        raise InvalidRequest("Unknown kind", code="invalid_adjustment_kind")
    if _money(amount_vnd, "amount_vnd") <= 0:
        raise InvalidRequest("Amount must be above zero", code="invalid_amount")
    note = (note or "").strip()[:300]
    if not note:
        raise InvalidRequest("Say what this is for", code="adjustment_note_required")
    _ensure_open(session, branch_id, month)
    row = PayrollAdjustment(organization_id=ctx.organization_id, branch_id=branch_id, employee_id=employee.id,
                            month=month, kind=kind, amount_vnd=amount_vnd, note=note, created_by_user_id=ctx.user_id)
    session.add(row)
    session.commit()
    return row


def delete_adjustment(session: Session, ctx: TenantContext, adjustment_id: str) -> None:
    ctx = permissions.require(session, ctx, "payroll.adjust_delete")
    row = session.get(PayrollAdjustment, adjustment_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Not found", code="adjustment_not_found")
    ctx.check_branch(row.branch_id)
    permissions.refuse_own(ctx, row.employee_id)
    _ensure_open(session, row.branch_id, row.month)
    if session.execute(select(CommissionPayout.id).where(CommissionPayout.payroll_adjustment_id == row.id,
                                                         CommissionPayout.voided_at.is_(None))).first():
        raise Conflict("Khoản tạm ứng này là hoa hồng đã chi: hủy lần chi ở màn hình Hoa hồng, nếu không sẽ trả hai lần",
                       code="advance_from_commission_payout")
    session.delete(row)
    session.commit()


# --------------------------------------------------------------------------- computing

def _local_day(at: datetime, tz: str) -> date:
    return at.astimezone(timeutil.zone(tz)).date()


def _insurance(salary: int, settings: dict, rates: dict) -> dict:
    social = min(salary, settings["insurance_cap_vnd"])
    unemployment = min(salary, settings["unemployment_cap_vnd"])
    return {"bhxh": _bp(social, rates["bhxh"]), "bhyt": _bp(social, rates["bhyt"]),
            "bhtn": _bp(unemployment, rates["bhtn"])}


def _slip(employee: Employee, terms: dict, settings: dict, *, month_days: set[date], worked: set[date],
          worked_minutes: int, late_minutes: int, missing_checkout: int, leave_days: dict[date, str],
          commission_vnd: int, adjustments: list[PayrollAdjustment], half_days: set[date] = frozenset(),
          holidays: set[date] | None = None, half_leave: list[str] = ()) -> dict:
    """``holidays``: the paid holidays from the timesheet (worked ones included); None: from the settings.
    ``half_days``: worked days that count half (timesheet corrections). ``half_leave``: kinds of the half days off."""
    standard = settings["standard_workdays"]
    hired = employee.hired_on
    if holidays is None:
        holidays = {d for d in (date.fromisoformat(h) for h in settings["holidays"])
                    if d in month_days and (hired is None or d >= hired)}
    paid_leave = {d for d, t in leave_days.items() if t in ("annual", "personal")}
    sick = {d for d, t in leave_days.items() if t == "sick"}
    unpaid = {d for d, t in leave_days.items() if t == "unpaid"}
    holidays = set(holidays) - sick - unpaid
    paid_days_set = worked | paid_leave | holidays
    # In half days, so that half a day stays exact; without half days this is 2 x the number of paid days.
    paid_half_leave = sum(1 for t in half_leave if t in ("annual", "personal"))
    paid_halves = 2 * len(paid_days_set) - len((half_days & worked) - paid_leave - holidays) + paid_half_leave

    def with_halves(days: set[date], *kinds: str) -> float | int:
        n = 2 * len(days) + sum(1 for t in half_leave if t in kinds)
        return n // 2 if n % 2 == 0 else n / 2

    paid_days = paid_halves // 2 if paid_halves % 2 == 0 else paid_halves / 2
    warnings = []
    if terms.get("missing"):
        warnings.append("no_pay_terms")

    pay_type = terms["pay_type"]
    if pay_type == "monthly":
        counted = min(paid_halves, 2 * standard)
        base_pay = terms["base_salary_vnd"] * counted // (2 * standard)
        if paid_halves > 2 * standard:
            warnings.append("extra_days")
    elif pay_type == "hourly":
        off_paid = len((paid_leave | holidays) - worked)
        base_pay = (terms["hourly_rate_vnd"] * worked_minutes + 30) // 60 \
            + terms["hourly_rate_vnd"] * settings["hours_per_day"] * (2 * off_paid + paid_half_leave) // 2
    else:
        base_pay = 0
    allowance = terms["allowance_vnd"] if paid_days and pay_type != "none" else 0
    sums = defaultdict(int)
    for a in adjustments:
        sums[a.kind] += a.amount_vnd
    gross = base_pay + allowance + commission_vnd + sums["bonus"] + sums["allowance"]

    insured = terms["insurance_salary_vnd"] > 0
    if insured and len(sick | unpaid) >= NO_INSURANCE_DAYS:
        insured = False
        warnings.append("no_insurance_long_leave")
    employee_ins = _insurance(terms["insurance_salary_vnd"], settings, EMPLOYEE_RATES) if insured \
        else {"bhxh": 0, "bhyt": 0, "bhtn": 0}
    employer_ins = _insurance(terms["insurance_salary_vnd"], settings, EMPLOYER_RATES) if insured \
        else {"bhxh": 0, "bhyt": 0, "bhtn": 0}
    insurance = sum(employee_ins.values())

    family = settings["personal_deduction_vnd"] + terms["dependents"] * settings["dependent_deduction_vnd"]
    if terms["tax_mode"] == "progressive":
        taxable = max(0, gross - insurance - family)
        tax = progressive_tax(taxable)
    elif terms["tax_mode"] == "flat10":
        taxable = gross if gross >= settings["flat_tax_threshold_vnd"] else 0
        tax = _bp(taxable, FLAT_TAX_BP)
    else:
        taxable, tax = 0, 0
    net = gross - insurance - tax - sums["deduction"] - sums["advance"]
    if net < 0:
        warnings.append("net_negative")
    if missing_checkout:
        warnings.append("missing_checkout")
    if worked & holidays:
        warnings.append("holiday_worked")

    return {
        "employee_id": employee.id, "code": employee.code, "full_name": employee.full_name,
        "department": employee.department,
        "terms": {k: terms[k] for k in PAY_DEFAULTS},
        "standard_days": standard,
        "worked_days": len(worked) - len(half_days & worked) / 2 if half_days & worked else len(worked),
        "worked_minutes": worked_minutes,
        "paid_leave_days": with_halves(paid_leave, "annual", "personal"), "holiday_days": len(holidays), "holidays_worked": len(worked & holidays),
        "sick_days": with_halves(sick, "sick"), "unpaid_days": with_halves(unpaid, "unpaid"), "paid_days": paid_days,
        "late_minutes": late_minutes, "missing_checkout": missing_checkout,
        "base_pay_vnd": base_pay, "allowance_vnd": allowance, "commission_vnd": commission_vnd,
        "bonus_vnd": sums["bonus"] + sums["allowance"], "gross_vnd": gross,
        "insurance": employee_ins, "insurance_vnd": insurance,
        "employer_insurance": employer_ins, "employer_insurance_vnd": sum(employer_ins.values()),
        "family_deduction_vnd": family if terms["tax_mode"] == "progressive" else 0,
        "taxable_vnd": taxable, "tax_vnd": tax,
        "deduction_vnd": sums["deduction"], "advance_vnd": sums["advance"], "net_vnd": net,
        "cost_vnd": gross + sum(employer_ins.values()),
        "adjustments": [{"id": a.id, "kind": a.kind, "amount_vnd": a.amount_vnd, "note": a.note} for a in adjustments],
        "warnings": warnings,
    }


def _compute(session: Session, ctx: TenantContext, branch: Branch, month: str) -> tuple[list[dict], dict]:
    first, last = commissions.parse_month(month)
    start, end = timeutil.range_bounds(first, last, branch.timezone)
    now = timeutil.now()
    settings = {**_settings(session, ctx.organization_id),
                "standard_workdays": workdays.standard(session, ctx.organization_id, branch.id, month)}
    month_days = {first + timedelta(days=i) for i in range((last - first).days + 1)}

    commission = commissions.statement(session, ctx, branch_id=branch.id, month=month)
    commission_by = {r["employee_id"]: r["total_vnd"] for r in commission["employees"]}
    manual_by = {r["employee_id"]: r["manual_vnd"] for r in commission["employees"]}
    records = session.execute(
        select(Attendance).join(Employee, Employee.id == Attendance.employee_id)
        .where(Employee.branch_id == branch.id, Attendance.check_in_at >= start, Attendance.check_in_at < end)
    ).scalars().all()
    by_employee = defaultdict(list)
    for r in records:
        by_employee[r.employee_id].append(r)
    adjustments = defaultdict(list)
    for a in session.execute(select(PayrollAdjustment).where(
            PayrollAdjustment.branch_id == branch.id, PayrollAdjustment.month == month)
            .order_by(PayrollAdjustment.created_at)).scalars():
        adjustments[a.employee_id].append(a)

    rows = session.execute(
        select(Employee, EmployeePay).outerjoin(EmployeePay, EmployeePay.employee_id == Employee.id)
        .where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch.id)
        .order_by(Employee.full_name)
    ).all()
    # Days come from the timesheet (check-ins, leave, holidays, corrections by hand): the payslip and the timesheet
    # count the same days.
    sheet = timesheet.days(session, ctx.organization_id, branch, first, last,
                           [employee for employee, _ in rows if employee.department != "collaborator"])
    slips = []
    for employee, pay in rows:
        own = by_employee.get(employee.id, [])
        sheet_days = sheet.get(employee.id, {})
        has_data = own or employee.id in commission_by or employee.id in adjustments or \
            any(e["source"] == "adjustment" for e in sheet_days.values())
        if not has_data and (not employee.is_active or employee.department == "collaborator"):
            continue
        if employee.hired_on and employee.hired_on > last and not has_data:
            continue
        codes = {d: e["code"] for d, e in sheet_days.items() if e["code"]}
        slips.append(_slip(
            employee, _terms(pay, employee), settings, month_days=month_days,
            worked={d for d, c in codes.items() if c in ("work", "half")},
            half_days={d for d, c in codes.items() if c == "half"},
            holidays={d for d, c in codes.items() if c == "holiday"}
            | {d for d, e in sheet_days.items() if e["holiday"] and e["code"] in ("work", "half")},
            worked_minutes=sum(int((r.check_out_at - r.check_in_at).total_seconds() // 60)
                               for r in own if r.check_out_at is not None),
            late_minutes=sum(r.late_minutes for r in own),
            missing_checkout=sum(1 for r in own if r.check_out_at is None and r.check_in_at + MAX_SESSION <= now),
            leave_days={d: c for d, c in codes.items() if c in timesheet.LEAVE_CODES},
            half_leave=[t for e in sheet_days.values() for t in timesheet.half_leave_of(e)],
            commission_vnd=commission_by.get(employee.id, 0),
            adjustments=adjustments.get(employee.id, []),
        ))
        slips[-1]["commission_manual_vnd"] = manual_by.get(employee.id, 0)
    return slips, {"commission_status": commission["status"], "commission_approval": commission.get("approval"),
                   "settings": settings}


def _totals(slips: list[dict]) -> dict:
    keys = ("base_pay_vnd", "allowance_vnd", "commission_vnd", "bonus_vnd", "gross_vnd", "insurance_vnd",
            "employer_insurance_vnd", "tax_vnd", "deduction_vnd", "advance_vnd", "net_vnd", "cost_vnd")
    return {k: sum(s[k] for s in slips) for k in keys}


def statement(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    ctx = permissions.require(session, ctx, "payroll.view")
    branch = load_branch(session, ctx, branch_id)
    first, last = commissions.parse_month(month)
    _, month_end = timeutil.range_bounds(first, last, branch.timezone)
    period = _period(session, branch_id, month)
    if period is not None:
        slips = [json.loads(s.data_json) for s in session.execute(
            select(PayrollSlip).where(PayrollSlip.period_id == period.id)).scalars()]
        slips.sort(key=lambda s: s["full_name"])
        commission_status, commission_approval = "closed", "approved"
        settings = _settings(session, ctx.organization_id)
    else:
        slips, meta = _compute(session, ctx, branch, month)
        commission_status, settings = meta["commission_status"], meta["settings"]
        commission_approval = meta["commission_approval"]
    expense = session.get(Expense, period.expense_id) if period and period.expense_id else None
    if expense is not None and expense.voided_at is not None:
        expense = None
    closer = session.get(User, period.closed_by_user_id) if period and period.closed_by_user_id else None
    return {
        "branch_id": branch_id, "month": month,
        "status": "closed" if period else "open",
        "closed_at": period.closed_at if period else None,
        "closed_by": closer.full_name if closer else None,
        "month_over": timeutil.now() >= month_end,
        "commission_status": commission_status,
        "commission_approval": commission_approval,
        "expense": {"id": expense.id, "voucher_no": expense.voucher_no, "amount_vnd": expense.amount_vnd}
        if expense else None,
        "expense_amount_vnd": _expense_amount(slips),
        # Salary vouchers typed by hand for this month: recording the payroll expense on top counts them twice.
        "manual_salary": [{"id": e.id, "voucher_no": e.voucher_no, "amount_vnd": e.amount_vnd,
                           "description": e.description}
                          for e in _manual_salary(session, branch_id, month, period)],
        "settings": settings,
        "totals": _totals(slips),
        "slips": slips,
    }


def _manual_salary(session: Session, branch_id: str, month: str, period: PayrollPeriod | None) -> list[Expense]:
    """Salary vouchers of the month that were not made by "Ghi chi phí lương"."""
    query = select(Expense).where(Expense.branch_id == branch_id, Expense.period == month, Expense.category == "salary",
                                  Expense.voided_at.is_(None))
    if period is not None and period.expense_id:
        query = query.where(Expense.id != period.expense_id)
    return list(session.execute(query.order_by(Expense.paid_at)).scalars())


def _expense_amount(slips: list[dict]) -> int:
    # Commission on services is already a cost of each service in the profit report; the expense carries the rest,
    # corrections by hand included (they belong to no service).
    return sum(s["cost_vnd"] - (s["commission_vnd"] - s.get("commission_manual_vnd", 0)) for s in slips)


def close_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    ctx = permissions.require(session, ctx, "payroll.close")
    branch = load_branch(session, ctx, branch_id)
    first, last = commissions.parse_month(month)
    _, month_end = timeutil.range_bounds(first, last, branch.timezone)
    if timeutil.now() < month_end:
        raise Conflict("The month is not over yet", code="month_not_over")
    _ensure_open(session, branch_id, month)
    slips, meta = _compute(session, ctx, branch, month)
    if meta["commission_status"] != "closed":
        raise Conflict("Close this month's commission first", code="commission_not_closed")
    if meta.get("commission_approval") != "approved":
        raise Conflict("This month's commission is waiting for approval", code="commission_not_approved")
    missing = [s["full_name"] for s in slips if "no_pay_terms" in s["warnings"]]
    if missing:
        raise Conflict("Enter pay terms for every employee first", code="pay_terms_missing",
                       details={"employees": missing})
    period = PayrollPeriod(organization_id=ctx.organization_id, branch_id=branch_id, month=month,
                           total_net_vnd=sum(s["net_vnd"] for s in slips),
                           total_cost_vnd=sum(s["cost_vnd"] for s in slips),
                           closed_by_user_id=ctx.user_id, closed_at=timeutil.now())
    session.add(period)
    session.flush()
    session.add_all(PayrollSlip(organization_id=ctx.organization_id, period_id=period.id,
                                employee_id=s["employee_id"], net_vnd=s["net_vnd"],
                                data_json=json.dumps(s, ensure_ascii=False, default=str)) for s in slips)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def reopen_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    ctx = permissions.require(session, ctx, "payroll.reopen")
    load_branch(session, ctx, branch_id)
    commissions.parse_month(month)
    period = _period(session, branch_id, month)
    if period is None:
        raise Conflict("This month is not closed", code="payroll_month_open")
    if period.expense_id:
        expense = session.get(Expense, period.expense_id)
        if expense is not None and expense.voided_at is None:
            raise Conflict("Cancel the salary expense voucher first", code="payroll_expense_recorded",
                           details={"voucher_no": expense.voucher_no})
    session.execute(delete(PayrollSlip).where(PayrollSlip.period_id == period.id))
    session.delete(period)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def record_expense(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
                   method: str = "bank_transfer", paid_on: date | None = None,
                   confirm_duplicate: bool = False) -> dict:
    """One salary expense for the closed month (gross pay without commission + employer insurance). When salary
    vouchers were already typed for that month, the caller has to confirm: both would count in the profit report."""
    ctx = permissions.require(session, ctx, "payroll.pay")
    load_branch(session, ctx, branch_id)
    period = _period(session, branch_id, month)
    if period is None:
        raise Conflict("Close the month's payroll first", code="payroll_month_open")
    if period.expense_id:
        existing = session.get(Expense, period.expense_id)
        if existing is not None and existing.voided_at is None:
            raise Conflict("The salary expense is already recorded", code="payroll_expense_recorded",
                           details={"voucher_no": existing.voucher_no})
    slips = [json.loads(s.data_json) for s in session.execute(
        select(PayrollSlip).where(PayrollSlip.period_id == period.id)).scalars()]
    amount = _expense_amount(slips)
    if amount <= 0:
        raise Conflict("Nothing to record", code="payroll_nothing_to_record")
    typed = _manual_salary(session, branch_id, month, period)
    if typed and not confirm_duplicate:
        raise Conflict("Salary vouchers already exist for this month", code="salary_voucher_exists",
                       details={"vouchers": [e.voucher_no for e in typed], "amount_vnd": sum(e.amount_vnd for e in typed)})
    year, mm = month.split("-")
    expense = expenses.record_expense(
        session, ctx, branch_id=branch_id, category="salary", method=method, paid_on=paid_on, period=month,
        amount_vnd=amount, confirm_duplicate=True,
        description=f"Lương tháng {mm}/{year}: {len(slips)} người, gồm BHXH công ty đóng (hoa hồng đã tính riêng)",
    )
    period = _period(session, branch_id, month)
    period.expense_id = expense.id
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


# --------------------------------------------------------------------------- an employee's own payslips

def my_slips(session: Session, ctx: TenantContext) -> list[dict]:
    permissions.require(session, ctx, "payroll.own")
    if ctx.employee_id is None:
        raise Forbidden("Your account is not linked to an employee", code="no_employee")
    rows = session.execute(
        select(PayrollPeriod.month, PayrollPeriod.closed_at, PayrollSlip.data_json)
        .join(PayrollSlip, PayrollSlip.period_id == PayrollPeriod.id)
        .where(PayrollSlip.employee_id == ctx.employee_id)
        .order_by(PayrollPeriod.month.desc()).limit(12)
    ).all()
    return [{"month": month, "closed_at": closed_at, **json.loads(data)} for month, closed_at, data in rows]
