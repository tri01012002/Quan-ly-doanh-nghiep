"""Bảng công: each employee's days in a period, from what the system already knows, corrected by hand with a reason.

A day is, in this order:

1. corrected by hand (TimesheetAdjustment: đi làm, nửa công, vắng, nghỉ phép năm / việc riêng / ốm / không lương,
   nghỉ lễ), with who did it, when and why;
2. approved leave (annual and personal leave are paid, sick leave is paid by social insurance, unpaid is not);
3. a check-in: a worked day (1 công), half when the day's planned shift is only a morning or an afternoon, or when
   the Wi-Fi attendance of the day was entered as half a day;
4. a public holiday of the payroll settings (paid), from the hiring day on;
5. a planned shift without a check-in, once the day is over: absent (vắng, not paid);
6. otherwise nothing: no shift, a day off.

Payroll counts the days from here (payroll._compute), so the timesheet, the summary of workdays and commission
and the payslip always agree. Correcting a day is refused once the month's payroll is closed.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Attendance, Branch, ConfigChange, Employee, PayrollPeriod, Shift, TimesheetAdjustment, WifiDay
from spa.models.hr import TIMESHEET_CODES
from spa.services import audit, leave, permissions, workdays
from spa.services.attendance import MAX_SESSION
from spa.tenancy import TenantContext, load_branch

CODE_LABELS = {
    "work": "Đi làm", "half": "Nửa công", "absent": "Vắng (không tính công)", "annual": "Nghỉ phép năm",
    "personal": "Nghỉ việc riêng có lương", "sick": "Nghỉ ốm (BHXH trả)", "unpaid": "Nghỉ không lương",
    "holiday": "Nghỉ lễ (có lương)",
}
SHORT = {"work": "X", "half": "½", "absent": "V", "annual": "P", "personal": "R", "sick": "Ô", "unpaid": "K",
         "holiday": "L"}
# Worked, in half days (so that half a day stays exact).
WORKED_HALVES = {"work": 2, "half": 1}
PAID_OFF = ("annual", "personal", "holiday")
LEAVE_CODES = ("annual", "personal", "sick", "unpaid")
MAX_DAYS = 62
MAX_PERIOD_DAYS = 366  # totals over an accounting period (quarter, year, any range)


def _may_view(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "timesheet.view", "timesheet.manage")


def _holidays(session: Session, organization_id: str) -> set[date]:
    from spa.services import payroll  # noqa: PLC0415  (payroll reads the timesheet)

    return {date.fromisoformat(h) for h in payroll._settings(session, organization_id)["holidays"]}


def _employees(session: Session, organization_id: str, branch_id: str) -> list[Employee]:
    """Staff of the branch (collaborators work outside the timesheet)."""
    return list(session.execute(select(Employee).where(
        Employee.organization_id == organization_id, Employee.branch_id == branch_id,
        Employee.department != "collaborator").order_by(Employee.full_name)).scalars())


def days(session: Session, organization_id: str, branch: Branch, first: date, last: date,
         employees: list[Employee] | None = None) -> dict[str, dict[date, dict]]:
    """employee id -> day -> {code, source, ...} for the days that have something. See the module docstring."""
    employees = employees if employees is not None else _employees(session, organization_id, branch.id)
    ids = [e.id for e in employees]
    if not ids:
        return {}
    tz = branch.timezone
    start, end = timeutil.range_bounds(first, last, tz)
    today = timeutil.local_today(tz)
    now = timeutil.now()

    def local(at) -> date:
        return at.astimezone(timeutil.zone(tz)).date()

    checked: dict[str, dict[date, list[Attendance]]] = defaultdict(lambda: defaultdict(list))
    for r in session.execute(select(Attendance).where(
            Attendance.employee_id.in_(ids), Attendance.check_in_at >= start, Attendance.check_in_at < end)
            .order_by(Attendance.check_in_at)).scalars():
        checked[r.employee_id][local(r.check_in_at)].append(r)
    shifts: dict[str, dict[date, list]] = defaultdict(lambda: defaultdict(list))
    zone = timeutil.zone(tz)
    for employee_id, start_at, end_at in session.execute(select(Shift.employee_id, Shift.start_at, Shift.end_at).where(
            Shift.employee_id.in_(ids), Shift.status == "planned", Shift.start_at >= start, Shift.start_at < end)).all():
        shifts[employee_id][local(start_at)].append((start_at.astimezone(zone), end_at.astimezone(zone)))
    leave_days = leave.approved_days(session, branch.id, first, last)
    half_leave = leave.approved_halves(session, branch.id, first, last)
    fixed: dict[str, dict[date, TimesheetAdjustment]] = defaultdict(dict)
    for a in session.execute(select(TimesheetAdjustment).where(
            TimesheetAdjustment.employee_id.in_(ids), TimesheetAdjustment.day >= first,
            TimesheetAdjustment.day <= last)).scalars():
        fixed[a.employee_id][a.day] = a
    wifi_halves = set(session.execute(select(WifiDay.attendance_id).where(
        WifiDay.employee_id.in_(ids), WifiDay.half.is_(True), WifiDay.attendance_id.is_not(None),
        WifiDay.day >= first, WifiDay.day <= last)).scalars())
    holidays = {d for d in _holidays(session, organization_id) if first <= d <= last}

    out: dict[str, dict[date, dict]] = {}
    for e in employees:
        own: dict[date, dict] = {}
        day = first
        while day <= last:
            records = checked[e.id].get(day, [])
            holiday = day in holidays and (e.hired_on is None or day >= e.hired_on)
            entry = {"holiday": holiday, "shift": day in shifts[e.id], "future": day > today}
            if records:
                entry.update(check_in=records[0].check_in_at, check_out=records[-1].check_out_at,
                             late_minutes=sum(r.late_minutes for r in records),
                             missing_checkout=any(r.check_out_at is None and r.check_in_at + MAX_SESSION <= now
                                                  for r in records))
            auto = None
            halves = half_leave.get(e.id, {}).get(day, [])
            if halves:
                entry["half_leave"] = [t for _, t in halves]
            if day in leave_days.get(e.id, {}):
                auto, source = leave_days[e.id][day], "leave"
            elif records:
                half = halves or workdays.is_half(shifts[e.id].get(day, [])) or all(r.id in wifi_halves for r in records)
                auto, source = "half" if half else "work", "attendance"
            elif holiday:
                auto, source = "holiday", "holiday"
            elif entry["shift"] and day < today:
                auto, source = "absent", "shift"
            else:
                source = None
            adjustment = fixed[e.id].get(day)
            if adjustment is not None:
                entry.update(code=adjustment.code, source="adjustment", auto_code=auto, reason=adjustment.reason,
                             adjusted_at=adjustment.updated_at)
            else:
                entry.update(code=auto, source=source)
            if entry["code"] is not None or records or entry["shift"] or halves:
                own[day] = entry
            day += timedelta(days=1)
        out[e.id] = own
    return out


def half_leave_of(entry: dict) -> list[str]:
    """Kinds of the half days of leave that count next to what the day is (a whole day worked or off leaves none)."""
    return entry.get("half_leave", []) if entry["code"] in (None, "half", "absent") else []


def totals(own: dict[date, dict]) -> dict:
    """Workdays of one employee: worked (đi làm, in công), paid days off, unpaid ones, and the paid total."""
    codes = [e["code"] for e in own.values()]
    worked_halves = sum(WORKED_HALVES.get(c, 0) for c in codes)
    paid_off = sum(1 for c in codes if c in PAID_OFF)
    halves = [t for e in own.values() for t in half_leave_of(e)]

    def days_off(*kinds: str) -> float | int:
        total = sum(2 for c in codes if c in kinds) + sum(1 for t in halves if t in kinds)
        return total // 2 if total % 2 == 0 else total / 2

    paid_halves = sum(1 for t in halves if t in PAID_OFF)
    return {
        "worked_units": worked_halves / 2,
        "paid_leave_days": days_off("annual", "personal"),
        "holiday_days": codes.count("holiday"),
        "sick_days": days_off("sick"),
        "unpaid_days": days_off("unpaid"),
        "absent_days": codes.count("absent"),
        "paid_units": (worked_halves + 2 * paid_off + paid_halves) / 2,  # tổng công tính lương
        "shift_days": sum(1 for e in own.values() if e["shift"]),
        "late_minutes": sum(e.get("late_minutes", 0) for e in own.values()),
        "missing_checkout": sum(1 for e in own.values() if e.get("missing_checkout")),
        "adjusted_days": sum(1 for e in own.values() if e["source"] == "adjustment"),
    }


def _period(start_day: date, end_day: date) -> None:
    if end_day < start_day:
        raise InvalidRequest("The period ends before it starts", code="invalid_period")
    if (end_day - start_day).days + 1 > MAX_DAYS:
        raise InvalidRequest(f"At most {MAX_DAYS} days at a time", code="period_too_long")


def sheet(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """The timesheet of a branch: every staff member's days, their totals, and per week."""
    _may_view(session, ctx)
    branch = load_branch(session, ctx, branch_id)
    _period(start_day, end_day)
    employees = _employees(session, ctx.organization_id, branch.id)
    by_employee = days(session, ctx.organization_id, branch, start_day, end_day, employees)
    rows = []
    for e in employees:
        own = by_employee.get(e.id, {})
        if not e.is_active and not own:
            continue
        weeks: dict[date, dict[date, dict]] = defaultdict(dict)
        for day, entry in own.items():
            weeks[day - timedelta(days=day.weekday())][day] = entry
        rows.append({
            "employee_id": e.id, "code": e.code, "full_name": e.full_name, "department": e.department,
            "is_active": e.is_active,
            "days": {d.isoformat(): {**entry, "label": CODE_LABELS.get(entry["code"]), "short": SHORT.get(entry["code"])}
                     for d, entry in sorted(own.items())},
            "totals": totals(own),
            "weeks": [{"week_start": w, **{k: v for k, v in totals(entries).items()
                                            if k in ("worked_units", "paid_units", "absent_days")}}
                      for w, entries in sorted(weeks.items())],
        })
    return {"branch_id": branch.id, "start_day": start_day, "end_day": end_day,
            "work_month": workdays.month_out(session, ctx, branch.id, f"{start_day:%Y-%m}"),
            "codes": [{"code": c, "label": CODE_LABELS[c], "short": SHORT[c]} for c in TIMESHEET_CODES],
            "can_edit": permissions.has(session, ctx, "timesheet.manage"),
            "employees": rows}


