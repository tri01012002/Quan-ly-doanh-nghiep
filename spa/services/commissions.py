"""Commission for performers (did the service), assistants (helped) and sellers (customer care or collaborator).

Only completed bookings earn commission, on the amount actually charged (``charged_vnd``, or the
list price when nothing else was entered), counted in the month of the service date in the
branch's time zone. The rate is the most specific one that exists: this employee on this service,
then this employee on any service, then this service for everyone, then the spa-wide default.
No rate: nothing earned, shown as such so the gap is visible.

An open month is always worked out from the current rates. Closing a month freezes its lines,
so later rate changes, price corrections or late completions cannot change what was paid;
bookings in a closed month can no longer be completed or have their amount changed until the
owner reopens it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    CommissionLine,
    CommissionPeriod,
    CommissionRule,
    Customer,
    Employee,
    Service,
    User,
)
from spa.models.commission import COMMISSION_ROLES, RULE_KINDS
from spa.tenancy import MANAGERS, TenantContext, load_branch

VIEW_ALL = ("owner", "manager", "accountant")
CLOSERS = ("owner", "manager", "accountant")
UNRESOLVED = ("held", "confirmed", "checked_in")
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
MAX_AMOUNT = 10_000_000_000


# --------------------------------------------------------------------------- rates

def _scope_key(role: str, service_id: str | None, employee_id: str | None) -> str:
    return f"{role}:{service_id or '*'}:{employee_id or '*'}"


def _rule_out(rule: CommissionRule) -> dict:
    return {
        "id": rule.id, "role": rule.role, "service_id": rule.service_id, "employee_id": rule.employee_id,
        "kind": rule.kind, "percent": rule.rate_bp / 100 if rule.rate_bp is not None else None,
        "amount_vnd": rule.amount_vnd, "updated_at": rule.updated_at,
    }


def list_rules(session: Session, ctx: TenantContext) -> list[dict]:
    ctx.require(*VIEW_ALL)
    rules = session.execute(
        select(CommissionRule).where(CommissionRule.organization_id == ctx.organization_id)
    ).scalars().all()
    if ctx.branch_id is not None:  # a branch manager sees shared rates and their own staff's
        rules = [r for r in rules if r.branch_id in (None, ctx.branch_id)]
    return [_rule_out(r) for r in sorted(rules, key=lambda r: (r.role, r.scope_key))]


def _check_refs(session: Session, ctx: TenantContext, service_id: str | None, employee_id: str | None) -> str | None:
    if service_id is not None:
        service = session.get(Service, service_id)
        if service is None or service.organization_id != ctx.organization_id:
            raise NotFound("Service not found")
    if employee_id is None:
        return None
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    ctx.check_branch(employee.branch_id)
    return employee.branch_id


def set_rule(session: Session, ctx: TenantContext, *, role: str, kind: str, service_id: str | None = None,
             employee_id: str | None = None, percent: float | None = None, amount_vnd: int | None = None) -> dict:
    """Create or replace the rate for one scope."""
    ctx.require_settings_editor()
    if role not in COMMISSION_ROLES:
        raise InvalidRequest("Unknown commission role", code="invalid_commission_role")
    if kind not in RULE_KINDS:
        raise InvalidRequest("Unknown rate kind", code="invalid_rate_kind")
    rate_bp = None
    if kind == "percent":
        if percent is None or not 0 <= percent <= 100:
            raise InvalidRequest("Percent must be between 0 and 100", code="invalid_percent")
        rate_bp = round(percent * 100)
        if abs(rate_bp - percent * 100) > 1e-6:
            raise InvalidRequest("Percent can have at most 2 decimals", code="invalid_percent")
        amount_vnd = None
    else:
        if amount_vnd is None or not 0 <= amount_vnd <= MAX_AMOUNT:
            raise InvalidRequest("Amount must be zero or more", code="invalid_amount")
    if employee_id is None and ctx.branch_id is not None:
        # Shared rates apply to every branch: a manager limited to one branch can't change them.
        raise Forbidden("Only an owner or a manager of all branches can change shared rates",
                        code="branch_forbidden")
    branch_id = _check_refs(session, ctx, service_id, employee_id)
    key = _scope_key(role, service_id, employee_id)
    rule = session.execute(select(CommissionRule).where(
        CommissionRule.organization_id == ctx.organization_id, CommissionRule.scope_key == key)).scalar_one_or_none()
    if rule is None:
        rule = CommissionRule(organization_id=ctx.organization_id, role=role, service_id=service_id,
                              employee_id=employee_id, branch_id=branch_id, scope_key=key)
        session.add(rule)
    rule.kind, rule.rate_bp, rule.amount_vnd = kind, rate_bp, amount_vnd
    rule.updated_at = timeutil.now()
    session.commit()
    return _rule_out(rule)


def delete_rule(session: Session, ctx: TenantContext, rule_id: str) -> None:
    ctx.require_settings_editor()
    rule = session.get(CommissionRule, rule_id)
    if rule is None or rule.organization_id != ctx.organization_id:
        raise NotFound("Commission rate not found")
    if rule.branch_id is None and ctx.branch_id is not None:
        raise Forbidden("Only an owner or a manager of all branches can change shared rates",
                        code="branch_forbidden")
    if rule.branch_id is not None:
        ctx.check_branch(rule.branch_id)
    session.delete(rule)
    session.commit()


@dataclass(frozen=True)
class Rate:
    scope: str | None
    kind: str | None = None
    rate_bp: int | None = None
    amount_vnd: int | None = None

    def apply(self, base: int) -> int:
        if self.kind == "percent":
            return (base * self.rate_bp + 5000) // 10000  # rounded to the nearest đồng
        if self.kind == "fixed":
            return self.amount_vnd
        return 0


class RateBook:
    def __init__(self, rules: list[CommissionRule]) -> None:
        self.by_key = {r.scope_key: r for r in rules}

    def find(self, role: str, service_id: str, employee_id: str) -> Rate:
        for scope, key in (("employee_service", _scope_key(role, service_id, employee_id)),
                           ("employee", _scope_key(role, None, employee_id)),
                           ("service", _scope_key(role, service_id, None)),
                           ("default", _scope_key(role, None, None))):
            rule = self.by_key.get(key)
            if rule is not None:
                return Rate(scope, rule.kind, rule.rate_bp, rule.amount_vnd)
        return Rate(None)


# --------------------------------------------------------------------------- months

def parse_month(month: str) -> tuple[date, date]:
    match = MONTH.match(month or "")
    if not match:
        raise InvalidRequest("Month must look like 2027-01", code="invalid_month")
    first = date(int(match.group(1)), int(match.group(2)), 1)
    following = (first + timedelta(days=32)).replace(day=1)
    return first, following - timedelta(days=1)


def month_of(booking: Booking, tz_name: str) -> str:
    return booking.start_at.astimezone(timeutil.zone(tz_name)).strftime("%Y-%m")


def ensure_month_open(session: Session, booking: Booking) -> None:
    """Refuse changes that would alter a closed month's commission, or a day in closed books."""
    from spa.services import periods  # noqa: PLC0415

    periods.ensure_open_at(session, booking.branch_id, booking.start_at, "booking")
    branch = session.get(Branch, booking.branch_id)
    month = month_of(booking, branch.timezone)
    closed = session.execute(select(CommissionPeriod.id).where(
        CommissionPeriod.branch_id == booking.branch_id, CommissionPeriod.month == month)).first()
    if closed:
        raise Conflict("Commission for this month is closed; the owner must reopen it first",
                       code="commission_month_closed", details={"month": month})


