"""Commission for the people who took part in a service (Excel "Nghiệp vụ kế toán", sheet Quy tắc hoa hồng):
performer (did it), assistant (helped), seller (tư vấn: consulted / sold), referrer (staff who brought the
customer) and collaborator (the CTV whose code is on the customer).

Only completed bookings earn commission, on the amount actually charged (``charged_vnd``, or the
list price when nothing else was entered), counted in the month of the service date in the
branch's time zone. The rate is the most specific one that exists: this employee on this service,
then this employee on any service, then this service for everyone, then the spa-wide default; of each,
the version in force on the service day (``effective_from``). No rate: nothing earned, shown as such so
the gap is visible.

Several people in one role share it (``BookingStaff.share_bp``): with one rate for all of them the role's
commission is worked out once and split by the shares, the rounding đồng going to the largest remainders,
so the parts always add up to the role's total. One person in two roles earns each role separately.
Money given back for a service (a refund tied to the booking) lowers its base in the same month; given back
in a later month, it makes negative adjustment lines in that month, so a closed month is never changed.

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
    BookingStaff,
    Branch,
    CommissionLine,
    CommissionPeriod,
    CommissionRule,
    Customer,
    Employee,
    Payment,
    Service,
    User,
)
from spa.models.commission import ALWAYS, COMMISSION_ROLES, ROLE_LABELS, RULE_KINDS
from spa.services import permissions
from spa.tenancy import MANAGERS, TenantContext, load_branch

# Seeing everyone's commission: permission "reports.accounting"; changing rates: "commissions.configure";
# closing a month: "commissions.close" (Cấu hình > Phân quyền).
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
        "effective_from": None if rule.effective_from == ALWAYS else rule.effective_from,
        "role_label": ROLE_LABELS.get(rule.role, rule.role),
    }


def sees_everyone(session: Session, ctx: TenantContext) -> bool:
    return permissions.has(session, ctx, "reports.accounting")


def list_rules(session: Session, ctx: TenantContext) -> list[dict]:
    if not (sees_everyone(session, ctx) or permissions.has(session, ctx, "commissions.configure")):
        raise Forbidden("Your role cannot see commission rates", code="permission_denied")
    rules = session.execute(
        select(CommissionRule).where(CommissionRule.organization_id == ctx.organization_id)
    ).scalars().all()
    if ctx.branch_id is not None:  # a branch manager sees shared rates and their own staff's
        rules = [r for r in rules if r.branch_id in (None, ctx.branch_id)]
    return [_rule_out(r) for r in sorted(rules, key=lambda r: (r.role, r.scope_key, r.effective_from))]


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
             employee_id: str | None = None, percent: float | None = None, amount_vnd: int | None = None,
             effective_from: date | None = None) -> dict:
    """Create or replace the rate for one scope from a day on (``effective_from``; none: from always). An
    older version of the same scope keeps applying to services done before that day."""
    permissions.require(session, ctx, "commissions.configure")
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
    day = effective_from or ALWAYS
    if effective_from is not None and effective_from.year < 2001:
        raise InvalidRequest("Effective day is too far back", code="invalid_effective_from")
    rule = session.execute(select(CommissionRule).where(
        CommissionRule.organization_id == ctx.organization_id, CommissionRule.scope_key == key,
        CommissionRule.effective_from == day)).scalar_one_or_none()
    if rule is None:
        rule = CommissionRule(organization_id=ctx.organization_id, role=role, service_id=service_id,
                              employee_id=employee_id, branch_id=branch_id, scope_key=key, effective_from=day)
        session.add(rule)
    rule.kind, rule.rate_bp, rule.amount_vnd = kind, rate_bp, amount_vnd
    rule.updated_at = timeutil.now()
    session.commit()
    return _rule_out(rule)


def delete_rule(session: Session, ctx: TenantContext, rule_id: str) -> None:
    permissions.require(session, ctx, "commissions.configure")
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
        self.by_key: dict[str, list[CommissionRule]] = defaultdict(list)
        for r in sorted(rules, key=lambda r: r.effective_from, reverse=True):
            self.by_key[r.scope_key].append(r)  # newest version first

    def _in_force(self, key: str, day: date | None) -> CommissionRule | None:
        for rule in self.by_key.get(key, ()):
            if day is None or rule.effective_from <= day:
                return rule
        return None

    def find(self, role: str, service_id: str, employee_id: str, day: date | None = None) -> Rate:
        for scope, key in (("employee_service", _scope_key(role, service_id, employee_id)),
                           ("employee", _scope_key(role, None, employee_id)),
                           ("service", _scope_key(role, service_id, None)),
                           ("default", _scope_key(role, None, None))):
            rule = self._in_force(key, day)
            if rule is not None:
                return Rate(scope, rule.kind, rule.rate_bp, rule.amount_vnd)
        return Rate(None)


def split(total: int, shares: list[int]) -> list[int]:
    """``total`` split by ``shares`` (basis points adding up to 10000), the parts adding up to ``total``
    exactly: each gets the rounded-down part, the leftover đồng go to the largest remainders."""
    if not shares:
        return []
    weight = sum(shares)
    exact = [total * s for s in shares]
    parts = [e // weight for e in exact]
    left = total - sum(parts)
    order = sorted(range(len(shares)), key=lambda i: (-(exact[i] % weight), i))
    for i in order[:left]:
        parts[i] += 1
    return parts


def normalize_shares(weights: list[float]) -> list[int]:
    """Parts as given (60/40, or 2 parts / 1 part) to basis points adding up to 10000."""
    if any(w is None or w <= 0 for w in weights):
        raise InvalidRequest("Each person's part must be more than zero", code="invalid_share")
    scaled = [round(w * 10000) for w in weights]  # 2 decimals of a percent are kept
    return split(10000, scaled)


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


def earners(session: Session, bookings: list[Booking]) -> dict[str, dict[str, list[tuple[str, int]]]]:
    """booking id -> role -> [(employee id, share in basis points)]: the BookingStaff rows of a role, or else
    the booking's single field for it (performer, assistant, seller) and the customer's CTV (collaborator)."""
    if not bookings:
        return {}
    ids = [b.id for b in bookings]
    rows = session.execute(select(BookingStaff).where(BookingStaff.booking_id.in_(ids))
                           .order_by(BookingStaff.share_bp.desc(), BookingStaff.created_at)).scalars().all()
    staff: dict[str, dict[str, list[tuple[str, int]]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        staff[r.booking_id][r.role].append((r.employee_id, r.share_bp))
    ctv = dict(session.execute(select(Customer.id, Customer.collaborator_id).where(
        Customer.id.in_({b.customer_id for b in bookings}), Customer.collaborator_id.is_not(None))).all())
    out = {}
    for b in bookings:
        roles = {role: list(people) for role, people in staff.get(b.id, {}).items()}
        for role, employee_id in (("performer", b.employee_id), ("assistant", b.assistant_employee_id),
                                  ("seller", b.sales_employee_id), ("collaborator", ctv.get(b.customer_id))):
            if role not in roles and employee_id:
                roles[role] = [(employee_id, 10000)]
        out[b.id] = roles
    return out


def _booking_lines(book: RateBook, b: Booking, roles: dict[str, list[tuple[str, int]]], base: int,
                   day: date) -> list[dict]:
    """Lines of one booking on ``base``: per role, per person, with their share."""
    lines = []
    for role in COMMISSION_ROLES:
        people = roles.get(role) or []
        if not people:
            continue
        rates = [book.find(role, b.service_id, employee_id, day) for employee_id, _ in people]
        shares = [share for _, share in people]
        if len(set(rates)) == 1:  # one rate for everyone in the role: worked out once, then split
            amounts = split(rates[0].apply(base), shares)
        else:  # each person's own rate on their part of the amount
            amounts = [r.apply(part) if r.kind == "percent" else split(r.apply(base), shares)[k]
                       for k, (r, part) in enumerate(zip(rates, split(base, shares), strict=True))]
        for (employee_id, share), rate, amount, part in zip(people, rates, amounts, split(base, shares), strict=True):
            lines.append({"booking_id": b.id, "employee_id": employee_id, "role": role, "base_vnd": part,
                          "share_bp": share, "rule_scope": rate.scope, "kind": rate.kind, "rate_bp": rate.rate_bp,
                          "amount_vnd": rate.amount_vnd, "commission_vnd": amount, "refund_payment_id": None})
    return lines


def _scaled(lines: list[dict], numerator: int, denominator: int) -> list[dict]:
    """The lines for part of the base (numerator / denominator), each rounded to the đồng."""
    if denominator <= 0:
        return [{**l, "base_vnd": 0, "commission_vnd": 0} for l in lines]
    return [{**l, "base_vnd": (l["base_vnd"] * numerator + denominator // 2) // denominator,
             "commission_vnd": (l["commission_vnd"] * numerator + denominator // 2) // denominator} for l in lines]


def _refunds(session: Session, booking_ids: list[str], before=None, start=None) -> list[Payment]:
    if not booking_ids:
        return []
    query = select(Payment).where(Payment.booking_id.in_(booking_ids), Payment.kind == "refund",
                                  Payment.voided_at.is_(None))
    if before is not None:
        query = query.where(Payment.received_at < before)
    if start is not None:
        query = query.where(Payment.received_at >= start)
    return session.execute(query.order_by(Payment.received_at)).scalars().all()


def _live_lines(session: Session, organization_id: str, bookings: list[Booking], branch: Branch | None = None,
                month: str | None = None) -> list[dict]:
    book = RateBook(session.execute(
        select(CommissionRule).where(CommissionRule.organization_id == organization_id)).scalars().all())
    tz = timeutil.zone(branch.timezone) if branch is not None else timeutil.zone("Asia/Ho_Chi_Minh")
    start = end = None
    if month is not None:
        first, last = parse_month(month)
        start, end = timeutil.range_bounds(first, last, branch.timezone)
    people = earners(session, bookings)
    refunded: dict[str, int] = defaultdict(int)
    for r in _refunds(session, [b.id for b in bookings], before=end):
        refunded[r.booking_id] += r.amount_vnd
    lines = []
    for b in bookings:
        base = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
        full = _booking_lines(book, b, people[b.id], base, b.start_at.astimezone(tz).date())
        net = max(0, base - refunded.get(b.id, 0))
        lines.extend(full if net == base else _scaled(full, net, base))
    if month is not None:
        lines.extend(_adjustments(session, book, branch, start, end, tz))
    return lines


def _adjustments(session: Session, book: RateBook, branch: Branch, start, end, tz) -> list[dict]:
    """Money given back this month for a service of an earlier month: negative lines for its earners."""
    refunds = session.execute(select(Payment, Booking).join(Booking, Booking.id == Payment.booking_id).where(
        Payment.branch_id == branch.id, Payment.kind == "refund", Payment.voided_at.is_(None),
        Payment.received_at >= start, Payment.received_at < end, Booking.start_at < start,
        Booking.status == "completed")).all()
    if not refunds:
        return []
    people = earners(session, [b for _, b in refunds])
    lines = []
    for payment, b in refunds:
        base = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
        if base <= 0:
            continue
        given = min(payment.amount_vnd, base)
        for line in _scaled(_booking_lines(book, b, people[b.id], base, b.start_at.astimezone(tz).date()), given, base):
            lines.append({**line, "base_vnd": -line["base_vnd"], "commission_vnd": -line["commission_vnd"],
                          "refund_payment_id": payment.id})
    return lines


def _period(session: Session, branch_id: str, month: str) -> CommissionPeriod | None:
    return session.execute(select(CommissionPeriod).where(
        CommissionPeriod.branch_id == branch_id, CommissionPeriod.month == month)).scalar_one_or_none()


def statement(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
              employee_id: str | None = None) -> dict:
    """A month's commission for a branch: per employee totals and every line behind them.

    Who has "reports.accounting" sees everyone; other staff see only their own lines.
    """
    everyone = sees_everyone(session, ctx)
    if not everyone:
        if ctx.employee_id is None:
            raise Forbidden("Your account is not linked to an employee", code="no_employee")
        employee_id = ctx.employee_id
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id:
        raise NotFound("Branch not found")
    if everyone:
        load_branch(session, ctx, branch_id)
    else:
        ctx.check_branch(branch_id)
    parse_month(month)

    period = _period(session, branch_id, month)
    unresolved = 0
    if period is not None:
        lines = [{"booking_id": l.booking_id, "employee_id": l.employee_id, "role": l.role, "base_vnd": l.base_vnd,
                  "rule_scope": l.rule_scope, "kind": l.kind, "rate_bp": l.rate_bp, "amount_vnd": l.amount_vnd,
                  "commission_vnd": l.commission_vnd, "share_bp": l.share_bp,
                  "refund_payment_id": l.refund_payment_id}
                 for l in session.execute(select(CommissionLine).where(CommissionLine.period_id == period.id)).scalars()]
    else:
        bookings, unresolved = _month_bookings(session, branch, month)
        lines = _live_lines(session, ctx.organization_id, bookings, branch, month)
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

    totals: dict[str, dict] = defaultdict(lambda: {**{f"{r}_vnd": 0 for r in COMMISSION_ROLES},
                                                   "services": 0, "assisted": 0, "sold": 0, "referred": 0,
                                                   "collaborated": 0, "adjustments_vnd": 0,
                                                   "base_vnd": 0, "missing_rate": 0})
    counts = {"performer": "services", "assistant": "assisted", "seller": "sold", "referrer": "referred",
              "collaborator": "collaborated"}
    out_lines = []
    for line in lines:
        detail = details.get(line["booking_id"], {})
        employee = names.get(line["employee_id"])
        row = totals[line["employee_id"]]
        row[f"{line['role']}_vnd"] += line["commission_vnd"]
        if line.get("refund_payment_id"):
            row["adjustments_vnd"] += line["commission_vnd"]
        else:
            row[counts[line["role"]]] += 1
            row["missing_rate"] += line["rule_scope"] is None
        row["base_vnd"] += line["base_vnd"]
        out_lines.append({**line, **detail, "employee_name": employee.full_name if employee else "?",
                          "employee_code": employee.code if employee else None,
                          "role_label": ROLE_LABELS[line["role"]],
                          "share_pct": (line.get("share_bp") or 10000) / 100,
                          "percent": line["rate_bp"] / 100 if line["rate_bp"] is not None else None})
    out_lines.sort(key=lambda l: (l.get("start_at") or datetime.min, l["role"]))
    employees = []
    for emp_id, row in totals.items():
        employee = names.get(emp_id)
        employees.append({"employee_id": emp_id, "full_name": employee.full_name if employee else "?",
                          "department": employee.department if employee else None,
                          "code": employee.code if employee else None,
                          **row, "total_vnd": sum(row[f"{r}_vnd"] for r in COMMISSION_ROLES)})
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
        "role_labels": ROLE_LABELS,
    }


def close_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    permissions.require(session, ctx, "commissions.close")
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
    lines = _live_lines(session, ctx.organization_id, bookings, branch, month)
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


# --------------------------------------------------------------------------- who took part in a service

def _booking_for_staff(session: Session, ctx: TenantContext, booking_id: str) -> Booking:
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id:
        raise NotFound("Booking not found", code="booking_not_found")
    ctx.check_branch(booking.branch_id)
    return booking


def staff_out(session: Session, booking: Booking) -> dict:
    """Everyone credited on a booking, per role, with their part; ``explicit`` false where it comes from the
    booking's single field or the customer's CTV."""
    roles = earners(session, [booking])[booking.id]
    explicit = {r for (r,) in session.execute(select(BookingStaff.role).where(
        BookingStaff.booking_id == booking.id).distinct()).all()}
    ids = {e for people in roles.values() for e, _ in people}
    names = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(ids))).scalars()} if ids else {}
    return {
        "booking_id": booking.id,
        "roles": [{"role": role, "label": ROLE_LABELS[role], "explicit": role in explicit,
                   "people": [{"employee_id": e, "full_name": names[e].full_name if e in names else "?",
                               "code": names[e].code if e in names else None, "share_pct": share / 100}
                              for e, share in roles[role]]}
                  for role in COMMISSION_ROLES if roles.get(role)],
    }


def booking_staff(session: Session, ctx: TenantContext, booking_id: str) -> dict:
    booking = _booking_for_staff(session, ctx, booking_id)
    if not (permissions.has(session, ctx, "revenue.record") or sees_everyone(session, ctx)):
        raise Forbidden("Your role cannot see who took part", code="permission_denied")
    return staff_out(session, booking)


def set_booking_staff(session: Session, ctx: TenantContext, booking_id: str, staff: list[dict]) -> dict:
    """Record who took part (Excel KT-004…KT-009): ``[{role, employee_id, share}]``. Several people in a role
    share it by ``share`` (60 and 40, or 2 parts and 1 part); one person may be in several roles. The list
    replaces what was recorded; a role left out falls back to the booking's own field (and the customer's CTV)."""
    permissions.require(session, ctx, "revenue.record")
    booking = _booking_for_staff(session, ctx, booking_id)
    if booking.status in ("cancelled", "expired", "no_show"):
        raise Conflict("Nobody earns on a service that did not happen", code="booking_not_done")
    ensure_month_open(session, booking)
    grouped: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for item in staff:
        role, employee_id = item.get("role"), item.get("employee_id")
        if role not in COMMISSION_ROLES:
            raise InvalidRequest("Unknown role", code="invalid_commission_role")
        employee = session.get(Employee, employee_id) if employee_id else None
        if employee is None or employee.organization_id != ctx.organization_id or not employee.is_active:
            raise NotFound("Employee not found", code="employee_not_found")
        if (role == "collaborator") != (employee.department == "collaborator"):
            raise InvalidRequest("CTV commission is for collaborators, other roles for staff",
                                 code="collaborator_role_mismatch", details={"employee": employee.full_name})
        if any(e == employee_id for e, _ in grouped[role]):
            raise InvalidRequest("The same person is twice in one role", code="staff_duplicate",
                                 details={"employee": employee.full_name, "role": ROLE_LABELS[role]})
        share = item.get("share", 100 if not any(i.get("role") == role and i is not item for i in staff) else None)
        grouped[role].append((employee_id, share))
    before = staff_out(session, booking)
    session.execute(delete(BookingStaff).where(BookingStaff.booking_id == booking.id))
    for role, people in grouped.items():
        shares = normalize_shares([s for _, s in people])
        for (employee_id, _), share_bp in zip(people, shares, strict=True):
            session.add(BookingStaff(organization_id=ctx.organization_id, booking_id=booking.id,
                                     employee_id=employee_id, role=role, share_bp=share_bp))
    # The booking's single fields follow the main person of each role, for screens that show one name.
    for role, column in (("assistant", "assistant_employee_id"), ("seller", "sales_employee_id")):
        if role in grouped:
            setattr(booking, column, max(zip(grouped[role], normalize_shares([s for _, s in grouped[role]])),
                                         key=lambda p: p[1])[0][0])
    booking.updated_at = timeutil.now()
    session.flush()
    after = staff_out(session, booking)
    from spa.services import audit  # noqa: PLC0415

    def text(out: dict) -> str:
        return "; ".join(f"{r['label']}: " + ", ".join(f"{p['full_name']} {p['share_pct']:g}%" for p in r["people"])
                         for r in out["roles"])

    audit.note(session, ctx.organization_id, entity_type="booking_staff", entity_id=booking.id,
               label=f"Nhân viên tham gia lịch {booking.start_at:%d/%m/%Y}", branch_id=booking.branch_id,
               changes={"staff": [text(before), text(after)]})
    session.commit()
    return after