def period_totals(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """Workdays over an accounting period (a quarter, a year, any range up to a year): per staff member the
    totals and the paid workdays of each month, to reconcile with the monthly summaries and payroll."""
    _may_view(session, ctx)
    branch = load_branch(session, ctx, branch_id)
    if end_day < start_day:
        raise InvalidRequest("The period ends before it starts", code="invalid_period")
    if (end_day - start_day).days + 1 > MAX_PERIOD_DAYS:
        raise InvalidRequest(f"At most {MAX_PERIOD_DAYS} days at a time", code="period_too_long")
    employees = _employees(session, ctx.organization_id, branch.id)
    by_employee = days(session, ctx.organization_id, branch, start_day, end_day, employees)
    months = []
    cursor = start_day.replace(day=1)
    while cursor <= end_day:
        months.append(f"{cursor:%Y-%m}")
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    rows = []
    for e in employees:
        own = by_employee.get(e.id, {})
        if not e.is_active and not own:
            continue
        per_month: dict[str, dict[date, dict]] = defaultdict(dict)
        for day, entry in own.items():
            per_month[f"{day:%Y-%m}"][day] = entry
        rows.append({"employee_id": e.id, "code": e.code, "full_name": e.full_name, "department": e.department,
                     "is_active": e.is_active, "totals": totals(own),
                     "months": {m: totals(per_month[m])["paid_units"] if m in per_month else 0 for m in months}})
    keys = ("worked_units", "paid_leave_days", "holiday_days", "sick_days", "unpaid_days", "absent_days", "paid_units",
            "adjusted_days")
    return {"branch_id": branch.id, "start_day": start_day, "end_day": end_day, "months": months, "rows": rows,
            "totals": {k: sum(r["totals"][k] for r in rows) for k in keys},
            "month_totals": {m: sum(r["months"][m] for r in rows) for m in months}}


def set_day(session: Session, ctx: TenantContext, *, branch_id: str, employee_id: str, day: date,
            code: str | None, reason: str | None) -> dict:
    """Correct one day (code) or give it back to what the system records (code None); a reason is required and the
    change is logged (before, after, who, when). Not a day ahead, not in a month whose payroll is closed."""
    ctx = permissions.require(session, ctx, "timesheet.manage")
    branch = load_branch(session, ctx, branch_id)
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id or employee.branch_id != branch.id \
            or employee.department == "collaborator":
        raise NotFound("Employee not found", code="employee_not_found")
    permissions.refuse_own(ctx, employee.id)
    if code is not None and code not in TIMESHEET_CODES:
        raise InvalidRequest("Unknown kind of day", code="invalid_timesheet_code")
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say why the day is corrected", code="timesheet_reason_required")
    if day > timeutil.local_today(branch.timezone):
        raise InvalidRequest("Days ahead are not corrected: record leave for them", code="day_in_future")
    month = f"{day:%Y-%m}"
    if session.execute(select(PayrollPeriod.id).where(PayrollPeriod.branch_id == branch.id,
                                                      PayrollPeriod.month == month)).first():
        raise Conflict("This month's payroll is closed: the owner reopens it first", code="payroll_month_closed",
                       details={"month": month})
    before = days(session, ctx.organization_id, branch, day, day, [employee]).get(employee.id, {}).get(day, {})
    row = session.execute(select(TimesheetAdjustment).where(
        TimesheetAdjustment.employee_id == employee.id, TimesheetAdjustment.day == day)).scalar_one_or_none()
    now = timeutil.now()
    if code is None:
        if row is None:
            raise Conflict("This day was not corrected", code="timesheet_not_adjusted")
        session.delete(row)
    elif row is None:
        session.add(TimesheetAdjustment(organization_id=ctx.organization_id, branch_id=branch.id,
                                        employee_id=employee.id, day=day, code=code, reason=reason,
                                        created_by_user_id=ctx.user_id, created_at=now, updated_at=now))
    else:
        row.code, row.reason, row.updated_at, row.created_by_user_id = code, reason, now, ctx.user_id
    session.flush()
    after = days(session, ctx.organization_id, branch, day, day, [employee]).get(employee.id, {}).get(day, {})

    def label(entry: dict) -> str:
        text = CODE_LABELS.get(entry.get("code"), "(trống)")
        return f"{text} (sửa tay)" if entry.get("source") == "adjustment" else text

    audit.note(session, ctx.organization_id, entity_type="timesheet", entity_id=employee.id,
               label=f"Bảng công {employee.full_name} ({employee.code}) ngày {day:%d/%m/%Y}", branch_id=branch.id,
               changes={"day_kind": [label(before), label(after)], "reason": [None, reason]})
    session.commit()
    return {"employee_id": employee.id, "day": day, **after, "label": CODE_LABELS.get(after.get("code"))}


MODULE_TYPES = ("timesheet", "commission_month", "commission_payout", "commission_adjustment", "booking_staff",
                "booking_recorded", "commission_rule", "collaborator")


def history(session: Session, ctx: TenantContext, *, branch_id: str, types: tuple[str, ...] = MODULE_TYPES,
            limit: int = 200) -> list[dict]:
    """What changed in workdays and commission (corrections, closing, approval, payouts, adjustments, who took
    part, rates): who, when, before, after. For whoever sees the accounting reports, without the whole log."""
    _may_view(session, ctx)
    branch = load_branch(session, ctx, branch_id)
    rows = session.execute(select(ConfigChange).where(
        ConfigChange.organization_id == ctx.organization_id, ConfigChange.entity_type.in_(types),
        (ConfigChange.branch_id == branch.id) | ConfigChange.branch_id.is_(None))
        .order_by(ConfigChange.id.desc()).limit(max(1, min(limit, 500)))).scalars().all()
    import json  # noqa: PLC0415

    return [{"id": r.id, "created_at": r.created_at, "actor_name": r.actor_name, "user_id": r.user_id,
             "entity_type": r.entity_type, "entity_id": r.entity_id, "label": r.entity_label, "action": r.action,
             "changes": json.loads(r.changes_json or "{}")} for r in rows]