def _month_bookings(session: Session, branch: Branch, month: str) -> tuple[list[Booking], int]:
    first, last = parse_month(month)
    start, end = timeutil.range_bounds(first, last, branch.timezone)
    rows = session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end,
        Booking.status.in_(("completed", *UNRESOLVED)),
    ).order_by(Booking.start_at)).scalars().all()
    now = timeutil.now()
    unresolved = sum(1 for b in rows if b.status in UNRESOLVED
                     and not (b.status == "held" and b.hold_expires_at and b.hold_expires_at <= now))
    return [b for b in rows if b.status == "completed"], unresolved


def _live_lines(session: Session, organization_id: str, bookings: list[Booking]) -> list[dict]:
    book = RateBook(session.execute(
        select(CommissionRule).where(CommissionRule.organization_id == organization_id)).scalars().all())
    lines = []
    for b in bookings:
        base = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
        earners = [("performer", b.employee_id)]
        if b.assistant_employee_id:
            earners.append(("assistant", b.assistant_employee_id))
        if b.sales_employee_id:
            earners.append(("seller", b.sales_employee_id))
        for role, employee_id in earners:
            rate = book.find(role, b.service_id, employee_id)
            lines.append({"booking_id": b.id, "employee_id": employee_id, "role": role, "base_vnd": base,
                          "rule_scope": rate.scope, "kind": rate.kind, "rate_bp": rate.rate_bp,
                          "amount_vnd": rate.amount_vnd, "commission_vnd": rate.apply(base)})
    return lines


def _period(session: Session, branch_id: str, month: str) -> CommissionPeriod | None:
    return session.execute(select(CommissionPeriod).where(
        CommissionPeriod.branch_id == branch_id, CommissionPeriod.month == month)).scalar_one_or_none()


def statement(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
              employee_id: str | None = None) -> dict:
    """A month's commission for a branch: per employee totals and every line behind them.

    Owners, managers and accountants see everyone; other staff see only their own lines.
    """
    if ctx.role not in VIEW_ALL:
        if ctx.employee_id is None:
            raise Forbidden("Your account is not linked to an employee", code="no_employee")
        employee_id = ctx.employee_id
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id:
        raise NotFound("Branch not found")
    if ctx.role in VIEW_ALL:
        load_branch(session, ctx, branch_id)
    else:
        ctx.check_branch(branch_id)
    parse_month(month)

    period = _period(session, branch_id, month)
    unresolved = 0
    if period is not None:
        lines = [{"booking_id": l.booking_id, "employee_id": l.employee_id, "role": l.role, "base_vnd": l.base_vnd,
                  "rule_scope": l.rule_scope, "kind": l.kind, "rate_bp": l.rate_bp, "amount_vnd": l.amount_vnd,
                  "commission_vnd": l.commission_vnd}
                 for l in session.execute(select(CommissionLine).where(CommissionLine.period_id == period.id)).scalars()]
    else:
        bookings, unresolved = _month_bookings(session, branch, month)
        lines = _live_lines(session, ctx.organization_id, bookings)
    if employee_id is not None:
        lines = [l for l in lines if l["employee_id"] == employee_id]

    booking_ids = {l["booking_id"] for l in lines}
    details = {}
    if booking_ids:
        for b, service_name, customer_name in session.execute(
            select(Booking, Service.name, Customer.full_name)
            .join(Service, Service.id == Booking.service_id).join(Customer, Customer.id == Booking.customer_id)
            .where(Booking.id.in_(booking_ids))
        ).all():
            details[b.id] = {"start_at": b.start_at, "service_id": b.service_id, "service_name": service_name,
                             "customer_name": customer_name, "price_vnd": b.price_vnd}
    names = {e.id: e for e in session.execute(select(Employee).where(
        Employee.id.in_({l["employee_id"] for l in lines}))).scalars()} if lines else {}

    totals: dict[str, dict] = defaultdict(lambda: {"performer_vnd": 0, "assistant_vnd": 0, "seller_vnd": 0,
                                                   "services": 0, "assisted": 0, "sold": 0,
                                                   "base_vnd": 0, "missing_rate": 0})
    out_lines = []
    for line in lines:
        detail = details.get(line["booking_id"], {})
        employee = names.get(line["employee_id"])
        row = totals[line["employee_id"]]
        row[f"{line['role']}_vnd"] += line["commission_vnd"]
        row[{"performer": "services", "assistant": "assisted"}.get(line["role"], "sold")] += 1
        row["base_vnd"] += line["base_vnd"]
        row["missing_rate"] += line["rule_scope"] is None
        out_lines.append({**line, **detail, "employee_name": employee.full_name if employee else "?",
                          "percent": line["rate_bp"] / 100 if line["rate_bp"] is not None else None})
    out_lines.sort(key=lambda l: (l.get("start_at") or datetime.min, l["role"]))
    employees = []
    for emp_id, row in totals.items():
        employee = names.get(emp_id)
        employees.append({"employee_id": emp_id, "full_name": employee.full_name if employee else "?",
                          "department": employee.department if employee else None,
                          **row, "total_vnd": row["performer_vnd"] + row["assistant_vnd"] + row["seller_vnd"]})
    employees.sort(key=lambda r: (-r["total_vnd"], r["full_name"]))

    first, last = parse_month(month)
    _, month_end = timeutil.range_bounds(first, last, branch.timezone)
    closer = session.get(User, period.closed_by_user_id) if period and period.closed_by_user_id else None
    return {
        "branch_id": branch_id,
        "month": month,
        "status": "closed" if period else "open",
        "closed_at": period.closed_at if period else None,
        "closed_by": closer.full_name if closer else None,
        "month_over": timeutil.now() >= month_end,
        "unresolved_bookings": unresolved,
        "total_vnd": sum(r["total_vnd"] for r in employees),
        "employees": employees,
        "lines": out_lines,
    }


def close_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    ctx.require(*CLOSERS)
    branch = load_branch(session, ctx, branch_id)
    first, last = parse_month(month)
    _, month_end = timeutil.range_bounds(first, last, branch.timezone)
    if timeutil.now() < month_end:
        raise Conflict("The month is not over yet", code="month_not_over")
    if _period(session, branch_id, month) is not None:
        raise Conflict("This month is already closed", code="commission_month_closed", details={"month": month})
    bookings, unresolved = _month_bookings(session, branch, month)
    if unresolved:
        raise Conflict("Some bookings in this month are still open: mark them completed, no-show or cancelled first",
                       code="month_has_open_bookings", details={"count": unresolved})
    lines = _live_lines(session, ctx.organization_id, bookings)
    period = CommissionPeriod(organization_id=ctx.organization_id, branch_id=branch_id, month=month,
                              total_vnd=sum(l["commission_vnd"] for l in lines), line_count=len(lines),
                              closed_by_user_id=ctx.user_id, closed_at=timeutil.now())
    session.add(period)
    session.flush()
    session.add_all(CommissionLine(organization_id=ctx.organization_id, period_id=period.id, **line) for line in lines)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def reopen_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    """Owner only: unfreeze a month (e.g. a mistake found after closing). It is recalculated live."""
    ctx.require("owner")
    load_branch(session, ctx, branch_id)
    parse_month(month)
    period = _period(session, branch_id, month)
    if period is None:
        raise Conflict("This month is not closed", code="commission_month_open")
    session.execute(delete(CommissionLine).where(CommissionLine.period_id == period.id))
    session.delete(period)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)
