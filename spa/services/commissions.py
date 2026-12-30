"""Commission for the people who took part in a service (Excel "Nghiệp vụ kế toán", sheet Quy tắc hoa hồng):
performer (did it), assistant (helped), seller (tư vấn: consulted / sold), referrer (staff who brought the
customer) and collaborator (the CTV whose code is on the customer).

Only completed bookings earn commission. When (Cấu hình > Hoa hồng, ``Organization.commission_basis``):
- ``paid`` (the policy: "khách thanh toán bao nhiêu trích bấy nhiêu"): as the customer pays. A service earns its
  commission times the part of its revenue paid; the part paid in a month is earned in that month. Money is matched
  to the work as ``_Ledger`` says (tied to a booking or a plan first, then the oldest work not paid yet).
- ``charged``: in the month of the service date (branch time zone), on the amount actually charged
  (``charged_vnd``, or the list price when nothing else was entered).

A rate is a percent of the revenue or of the revenue less the service's cost (materials used and lab work: "doanh
thu − cost"), a fixed amount, or tiered: a percent set by the person's total base in the month across the spa
(the referrer: under 100 million 2.5%, from 100 million 4% ...), the reached tier applying to the whole month.
The rate is the most specific one that exists: this employee on this service, then this employee on any service,
then this service for everyone, then the service's commission group (Trụ, niềng / Nha tổng quát, sứ), then the
spa-wide default; at each level a rate for the person's status that day (probation, official) before one for
everyone; of each, the version in force on the service day (``effective_from``). No rate: nothing earned, shown
as such so the gap is visible.

Several people in one role share it (``BookingStaff.share_bp``): with one rate for all of them the role's
commission is worked out once and split by the shares, the rounding đồng going to the largest remainders,
so the parts always add up to the role's total. One person in two roles earns each role separately.
Money given back for a service comes off the people who earned it, at the rate they were paid (the tier reached
then), and leaves the tier of this month's own work alone.
Money given back for a service makes negative lines in the month it is given back (on payment: it lowers what is
paid; when done: a refund tied to the booking lowers its base in the same month, later it makes adjustment lines),
so a closed month is never changed.

An open month is always worked out from the current rates. Closing a month freezes its lines,
so later rate changes, price corrections or late completions cannot change what was paid;
bookings in a closed month can no longer be completed or have their amount changed until the
owner reopens it.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    BookingEvent,
    BookingStaff,
    Branch,
    CommissionAdjustment,
    CommissionLine,
    CommissionPayout,
    CommissionPeriod,
    CommissionRule,
    Customer,
    Employee,
    LabOrder,
    Organization,
    Payment,
    Service,
    StockMovement,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.models.hr import DEPARTMENT_LABELS, DEPARTMENTS
from spa.models.commission import (
    ALWAYS,
    BASE_LABELS,
    COMMISSION_ROLES,
    KIND_LABELS,
    PAYOUT_METHOD_LABELS,
    PERIOD_STATUS_LABELS,
    ROLE_LABELS,
    RULE_BASES,
    RULE_KINDS,
    STAFF_STATUSES,
    STATUS_LABELS,
)
from spa.services import customers, permissions
from spa.tenancy import TenantContext, load_branch

# Seeing everyone's commission: permission "reports.accounting"; changing rates: "commissions.configure";
# closing a month: "commissions.close" (Cấu hình > Phân quyền).
UNRESOLVED = ("held", "confirmed", "checked_in")
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
MAX_AMOUNT = 10_000_000_000
COMMISSION_BASES = ("paid", "charged")
BASIS_LABELS = {"paid": "Khi khách trả tiền: trả bao nhiêu trích bấy nhiêu",
                "charged": "Khi dịch vụ hoàn thành, theo số tiền đã tính"}


# --------------------------------------------------------------------------- rates

def _scope_key(role: str, service_id: str | None, employee_id: str | None, group: str | None = None,
               status: str | None = None, department: str | None = None) -> str:
    service = service_id or (f"g={group}" if group else "*")
    key = f"{role}:{service}:{employee_id or '*'}"
    if status:
        key = f"{key}:{status}"
    return f"{key}:t={department}" if department else key


def _tiers(rule: CommissionRule) -> tuple[tuple[int, int], ...]:
    return tuple((int(start), int(bp)) for start, bp in json.loads(rule.tiers)) if rule.tiers else ()


def _rule_out(rule: CommissionRule) -> dict:
    return {
        "id": rule.id, "role": rule.role, "service_id": rule.service_id, "employee_id": rule.employee_id,
        "service_group": rule.service_group, "staff_status": rule.staff_status,
        "department": rule.department, "department_label": DEPARTMENT_LABELS.get(rule.department) if rule.department else None,
        "kind": rule.kind, "percent": rule.rate_bp / 100 if rule.rate_bp is not None else None,
        "amount_vnd": rule.amount_vnd, "base": rule.base or "revenue",
        "tiers": [{"from_vnd": start, "percent": bp / 100} for start, bp in _tiers(rule)] or None,
        "updated_at": rule.updated_at,
        "effective_from": None if rule.effective_from == ALWAYS else rule.effective_from,
        "role_label": ROLE_LABELS.get(rule.role, rule.role),
    }


def sees_everyone(session: Session, ctx: TenantContext) -> bool:
    return permissions.has(session, ctx, "commissions.view_all") and permissions.people(session, ctx, "commissions").everyone


def _may_see_rates(session: Session, ctx: TenantContext) -> None:
    if not (sees_everyone(session, ctx) or permissions.has_any(session, ctx, "commissions.configure", "commissions.policy_view")):
        raise Forbidden("Your role cannot see commission rates", code="permission_denied")


def list_rules(session: Session, ctx: TenantContext) -> list[dict]:
    _may_see_rates(session, ctx)
    rules = session.execute(
        select(CommissionRule).where(CommissionRule.organization_id == ctx.organization_id)
    ).scalars().all()
    # a branch manager sees shared rates and their own staff's
    rules = [r for r in rules if r.branch_id is None or ctx.sees_branch(r.branch_id)]
    return [_rule_out(r) for r in sorted(rules, key=lambda r: (r.role, r.scope_key, r.effective_from))]


def settings(session: Session, ctx: TenantContext) -> dict:
    """When commission is earned (``basis``) and the commission groups services are in."""
    _may_see_rates(session, ctx)
    org = session.get(Organization, ctx.organization_id)
    groups = session.execute(select(Service.commission_group).where(
        Service.organization_id == ctx.organization_id, Service.commission_group.is_not(None)).distinct()).scalars()
    rule_groups = session.execute(select(CommissionRule.service_group).where(
        CommissionRule.organization_id == ctx.organization_id, CommissionRule.service_group.is_not(None)).distinct())
    return {"basis": org.commission_basis, "basis_labels": BASIS_LABELS,
            "groups": sorted(set(groups) | set(rule_groups.scalars()))}


def set_basis(session: Session, ctx: TenantContext, basis: str) -> dict:
    """``paid``: commission as the customer pays (trả bao nhiêu trích bấy nhiêu); ``charged``: in the month the
    service is done, on the amount charged. Months already closed keep what they froze."""
    permissions.require(session, ctx, "commissions.configure")
    if ctx.branch_ids is not None:
        raise Forbidden("Only an owner or a manager of all branches can change shared rates", code="branch_forbidden")
    if basis not in COMMISSION_BASES:
        raise InvalidRequest("Commission is earned on payment or when the service is done", code="invalid_basis")
    org = session.get(Organization, ctx.organization_id)
    org.commission_basis = basis
    session.commit()
    return settings(session, ctx)


def set_service_group(session: Session, ctx: TenantContext, service_id: str, group: str | None) -> dict:
    """Put a service in a commission group (Trụ, niềng / Nha tổng quát, sứ ...), or take it out (None): the
    group's rates then apply to it. Changes open months; closed months keep what they froze."""
    permissions.require(session, ctx, "commissions.configure")
    if ctx.branch_ids is not None:
        raise Forbidden("Only an owner or a manager of all branches can change shared rates", code="branch_forbidden")
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id:
        raise NotFound("Service not found")
    service.commission_group = clean_group(group)
    session.commit()
    return {"service_id": service.id, "commission_group": service.commission_group}


def clean_group(group: str | None) -> str | None:
    """A commission group as stored: spaces trimmed and single, None when empty."""
    if group is None:
        return None
    text = " ".join(str(group).split())
    if len(text) > 64:
        raise InvalidRequest("A commission group name has at most 64 characters", code="invalid_commission_group")
    return text or None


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


def _percent_bp(percent) -> int:
    if percent is None or not 0 <= percent <= 100:
        raise InvalidRequest("Percent must be between 0 and 100", code="invalid_percent")
    rate_bp = round(percent * 100)
    if abs(rate_bp - percent * 100) > 1e-6:
        raise InvalidRequest("Percent can have at most 2 decimals", code="invalid_percent")
    return rate_bp


def _parse_tiers(tiers: list[dict] | None) -> str:
    """Tiers as given (``[{from_vnd, percent}]``) to the stored JSON, checked: ascending, the first from 0."""
    if not tiers or len(tiers) > 20:
        raise InvalidRequest("A tiered rate has 1 to 20 tiers", code="invalid_tiers")
    out = []
    for tier in tiers:
        start = tier.get("from_vnd") if isinstance(tier, dict) else None
        if not isinstance(start, int) or not 0 <= start <= MAX_AMOUNT:
            raise InvalidRequest("Each tier starts at an amount of zero or more", code="invalid_tiers")
        out.append([start, _percent_bp(tier.get("percent"))])
    out.sort()
    if out[0][0] != 0:
        raise InvalidRequest("The first tier starts at 0", code="invalid_tiers")
    if len({start for start, _ in out}) != len(out):
        raise InvalidRequest("Two tiers start at the same amount", code="invalid_tiers")
    return json.dumps(out)


def set_rule(session: Session, ctx: TenantContext, *, role: str, kind: str, service_id: str | None = None,
             employee_id: str | None = None, percent: float | None = None, amount_vnd: int | None = None,
             effective_from: date | None = None, service_group: str | None = None, staff_status: str | None = None,
             base: str = "revenue", tiers: list[dict] | None = None, department: str | None = None) -> dict:
    """Create or replace the rate for one scope from a day on (``effective_from``; none: from always). An
    older version of the same scope keeps applying to services done before that day.

    The scope: a role, and a service or a commission group of services (none: every service), an employee (none:
    everyone) or a job title (``department``: doctor, technician ...; none: every title), and the staff status on
    the service day (probation, official; none: both). ``base``: the percent is of the revenue, or of the revenue
    less the service's cost (``margin``)."""
    permissions.require(session, ctx, "commissions.configure")
    return _put_rule(session, ctx, role=role, kind=kind, service_id=service_id, employee_id=employee_id,
                     percent=percent, amount_vnd=amount_vnd, effective_from=effective_from, service_group=service_group,
                     staff_status=staff_status, base=base, tiers=tiers, department=department)


def _put_rule(session: Session, ctx: TenantContext, *, role: str, kind: str, service_id: str | None,
              employee_id: str | None, percent: float | None, amount_vnd: int | None, effective_from: date | None,
              service_group: str | None, staff_status: str | None, base: str, tiers: list[dict] | None,
              department: str | None) -> dict:
    """set_rule once the caller's permission is checked (also used by the CTV module for CTV rates)."""
    permissions.refuse_own(ctx, employee_id)
    if role not in COMMISSION_ROLES:
        raise InvalidRequest("Unknown commission role", code="invalid_commission_role")
    if kind not in RULE_KINDS:
        raise InvalidRequest("Unknown rate kind", code="invalid_rate_kind")
    if base not in RULE_BASES:
        raise InvalidRequest("A rate is on the revenue or on the revenue less cost", code="invalid_rate_base")
    if staff_status not in (None, *STAFF_STATUSES):
        raise InvalidRequest("Staff status is probation or official", code="invalid_staff_status")
    group = clean_group(service_group)
    if service_id is not None and group is not None:
        raise InvalidRequest("A rate is for one service or one group, not both", code="invalid_rate_scope")
    if department is not None and department not in DEPARTMENTS:
        raise InvalidRequest("Unknown job title", code="invalid_department")
    if department is not None and employee_id is not None:
        raise InvalidRequest("A rate is for one employee or one job title, not both", code="invalid_rate_scope")
    rate_bp, tiers_json = None, None
    if kind == "percent":
        rate_bp, amount_vnd = _percent_bp(percent), None
    elif kind == "tiered":
        tiers_json, amount_vnd = _parse_tiers(tiers), None
    else:
        if amount_vnd is None or not 0 <= amount_vnd <= MAX_AMOUNT:
            raise InvalidRequest("Amount must be zero or more", code="invalid_amount")
        base = "revenue"  # a fixed amount does not depend on the base
    if employee_id is None and ctx.branch_ids is not None:
        # Shared rates apply to every branch: a manager limited to one branch can't change them.
        raise Forbidden("Only an owner or a manager of all branches can change shared rates",
                        code="branch_forbidden")
    branch_id = _check_refs(session, ctx, service_id, employee_id)
    key = _scope_key(role, service_id, employee_id, group, staff_status, department)
    day = effective_from or ALWAYS
    if effective_from is not None and effective_from.year < 2001:
        raise InvalidRequest("Effective day is too far back", code="invalid_effective_from")
    rule = session.execute(select(CommissionRule).where(
        CommissionRule.organization_id == ctx.organization_id, CommissionRule.scope_key == key,
        CommissionRule.effective_from == day)).scalar_one_or_none()
    if rule is None:
        rule = CommissionRule(organization_id=ctx.organization_id, role=role, service_id=service_id,
                              employee_id=employee_id, branch_id=branch_id, scope_key=key, effective_from=day,
                              service_group=group, staff_status=staff_status, department=department)
        session.add(rule)
    rule.kind, rule.rate_bp, rule.amount_vnd, rule.tiers, rule.base = kind, rate_bp, amount_vnd, tiers_json, base
    rule.updated_at = timeutil.now()
    session.commit()
    return _rule_out(rule)


def delete_rule(session: Session, ctx: TenantContext, rule_id: str) -> None:
    permissions.require(session, ctx, "commissions.configure")
    _delete_rule(session, ctx, rule_id)


def _delete_rule(session: Session, ctx: TenantContext, rule_id: str, role: str | None = None) -> None:
    """delete_rule once the caller's permission is checked; ``role``: only a rate of that role."""
    rule = session.get(CommissionRule, rule_id)
    if rule is None or rule.organization_id != ctx.organization_id or (role is not None and rule.role != role):
        raise NotFound("Commission rate not found")
    if rule.branch_id is None and ctx.branch_ids is not None:
        raise Forbidden("Only an owner or a manager of all branches can change shared rates",
                        code="branch_forbidden")
    if rule.branch_id is not None:
        ctx.check_branch(rule.branch_id)
    permissions.refuse_own(ctx, rule.employee_id)
    session.delete(rule)
    session.commit()


def _ratio(value: int, numerator: int, denominator: int) -> int:
    """``value * numerator / denominator`` rounded to the đồng, halves away from zero (so a refund takes back
    exactly what the same payment gave)."""
    if denominator <= 0:
        return 0
    product = value * numerator
    whole = (abs(product) * 2 + denominator) // (2 * denominator)
    return whole if product >= 0 else -whole


@dataclass(frozen=True)
class Rate:
    scope: str | None
    kind: str | None = None
    rate_bp: int | None = None
    amount_vnd: int | None = None
    base: str = "revenue"
    tiers: tuple[tuple[int, int], ...] = ()

    def base_of(self, revenue: int, cost: int) -> int:
        """What the percent is of: the revenue, or the revenue less the cost (never below zero)."""
        return max(0, revenue - cost) if self.base == "margin" else revenue

    def apply(self, base: int) -> int:
        if self.kind == "percent":
            return _ratio(base, self.rate_bp, 10000)  # rounded to the nearest đồng
        if self.kind == "fixed":
            return self.amount_vnd
        return 0  # tiered: worked out once the month's total is known; no rate: nothing

    def tier_bp(self, total: int) -> int:
        """The percent (basis points) of the highest tier ``total`` reaches."""
        reached = 0
        for start, bp in self.tiers:
            if total >= start:
                reached = bp
        return reached


def status_on(probation_until: date | None, day: date) -> str:
    return "probation" if probation_until is not None and day <= probation_until else "official"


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

    def find(self, role: str, service_id: str, employee_id: str, day: date | None = None,
             group: str | None = None, status: str | None = None, department: str | None = None) -> Rate:
        levels = [("employee_service", service_id, None, employee_id), ("employee", None, None, employee_id),
                  ("service", service_id, None, None)]
        if group:
            levels.append(("group", None, group, None))
        levels.append(("default", None, None, None))
        for scope, service, grp, employee in levels:
            # At each level: a rate for the person's job title before one for every title (not for a rate of the
            # person themselves), and for their status that day (probation / official) before one for everyone.
            titles = (department, None) if department and employee is None else (None,)
            for title in titles:
                for st in ((status, None) if status else (None,)):
                    rule = self._in_force(_scope_key(role, service, employee, grp, st, title), day)
                    if rule is not None:
                        name = ("title" if scope == "default" else f"title_{scope}") if title else scope
                        return Rate(name, rule.kind, rule.rate_bp, rule.amount_vnd, rule.base or "revenue",
                                    _tiers(rule))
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


def ensure_payment_not_counted(session: Session, payment: Payment) -> None:
    """A receipt that a closed month's commission counted is not cancelled: the closed month would keep it and no
    later month would take it back. Money given back (a refund) does come off."""
    branch = session.get(Branch, payment.branch_id)
    month = payment.received_at.astimezone(timeutil.zone(branch.timezone)).strftime("%Y-%m")
    counted = session.execute(select(CommissionPeriod.month).join(
        CommissionLine, CommissionLine.period_id == CommissionPeriod.id).join(
        Booking, Booking.id == CommissionLine.booking_id).where(
        CommissionPeriod.organization_id == payment.organization_id, CommissionPeriod.month >= month,
        Booking.customer_id == payment.customer_id, CommissionLine.paid_vnd.is_not(None),
        CommissionLine.paid_vnd != 0).order_by(CommissionPeriod.month).limit(1)).scalar()
    if counted:
        raise Conflict("Commission for this month is closed and counted this receipt: make a refund instead",
                       code="commission_month_closed", details={"month": counted})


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
    the booking's single field for it (performer, assistant, seller), the customer's CTV (collaborator) and the
    staff member who referred the customer (referrer)."""
    if not bookings:
        return {}
    ids = [b.id for b in bookings]
    rows = session.execute(select(BookingStaff).where(BookingStaff.booking_id.in_(ids))
                           .order_by(BookingStaff.share_bp.desc(), BookingStaff.created_at)).scalars().all()
    staff: dict[str, dict[str, list[tuple[str, int]]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        staff[r.booking_id][r.role].append((r.employee_id, r.share_bp))
    ctv, referrer = {}, {}
    for customer_id, collaborator_id, referrer_id in session.execute(
            select(Customer.id, Customer.collaborator_id, Customer.referrer_employee_id).where(
                Customer.id.in_({b.customer_id for b in bookings}),
                Customer.collaborator_id.is_not(None) | Customer.referrer_employee_id.is_not(None))).all():
        ctv[customer_id], referrer[customer_id] = collaborator_id, referrer_id
    out = {}
    for b in bookings:
        roles = {role: list(people) for role, people in staff.get(b.id, {}).items()}
        for role, employee_id in (("performer", b.employee_id), ("assistant", b.assistant_employee_id),
                                  ("seller", b.sales_employee_id), ("collaborator", ctv.get(b.customer_id)),
                                  ("referrer", referrer.get(b.customer_id))):
            if role not in roles and employee_id:
                roles[role] = [(employee_id, 10000)]
        out[b.id] = roles
    return out


def job_costs(session: Session, bookings: list[Booking]) -> dict[str, int]:
    """booking id -> what the service cost: materials used for it (less what was put back) and, for a plan line
    done in it, the lab work made for that line (the same costs the profit report puts on the work)."""
    if not bookings:
        return {}
    ids = {b.id for b in bookings}
    item_booking = dict(session.execute(select(TreatmentPlanItem.id, TreatmentPlanItem.booking_id).where(
        TreatmentPlanItem.booking_id.in_(ids))).all())
    cost: dict[str, int] = defaultdict(int)
    where = [StockMovement.booking_id.in_(ids)]
    if item_booking:
        where.append(StockMovement.plan_item_id.in_(list(item_booking)))
    for m in session.execute(select(StockMovement).where(
            or_(*where), StockMovement.kind.in_(("use", "return")))).scalars():
        booking_id = item_booking.get(m.plan_item_id) if m.plan_item_id else m.booking_id
        if booking_id in ids:
            cost[booking_id] += m.cost_vnd if m.quantity_milli < 0 else -m.cost_vnd
    if item_booking:
        for lab in session.execute(select(LabOrder).where(
                LabOrder.plan_item_id.in_(list(item_booking)), LabOrder.received_at.is_not(None),
                LabOrder.status != "cancelled")).scalars():
            cost[item_booking[lab.plan_item_id]] += lab.cost_vnd
    return {k: max(0, v) for k, v in cost.items()}


def _booking_lines(book: RateBook, b: Booking, roles: dict[str, list[tuple[str, int]]], revenue: int, cost: int,
                   day: date, group: str | None = None, probation: dict[str, date | None] | None = None,
                   titles: dict[str, str] | None = None) -> list[dict]:
    """Lines of one booking on its whole revenue: per role, per person, with their share. The base of each line is
    the revenue or the revenue less cost, as the rate says."""
    probation = probation or {}
    titles = titles or {}
    lines = []
    for role in COMMISSION_ROLES:
        people = roles.get(role) or []
        if not people:
            continue
        rates = [book.find(role, b.service_id, employee_id, day, group, status_on(probation.get(employee_id), day),
                           titles.get(employee_id)) for employee_id, _ in people]
        shares = [share for _, share in people]
        if len(set(rates)) == 1:  # one rate for everyone in the role: worked out once, then split
            base = rates[0].base_of(revenue, cost)
            parts, amounts = split(base, shares), split(rates[0].apply(base), shares)
        else:  # each person's own rate on their part of the amount
            parts, amounts = [], []
            for k, rate in enumerate(rates):
                base = rate.base_of(revenue, cost)
                part = split(base, shares)[k]
                parts.append(part)
                amounts.append(split(rate.apply(base), shares)[k] if rate.kind == "fixed" else rate.apply(part))
        for (employee_id, share), rate, amount, part in zip(people, rates, amounts, parts, strict=True):
            lines.append({"booking_id": b.id, "employee_id": employee_id, "role": role, "base_vnd": part,
                          "share_bp": share, "rule_scope": rate.scope, "kind": rate.kind, "rate_bp": rate.rate_bp,
                          "amount_vnd": rate.amount_vnd, "commission_vnd": amount, "refund_payment_id": None,
                          "basis": rate.base if rate.scope else None, "revenue_vnd": revenue, "cost_vnd": cost,
                          "paid_vnd": None, "_tiers": rate.tiers, "_branch_id": b.branch_id})
    return lines


def _scaled(lines: list[dict], numerator: int, denominator: int) -> list[dict]:
    """The lines for part of the base (numerator / denominator), each rounded to the đồng."""
    return [{**l, "base_vnd": _ratio(l["base_vnd"], numerator, denominator),
             "commission_vnd": _ratio(l["commission_vnd"], numerator, denominator)} for l in lines]


def _frozen(session: Session, organization_id: str, booking_ids, month: str) -> dict[str, dict]:
    """What closed months before ``month`` say about some bookings, for money given back now: who earned each role
    (the CTV or the staff may have been changed since), what a tiered rate gave them, and whether the service was
    already earned in full when done ("charged", before the spa moved to commission on payment)."""
    ids = set(booking_ids)
    if not ids:
        return {}
    out: dict[str, dict] = {}
    for period_month, l in session.execute(select(CommissionPeriod.month, CommissionLine).join(
            CommissionPeriod, CommissionPeriod.id == CommissionLine.period_id).where(
            CommissionPeriod.organization_id == organization_id, CommissionPeriod.month < month,
            CommissionLine.booking_id.in_(ids)).order_by(CommissionPeriod.month)).all():
        row = out.setdefault(l.booking_id, {"people": {}, "months": {}, "tiers": {}, "charged": False})
        if l.base_vnd > 0:  # the last month that paid the role says who holds it
            if row["months"].get(l.role) != period_month:
                row["months"][l.role], row["people"][l.role] = period_month, []
            row["people"][l.role].append((l.employee_id, l.share_bp))
            row["charged"] = row["charged"] or l.paid_vnd is None
        if l.kind == "tiered":
            earned, base = row["tiers"].get((l.employee_id, l.role), (0, 0))
            row["tiers"][(l.employee_id, l.role)] = (earned + l.commission_vnd, base + l.base_vnd)
    return out


def _finish(lines: list[dict], branch_id: str | None = None) -> list[dict]:
    """Tiered rates get the percent of the tier each person's total base reaches (their lines in the whole spa
    for the month), on each of their lines; then only the branch's lines are kept, without the working keys."""
    totals: dict[tuple, int] = defaultdict(int)
    for l in lines:
        if l["kind"] == "tiered" and l["base_vnd"] > 0:  # money given back does not lower the tier of this month's work
            totals[(l["employee_id"], l["role"], l.get("_month"))] += l["base_vnd"]
    out = []
    for l in lines:
        tiers, line_branch = l.pop("_tiers", ()), l.pop("_branch_id", None)
        (earned, base), month = l.pop("_earned", None) or (0, 0), l.pop("_month", None)
        if l["kind"] == "tiered":
            if l["base_vnd"] < 0 and base > 0:  # taken back at the rate it was paid
                l["rate_bp"] = _ratio(10000, earned, base)
                l["commission_vnd"] = _ratio(l["base_vnd"], earned, base)
            else:
                total = totals[(l["employee_id"], l["role"], month)]
                if l["base_vnd"] < 0 and total == 0 and tiers:
                    total = tiers[0][0]  # that month was never closed: the first tier
                l["rate_bp"] = Rate(None, tiers=tiers).tier_bp(total)
                l["commission_vnd"] = _ratio(l["base_vnd"], l["rate_bp"], 10000)
        if branch_id is None or line_branch == branch_id:
            out.append(l)
    return out


class _Facts:
    """What the lines of some bookings need: rates, who took part, costs, commission groups, probation, time zones."""

    def __init__(self, session: Session, organization_id: str, bookings: list[Booking],
                 frozen: dict[str, dict] | None = None) -> None:
        self.book = RateBook(session.execute(
            select(CommissionRule).where(CommissionRule.organization_id == organization_id)).scalars().all())
        self.people = earners(session, bookings)
        self.costs = job_costs(session, bookings)
        services = {b.service_id for b in bookings}
        self.groups = dict(session.execute(select(Service.id, Service.commission_group).where(
            Service.id.in_(services))).all()) if services else {}
        employees = {e for roles in self.people.values() for people in roles.values() for e, _ in people}
        employees |= {e for f in (frozen or {}).values() for people in f["people"].values() for e, _ in people}
        staff = session.execute(select(Employee.id, Employee.probation_until, Employee.department).where(
            Employee.id.in_(employees))).all() if employees else []
        self.probation = {e_id: until for e_id, until, _ in staff}
        self.titles = {e_id: dept for e_id, _, dept in staff}
        self.zones = {br.id: timeutil.zone(br.timezone) for br in session.execute(
            select(Branch).where(Branch.organization_id == organization_id)).scalars()}

    def day(self, b: Booking) -> date:
        return b.start_at.astimezone(self.zones.get(b.branch_id) or timeutil.zone("Asia/Ho_Chi_Minh")).date()

    def lines(self, b: Booking, revenue: int, frozen: dict | None = None) -> list[dict]:
        """``frozen``: for money given back, what the closed month says (see ``_frozen``)."""
        people = frozen["people"] if frozen and frozen["people"] else self.people.get(b.id, {})
        lines = _booking_lines(self.book, b, people, revenue, self.costs.get(b.id, 0), self.day(b),
                               self.groups.get(b.service_id), self.probation, self.titles)
        if frozen:
            for l in lines:
                l["_earned"] = frozen["tiers"].get((l["employee_id"], l["role"]))
        return lines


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


def _charged(b: Booking) -> int:
    return b.charged_vnd if b.charged_vnd is not None else b.price_vnd


def _accrued(session: Session, facts: _Facts, bookings: list[Booking], before=None) -> list[dict]:
    """Lines on the amount charged, less refunds tied to the booking (given back before ``before``)."""
    refunded: dict[str, int] = defaultdict(int)
    for r in _refunds(session, [b.id for b in bookings], before=before):
        refunded[r.booking_id] += r.amount_vnd
    lines = []
    for b in bookings:
        revenue = _charged(b)
        full = facts.lines(b, revenue)
        net = max(0, revenue - refunded.get(b.id, 0))
        lines.extend(full if net == revenue else _scaled(full, net, revenue))
    return lines


def _live_lines(session: Session, organization_id: str, bookings: list[Booking]) -> list[dict]:
    """The commission each booking earns once paid in full, at the current rates (the profit report's cost of the
    work); refunds tied to a booking lower it. A tier is reached with the person's work of the calendar month in the
    whole spa, whatever days or branch are looked at."""
    facts = _Facts(session, organization_id, bookings)
    lines = _accrued(session, facts, bookings)
    if any(l["kind"] == "tiered" for l in lines):
        wanted = {b.id for b in bookings}
        months = {facts.day(b).strftime("%Y-%m") for b in bookings}
        first, last = parse_month(min(months))[0], parse_month(max(months))[1]
        start, end = timeutil.range_bounds(first - timedelta(days=1), last + timedelta(days=1), "Asia/Ho_Chi_Minh")
        everything = {b.id: b for b in (*_org_month(session, organization_id, start, end), *bookings)}
        facts = _Facts(session, organization_id, list(everything.values()))
        month_of_booking = {b.id: facts.day(b).strftime("%Y-%m") for b in everything.values()}
        lines = [{**l, "_month": month_of_booking[l["booking_id"]]}
                 for l in _accrued(session, facts, list(everything.values()))]
        return [l for l in _finish(lines) if l["booking_id"] in wanted]
    return _finish(lines)


def _org_month(session: Session, organization_id: str, start, end) -> list[Booking]:
    return session.execute(select(Booking).where(
        Booking.organization_id == organization_id, Booking.status == "completed", Booking.start_at >= start,
        Booking.start_at < end).order_by(Booking.start_at)).scalars().all()


def _charged_lines(session: Session, organization_id: str, branch: Branch, start, end, month: str) -> list[dict]:
    """Commission when the service is done: services of the month on the amount charged, less refunds tied to
    them; money given back this month for a service of an earlier month makes negative lines."""
    bookings = _org_month(session, organization_id, start, end)
    lines = _accrued(session, _Facts(session, organization_id, bookings), bookings, before=end)
    lines.extend(_adjustments(session, organization_id, start, end, month))
    return _finish(lines, branch.id)


def _adjustments(session: Session, organization_id: str, start, end, month: str) -> list[dict]:
    """Money given back this month for a service of an earlier month: negative lines for its earners."""
    refunds = session.execute(select(Payment, Booking).join(Booking, Booking.id == Payment.booking_id).where(
        Payment.organization_id == organization_id, Payment.kind == "refund", Payment.voided_at.is_(None),
        Payment.received_at >= start, Payment.received_at < end, Booking.start_at < start,
        Booking.status == "completed")).all()
    if not refunds:
        return []
    frozen = _frozen(session, organization_id, {b.id for _, b in refunds}, month)
    facts = _Facts(session, organization_id, [b for _, b in refunds], frozen)
    lines = []
    for payment, b in refunds:
        revenue = _charged(b)
        if revenue <= 0:
            continue
        given = min(payment.amount_vnd, revenue)
        for line in _scaled(facts.lines(b, revenue, frozen.get(b.id)), given, revenue):
            lines.append({**line, "base_vnd": -line["base_vnd"], "commission_vnd": -line["commission_vnd"],
                          "refund_payment_id": payment.id})
    return lines


DEAD = ("cancelled", "no_show", "expired")
DEAD_EVENTS = ("cancelled", "no_show", "hold_expired")


def _ended(when: dict[str, datetime | None], key: str, at) -> bool:
    """Ended before ``at`` (always, when nobody wrote down the moment)."""
    return key in when and (when[key] is None or when[key] < at)


class _Ledger:
    """The work done for some customers and the money they paid, to tell how much of each service is paid at a
    time (commission on payment: trả bao nhiêu trích bấy nhiêu). A customer owes the spa, not a branch.

    Money paid for a booking goes to it, money paid on a plan to its lines done (oldest first); money paid for
    work not done yet waits for it. Money not tied to anything, and what is left over, pays the oldest work not
    paid yet. Money given back comes off the service it was given back for, then off money not used, then off the
    newest work. Each customer's money pays only that customer's work."""

    def __init__(self, session: Session, organization_id: str, customer_ids: set[str], until) -> None:
        self.debts: list[tuple] = []     # (done at, key, amount, booking id, plan id, customer id), oldest first
        self.payments: list[tuple] = []  # (received at, +1 / -1, amount, booking id, plan id, customer id)
        # Bookings that did not happen and plans completed or cancelled, with when: from then on (not before, or a
        # closed month would look as if it had already counted it) their money is the customer's credit.
        self.dead: dict[str, datetime | None] = {}
        self.finished: dict[str, datetime | None] = {}
        self.revenue: dict[str, int] = {}
        if not customer_ids:
            return
        ids = list(customer_ids)
        items = session.execute(select(TreatmentPlanItem, TreatmentPlan.status, TreatmentPlan.customer_id, TreatmentPlan.closed_at).join(
            TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
            TreatmentPlan.organization_id == organization_id, TreatmentPlan.customer_id.in_(ids))).all()
        linked = {item.booking_id for item, _, _, _ in items if item.booking_id}
        for item, plan_status, customer_id, closed_at in items:
            if plan_status in ("completed", "cancelled"):
                self.finished[item.plan_id] = closed_at
            if item.status == "done" and item.done_at is not None and item.done_at < until:
                self.debts.append((item.done_at, f"i:{item.id}", item.amount_vnd, item.booking_id, item.plan_id,
                                   customer_id))
        for b in session.execute(select(Booking).where(
                Booking.organization_id == organization_id, Booking.customer_id.in_(ids),
                Booking.status == "completed", Booking.start_at < until)).scalars():
            if b.id not in linked:
                self.debts.append((b.start_at, f"b:{b.id}", _charged(b), b.id, None, b.customer_id))
        self.debts.sort(key=lambda d: (d[0], d[1]))
        self.revenue = {d[3]: d[2] for d in self.debts if d[3]}
        for p in session.execute(select(Payment).where(
                Payment.organization_id == organization_id, Payment.customer_id.in_(ids),
                Payment.voided_at.is_(None), Payment.received_at < until)).scalars():
            self.payments.append((p.received_at, 1 if p.kind == "payment" else -1, p.amount_vnd, p.booking_id,
                                  p.plan_id, p.customer_id))
        tied = {p[3] for p in self.payments if p[3]}
        if tied:
            self.dead = dict.fromkeys(session.execute(select(Booking.id).where(
                Booking.id.in_(tied), Booking.status.in_(DEAD))).scalars())
            for booking_id, at in session.execute(select(BookingEvent.booking_id, BookingEvent.created_at).where(
                    BookingEvent.booking_id.in_(list(self.dead)), BookingEvent.event_type.in_(DEAD_EVENTS))
                    .order_by(BookingEvent.created_at)).all():
                self.dead[booking_id] = at

    def paid(self, at) -> dict[str, int]:
        """booking id -> what has been paid toward that service by ``at`` (work done and money received before)."""
        out: dict[str, int] = {}
        for customer_id in {d[5] for d in self.debts}:
            out.update(self._paid_by(customer_id, at))
        return out

    def _paid_by(self, customer_id: str, at) -> dict[str, int]:
        """One customer's money spread over that customer's work (never another customer's)."""
        debts = [d for d in self.debts if d[5] == customer_id and d[0] < at]
        order = [d[1] for d in debts]
        remaining = {d[1]: d[2] for d in debts}
        paid = dict.fromkeys(remaining, 0)
        by_booking = {d[3]: d[1] for d in debts if d[3]}
        by_plan: dict[str, list[str]] = defaultdict(list)
        for d in debts:
            if d[4]:
                by_plan[d[4]].append(d[1])

        def give(key: str, money: int) -> int:
            take = max(0, min(money, remaining[key]))
            paid[key] += take
            remaining[key] -= take
            return take

        def cut(key: str, money: int) -> int:
            take = max(0, min(money, paid[key]))
            paid[key] -= take
            remaining[key] += take
            return take

        net_booking: dict[str, int] = defaultdict(int)
        net_plan: dict[str, int] = defaultdict(int)
        credit = 0
        for received_at, sign, amount, booking_id, plan_id, payer in self.payments:
            if received_at >= at or payer != customer_id:
                continue
            if booking_id:
                net_booking[booking_id] += sign * amount
            elif plan_id:
                net_plan[plan_id] += sign * amount
            else:
                credit += sign * amount
        given_back: list[tuple[list[str], int]] = []  # (the work it comes off first, amount)
        for booking_id, net in net_booking.items():
            key = by_booking.get(booking_id)
            if net < 0:
                given_back.append(([key] if key else [], -net))
            elif key is not None:
                credit += net - give(key, net)
            elif _ended(self.dead, booking_id, at):
                credit += net
            # otherwise the booking is not done yet: its money waits for it
        for plan_id, net in net_plan.items():
            keys = by_plan.get(plan_id, [])
            if net < 0:
                given_back.append((list(reversed(keys)), -net))
                continue
            for key in keys:
                net -= give(key, net)
            if _ended(self.finished, plan_id, at):
                credit += net
        if credit < 0:
            given_back.append(([], -credit))
            credit = 0
        for key in order:  # free money pays the oldest work first
            if credit <= 0:
                break
            credit -= give(key, credit)
        for first, amount in given_back:
            for key in first:
                amount -= cut(key, amount)
            unused = min(amount, credit)
            credit, amount = credit - unused, amount - unused
            for key in reversed(order):
                if amount <= 0:
                    break
                amount -= cut(key, amount)
        for key in order:  # money left over fills what was given back from other work
            if credit <= 0:
                break
            credit -= give(key, credit)
        return {d[3]: paid[d[1]] for d in debts if d[3]}


def _paid_lines(session: Session, organization_id: str, branch: Branch, start, end, month: str) -> list[dict]:
    """Commission on payment: for each service, its commission times the part of its revenue paid in the month
    (paid by the month's end less paid by its start). A service done this month and not paid yet is shown with
    nothing earned; money given back makes negative lines."""
    customers = set(session.execute(select(Payment.customer_id).where(
        Payment.organization_id == organization_id, Payment.voided_at.is_(None), Payment.received_at >= start,
        Payment.received_at < end)).scalars())
    done = _org_month(session, organization_id, start, end)
    customers |= {b.customer_id for b in done}
    customers |= set(session.execute(select(TreatmentPlan.customer_id).join(
        TreatmentPlanItem, TreatmentPlanItem.plan_id == TreatmentPlan.id).where(
        TreatmentPlan.organization_id == organization_id, TreatmentPlanItem.status == "done",
        TreatmentPlanItem.done_at >= start, TreatmentPlanItem.done_at < end)).scalars())
    # Money that became free this month (a booking called off, a plan ended) may pay older work.
    customers |= set(session.execute(select(Payment.customer_id).join(BookingEvent, BookingEvent.booking_id == Payment.booking_id)
                                     .where(Payment.organization_id == organization_id, Payment.voided_at.is_(None),
                                            BookingEvent.event_type.in_(DEAD_EVENTS), BookingEvent.created_at >= start,
                                            BookingEvent.created_at < end)).scalars())
    customers |= set(session.execute(select(TreatmentPlan.customer_id).where(
        TreatmentPlan.organization_id == organization_id, TreatmentPlan.closed_at >= start,
        TreatmentPlan.closed_at < end)).scalars())
    ledger = _Ledger(session, organization_id, customers, end)
    before, after = ledger.paid(start), ledger.paid(end)
    moved = {bid for bid, amount in after.items() if amount != before.get(bid, 0)}
    jobs = {b.id: b for b in done}
    missing = moved - set(jobs)
    if missing:
        jobs.update({b.id: b for b in session.execute(select(Booking).where(Booking.id.in_(missing))).scalars()})
    bookings = sorted(jobs.values(), key=lambda b: (b.start_at, b.id))
    frozen = _frozen(session, organization_id, moved, month)
    facts = _Facts(session, organization_id, bookings, frozen)
    lines = []
    for b in bookings:
        revenue = ledger.revenue.get(b.id, _charged(b))
        first, last = before.get(b.id, 0), after.get(b.id, 0)
        earlier = frozen.get(b.id)
        if earlier and earlier["charged"] and last >= first:
            continue  # a month closed on "charged" already paid this service in full
        for line in facts.lines(b, revenue, earlier if last < first else None):
            line["base_vnd"] = _ratio(line["base_vnd"], last, revenue) - _ratio(line["base_vnd"], first, revenue)
            line["commission_vnd"] = (_ratio(line["commission_vnd"], last, revenue)
                                      - _ratio(line["commission_vnd"], first, revenue))
            line["paid_vnd"] = last - first
            lines.append(line)
    return _finish(lines, branch.id)


def _month_lines(session: Session, organization_id: str, branch: Branch, month: str) -> list[dict]:
    first, last = parse_month(month)
    start, end = timeutil.range_bounds(first, last, branch.timezone)
    if session.get(Organization, organization_id).commission_basis == "charged":
        return _charged_lines(session, organization_id, branch, start, end, month)
    return _paid_lines(session, organization_id, branch, start, end, month)


def _period(session: Session, branch_id: str, month: str) -> CommissionPeriod | None:
    return session.execute(select(CommissionPeriod).where(
        CommissionPeriod.branch_id == branch_id, CommissionPeriod.month == month)).scalar_one_or_none()


def statement(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
              employee_id: str | None = None) -> dict:
    """A month's commission for a branch: per employee totals and every line behind them.

    Who has "commissions.view_all" sees everyone; other staff see only their own lines.
    """
    everyone = sees_everyone(session, ctx)
    if not everyone:
        reach = permissions.people(session, ctx, "commissions")
        if employee_id and employee_id != ctx.employee_id and permissions.has(session, ctx, "commissions.view_all") \
                and employee_id in (reach.employee_ids or ()):
            pass  # a leader looks at one member of the team
        else:
            permissions.require(session, ctx, "commissions.own")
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
                  "refund_payment_id": l.refund_payment_id, "basis": l.basis, "revenue_vnd": l.revenue_vnd,
                  "cost_vnd": l.cost_vnd, "paid_vnd": l.paid_vnd}
                 for l in session.execute(select(CommissionLine).where(CommissionLine.period_id == period.id)).scalars()]
    else:
        _, unresolved = _month_bookings(session, branch, month)
        lines = _month_lines(session, ctx.organization_id, branch, month)
    all_lines = lines
    if employee_id is not None:
        lines = [l for l in lines if l["employee_id"] == employee_id]
    adjustments = session.execute(select(CommissionAdjustment).where(
        CommissionAdjustment.branch_id == branch_id, CommissionAdjustment.month == month)
        .order_by(CommissionAdjustment.created_at)).scalars().all()
    payouts = session.execute(select(CommissionPayout).where(
        CommissionPayout.period_id == period.id).order_by(CommissionPayout.created_at)).scalars().all() \
        if period is not None else []
    if employee_id is not None:
        adjustments = [a for a in adjustments if a.employee_id == employee_id]
        payouts = [p for p in payouts if p.employee_id == employee_id]

    booking_ids = {l["booking_id"] for l in lines}
    details = {}
    if booking_ids:
        found = session.execute(select(Booking, Service.name).join(Service, Service.id == Booking.service_id)
                                .where(Booking.id.in_(booking_ids))).all()
        customer_names = customers.names(session, ctx, [b.customer_id for b, _ in found])
        for b, service_name in found:
            details[b.id] = {"start_at": b.start_at, "service_id": b.service_id, "service_name": service_name,
                             "customer_name": customer_names.get(b.customer_id), "price_vnd": b.price_vnd}
    # Who else took part in each service, with their part and commission: for whoever sees everyone's.
    shown = all_lines if everyone else lines
    people_ids = {l["employee_id"] for l in shown} | {a.employee_id for a in adjustments} | \
        {p.employee_id for p in payouts}
    names = {e.id: e for e in session.execute(select(Employee).where(
        Employee.id.in_(people_ids))).scalars()} if people_ids else {}
    participants: dict[str, dict[tuple[str, str], dict]] = defaultdict(dict)
    if everyone:
        for l in all_lines:
            if l["booking_id"] not in booking_ids:
                continue
            e = names.get(l["employee_id"])
            p = participants[l["booking_id"]].setdefault((l["employee_id"], l["role"]), {
                "employee_id": l["employee_id"], "full_name": e.full_name if e else "?", "code": e.code if e else None,
                "role": l["role"], "role_label": ROLE_LABELS[l["role"]],
                "share_pct": (l.get("share_bp") or 10000) / 100, "commission_vnd": 0,
                "percent": l["rate_bp"] / 100 if l["rate_bp"] is not None else None, "kind": l["kind"],
                "amount_vnd": l["amount_vnd"]})
            p["commission_vnd"] += l["commission_vnd"]

    totals: dict[str, dict] = defaultdict(lambda: {**{f"{r}_vnd": 0 for r in COMMISSION_ROLES},
                                                   "services": 0, "assisted": 0, "sold": 0, "referred": 0,
                                                   "collaborated": 0, "adjustments_vnd": 0, "manual_vnd": 0,
                                                   "base_vnd": 0, "missing_rate": 0, "paid_vnd": 0})
    counts = {"performer": "services", "assistant": "assisted", "seller": "sold", "referrer": "referred",
              "collaborator": "collaborated"}
    first, last = parse_month(month)
    month_start, month_end = timeutil.range_bounds(first, last, branch.timezone)
    out_lines = []
    for line in lines:
        detail = details.get(line["booking_id"], {})
        employee = names.get(line["employee_id"])
        row = totals[line["employee_id"]]
        row[f"{line['role']}_vnd"] += line["commission_vnd"]
        # From a service of an earlier month: paid (or given back) this month. Counted with its own month.
        earlier = bool(line.get("refund_payment_id")) or bool(detail.get("start_at") and detail["start_at"] < month_start)
        if earlier:
            row["adjustments_vnd"] += line["commission_vnd"]
        else:
            row[counts[line["role"]]] += 1
            row["missing_rate"] += line["rule_scope"] is None
        row["base_vnd"] += line["base_vnd"]
        out_lines.append({**line, **detail, "employee_name": employee.full_name if employee else "?",
                          "employee_code": employee.code if employee else None,
                          "role_label": ROLE_LABELS[line["role"]], "earlier": earlier,
                          "share_pct": (line.get("share_bp") or 10000) / 100,
                          "basis_label": BASE_LABELS.get(line.get("basis")) if line.get("basis") else None,
                          "kind_label": KIND_LABELS.get(line["kind"]) if line["kind"] else None,
                          "percent": line["rate_bp"] / 100 if line["rate_bp"] is not None else None,
                          "participants": sorted(participants.get(line["booking_id"], {}).values(),
                                                 key=lambda p: (COMMISSION_ROLES.index(p["role"]), p["full_name"]))})
    out_lines.sort(key=lambda l: (l.get("start_at") or datetime.min, l["role"]))
    users = {u.id: u.full_name for u in session.execute(select(User).where(User.id.in_(
        {a.created_by_user_id for a in adjustments} | {p.paid_by_user_id for p in payouts}
        | {p.voided_by_user_id for p in payouts} - {None}))).scalars()} if adjustments or payouts else {}
    out_adjustments = []
    for a in adjustments:
        totals[a.employee_id]["manual_vnd"] += a.amount_vnd
        e = names.get(a.employee_id)
        out_adjustments.append({"id": a.id, "employee_id": a.employee_id, "full_name": e.full_name if e else "?",
                                "code": e.code if e else None, "role": a.role,
                                "role_label": ROLE_LABELS.get(a.role) if a.role else None,
                                "amount_vnd": a.amount_vnd, "reason": a.reason, "created_at": a.created_at,
                                "created_by": users.get(a.created_by_user_id)})
    out_payouts = []
    for p in payouts:
        if p.voided_at is None:
            totals[p.employee_id]["paid_vnd"] += p.amount_vnd
        e = names.get(p.employee_id)
        out_payouts.append({"id": p.id, "employee_id": p.employee_id, "full_name": e.full_name if e else "?",
                            "code": e.code if e else None, "amount_vnd": p.amount_vnd, "method": p.method,
                            "method_label": PAYOUT_METHOD_LABELS[p.method], "paid_on": p.paid_on,
                            "reference": p.reference, "note": p.note, "created_at": p.created_at,
                            "paid_by": users.get(p.paid_by_user_id), "voided_at": p.voided_at,
                            "voided_by": users.get(p.voided_by_user_id), "void_reason": p.void_reason})
    employees = []
    for emp_id, row in totals.items():
        employee = names.get(emp_id)
        total = sum(row[f"{r}_vnd"] for r in COMMISSION_ROLES) + row["manual_vnd"]
        state = _employee_state(period, total, row["paid_vnd"])
        employees.append({"employee_id": emp_id, "full_name": employee.full_name if employee else "?",
                          "department": employee.department if employee else None,
                          "code": employee.code if employee else None,
                          **row, "total_vnd": total, "remaining_vnd": total - row["paid_vnd"],
                          "state": state, "state_label": PERIOD_STATUS_LABELS[state]})
    employees.sort(key=lambda r: (-r["total_vnd"], r["full_name"]))

    closer = session.get(User, period.closed_by_user_id) if period and period.closed_by_user_id else None
    approver = session.get(User, period.approved_by_user_id) if period and period.approved_by_user_id else None
    basis = session.get(Organization, ctx.organization_id).commission_basis
    lines_total = sum(l["commission_vnd"] for l in lines)
    manual_total = sum(a.amount_vnd for a in adjustments)
    total = sum(r["total_vnd"] for r in employees)
    approval = period.status if period else None
    return {
        "branch_id": branch_id,
        "month": month,
        "status": "closed" if period else "open",
        # Chốt (closed, waiting for approval) -> Đã duyệt; each person's payouts -> Đã thanh toán.
        "approval": approval,
        "state": approval or "open",
        "state_label": PERIOD_STATUS_LABELS[approval or "open"],
        "closed_at": period.closed_at if period else None,
        "closed_by": closer.full_name if closer else None,
        "closed_by_user_id": period.closed_by_user_id if period else None,
        "approved_at": period.approved_at if period else None,
        "approved_by": approver.full_name if approver else None,
        "approval_note": period.approval_note if period else None,
        "month_over": timeutil.now() >= month_end,
        "unresolved_bookings": unresolved,
        "total_vnd": total,
        "paid_vnd": sum(r["paid_vnd"] for r in employees),
        "employees": employees,
        "lines": out_lines,
        "adjustments": out_adjustments,
        "payouts": out_payouts,
        # Every đồng of the total is in a line or an adjustment, and every line in someone's total.
        "reconcile": {"lines_vnd": lines_total, "adjustments_vnd": manual_total, "employees_vnd": total,
                      "ok": lines_total + manual_total == total},
        "role_labels": ROLE_LABELS,
        "basis": basis,
        "basis_label": BASIS_LABELS[basis],
        "status_labels": STATUS_LABELS,
        "state_labels": PERIOD_STATUS_LABELS,
    }


def _employee_state(period: CommissionPeriod | None, total: int, paid: int) -> str:
    if period is None:
        return "open"
    if period.status == "pending":
        return "pending"
    if total > 0 and paid >= total:
        return "paid"
    return "partly_paid" if paid > 0 else "approved"


def close_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> dict:
    ctx = permissions.require(session, ctx, "commissions.close")
    branch = load_branch(session, ctx, branch_id)
    first, last = parse_month(month)
    _, month_end = timeutil.range_bounds(first, last, branch.timezone)
    if timeutil.now() < month_end:
        raise Conflict("The month is not over yet", code="month_not_over")
    if _period(session, branch_id, month) is not None:
        raise Conflict("This month is already closed", code="commission_month_closed", details={"month": month})
    _, unresolved = _month_bookings(session, branch, month)
    if unresolved:
        raise Conflict("Some bookings in this month are still open: mark them completed, no-show or cancelled first",
                       code="month_has_open_bookings", details={"count": unresolved})
    lines = _month_lines(session, ctx.organization_id, branch, month)
    manual = session.execute(select(CommissionAdjustment.amount_vnd).where(
        CommissionAdjustment.branch_id == branch_id, CommissionAdjustment.month == month)).scalars().all()
    # Closed by the accountant (xác nhận): waits for the approval of the chief accountant, a manager or the owner.
    period = CommissionPeriod(organization_id=ctx.organization_id, branch_id=branch_id, month=month,
                              total_vnd=sum(l["commission_vnd"] for l in lines) + sum(manual), line_count=len(lines),
                              closed_by_user_id=ctx.user_id, closed_at=timeutil.now(), status="pending")
    session.add(period)
    session.flush()
    session.add_all(CommissionLine(organization_id=ctx.organization_id, period_id=period.id, **line) for line in lines)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def reopen_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str, reason: str | None = None) -> dict:
    """Unfreeze a month (e.g. a mistake found after closing), saying why (permission "commissions.reopen": by
    default the owner and the chief accountant); it is recalculated live. Not once some of it is paid (cancel the
    payouts first) or its payroll is closed."""
    ctx = permissions.require(session, ctx, "commissions.reopen")
    load_branch(session, ctx, branch_id)
    parse_month(month)
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say why the month is reopened", code="reopen_reason_required")
    period = _period(session, branch_id, month)
    if period is None:
        raise Conflict("This month is not closed", code="commission_month_open")
    _unfreeze(session, ctx, period, f"Mở lại hoa hồng tháng {month}", reason)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def _unfreeze(session: Session, ctx: TenantContext, period: CommissionPeriod, label: str, reason: str) -> None:
    """Back to a live month (reopened, or sent back by the approver), logged with the reason."""
    from spa.models import PayrollPeriod  # noqa: PLC0415
    from spa.services import audit  # noqa: PLC0415

    if session.execute(select(CommissionPayout.id).where(CommissionPayout.period_id == period.id,
                                                         CommissionPayout.voided_at.is_(None))).first():
        raise Conflict("Some of this month's commission is paid: cancel those payouts first", code="commission_paid")
    if session.execute(select(PayrollPeriod.id).where(PayrollPeriod.branch_id == period.branch_id,
                                                      PayrollPeriod.month == period.month)).first():
        raise Conflict("This month's payroll is closed with this commission: reopen the payroll first",
                       code="payroll_month_closed")
    audit.note(session, ctx.organization_id, entity_type="commission_month", entity_id=period.id, label=label,
               branch_id=period.branch_id, changes={"reason": [None, reason]})
    session.execute(delete(CommissionPayout).where(CommissionPayout.period_id == period.id))
    session.execute(delete(CommissionLine).where(CommissionLine.period_id == period.id))
    session.delete(period)
    session.flush()


# --------------------------------------------------------------------------- approval, payment, adjustments

def _closed(session: Session, ctx: TenantContext, branch_id: str, month: str) -> CommissionPeriod:
    load_branch(session, ctx, branch_id)
    parse_month(month)
    period = _period(session, branch_id, month)
    if period is None:
        raise Conflict("This month is not closed yet", code="commission_month_open", details={"month": month})
    return period


def approve_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
                  note: str | None = None) -> dict:
    """Duyệt the month the accountant closed (chốt): permission "commissions.approve" (chief accountant, manager,
    owner). Not by whoever closed it, except the owner. Once approved, it can be paid."""
    ctx = permissions.require(session, ctx, "commissions.approve")
    period = _closed(session, ctx, branch_id, month)
    if period.status != "pending":
        raise Conflict("This month is already approved", code="commission_already_approved")
    if period.closed_by_user_id == ctx.user_id and ctx.role != "owner":
        raise Forbidden("The month is approved by someone other than who closed it", code="self_approval")
    period.status = "approved"
    period.approved_by_user_id = ctx.user_id
    period.approved_at = timeutil.now()
    period.approval_note = (note or "").strip()[:500] or None
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def return_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str, reason: str | None) -> dict:
    """The approver sends a closed month back to be checked again (it is live again), saying why."""
    ctx = permissions.require(session, ctx, "commissions.reject")
    period = _closed(session, ctx, branch_id, month)
    if period.status != "pending":
        raise Conflict("An approved month is reopened by the owner or the chief accountant",
                       code="commission_already_approved")
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say what is to be checked again", code="return_reason_required")
    _unfreeze(session, ctx, period, f"Trả lại hoa hồng tháng {month} để kiểm tra lại", reason)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def _owed(session: Session, period: CommissionPeriod, employee_id: str) -> tuple[int, int]:
    """(commission of the closed month, already paid) for one person."""
    lines = sum(session.execute(select(CommissionLine.commission_vnd).where(
        CommissionLine.period_id == period.id, CommissionLine.employee_id == employee_id)).scalars().all())
    manual = sum(session.execute(select(CommissionAdjustment.amount_vnd).where(
        CommissionAdjustment.branch_id == period.branch_id, CommissionAdjustment.month == period.month,
        CommissionAdjustment.employee_id == employee_id)).scalars().all())
    paid = sum(session.execute(select(CommissionPayout.amount_vnd).where(
        CommissionPayout.period_id == period.id, CommissionPayout.employee_id == employee_id,
        CommissionPayout.voided_at.is_(None))).scalars().all())
    return lines + manual, paid


def record_payout(session: Session, ctx: TenantContext, *, branch_id: str, month: str, employee_id: str,
                  amount_vnd: int, method: str, paid_on: date | None = None, reference: str | None = None,
                  note: str | None = None) -> dict:
    """Pay (part of) someone's commission of an approved month: permission "commissions.pay".

    - ``salary``: paid with the month's payslip (its commission is in the payslip): once that payroll is closed.
    - ``cash`` / ``bank_transfer``: paid apart; while the month's payroll is open it is put on the payroll as an
      advance, so that the payslip, which carries the whole commission, does not pay it twice.
    - Someone whose payslip is made at another branch does not find this branch's commission on it: they are paid
      apart, and nothing is taken off a payslip."""
    from spa.models import PayrollAdjustment, PayrollPeriod, PayrollSlip  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "commissions.pay")
    period = _closed(session, ctx, branch_id, month)
    if period.status != "approved":
        raise Conflict("The month's commission is paid once it is approved", code="commission_not_approved")
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found", code="employee_not_found")
    if method not in PAYOUT_METHOD_LABELS:
        raise InvalidRequest("Unknown way of paying", code="invalid_payout_method")
    total, paid = _owed(session, period, employee.id)
    if not isinstance(amount_vnd, int) or amount_vnd <= 0:
        raise InvalidRequest("The amount is above zero", code="invalid_amount")
    if amount_vnd > total - paid:
        raise InvalidRequest("More than what is left to pay", code="payout_exceeds_remaining",
                             details={"remaining_vnd": max(0, total - paid)})
    branch = session.get(Branch, branch_id)
    today = timeutil.local_today(branch.timezone)
    paid_on = paid_on or today
    if paid_on > today:
        raise InvalidRequest("A payment is recorded once it is made", code="paid_on_in_future")
    payroll_id = session.execute(select(PayrollPeriod.id).where(
        PayrollPeriod.branch_id == branch_id, PayrollPeriod.month == month)).scalar_one_or_none()
    payroll_closed = payroll_id is not None
    on_payslip = employee.branch_id == branch_id if payroll_id is None else session.execute(select(PayrollSlip.id).where(
        PayrollSlip.period_id == payroll_id, PayrollSlip.employee_id == employee.id)).first() is not None
    if not on_payslip:
        if method == "salary":
            raise Conflict("Phiếu lương của người này không có khoản hoa hồng này (làm ở chi nhánh khác): "
                           "chi tiền mặt hoặc chuyển khoản", code="commission_not_on_payslip")
        payroll_closed = False
    if method == "salary" and not payroll_closed:
        raise Conflict("Paid with the payslip once the month's payroll is closed", code="payroll_not_closed")
    if method != "salary" and payroll_closed:
        raise Conflict("The closed payroll already paid this commission with the payslip: record it as paid "
                       "with the salary", code="payroll_month_closed")
    payout = CommissionPayout(organization_id=ctx.organization_id, branch_id=branch_id, period_id=period.id,
                              month=month, employee_id=employee.id, amount_vnd=amount_vnd, method=method,
                              paid_on=paid_on, reference=(reference or "").strip()[:100] or None,
                              note=(note or "").strip()[:500] or None, paid_by_user_id=ctx.user_id,
                              created_at=timeutil.now())
    if method != "salary" and on_payslip:
        advance = PayrollAdjustment(organization_id=ctx.organization_id, branch_id=branch_id,
                                    employee_id=employee.id, month=month, kind="advance", amount_vnd=amount_vnd,
                                    note=f"Đã chi hoa hồng tháng {month} ({PAYOUT_METHOD_LABELS[method].lower()})",
                                    created_by_user_id=ctx.user_id)
        session.add(advance)
        session.flush()
        payout.payroll_adjustment_id = advance.id
    session.add(payout)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month, employee_id=None)


def void_payout(session: Session, ctx: TenantContext, payout_id: str, reason: str | None) -> dict:
    """Cancel a payout recorded by mistake, saying why (it stays in the history)."""
    from spa.models import PayrollAdjustment, PayrollPeriod  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "commissions.pay")
    payout = session.get(CommissionPayout, payout_id)
    if payout is None or payout.organization_id != ctx.organization_id:
        raise NotFound("Payout not found", code="payout_not_found")
    load_branch(session, ctx, payout.branch_id)
    if payout.voided_at is not None:
        raise Conflict("This payout is already cancelled", code="payout_voided")
    reason = (reason or "").strip()[:300]
    if len(reason) < 3:
        raise InvalidRequest("Say why the payout is cancelled", code="void_reason_required")
    if payout.payroll_adjustment_id:
        if session.execute(select(PayrollPeriod.id).where(PayrollPeriod.branch_id == payout.branch_id,
                                                          PayrollPeriod.month == payout.month)).first():
            raise Conflict("The month's payroll is closed with this advance", code="payroll_month_closed")
        advance = session.get(PayrollAdjustment, payout.payroll_adjustment_id)
        if advance is not None:
            session.delete(advance)
    payout.voided_at = timeutil.now()
    payout.voided_by_user_id = ctx.user_id
    payout.void_reason = reason
    session.commit()
    return statement(session, ctx, branch_id=payout.branch_id, month=payout.month)


def add_adjustment(session: Session, ctx: TenantContext, *, branch_id: str, month: str, employee_id: str,
                   amount_vnd: int, reason: str | None, role: str | None = None) -> dict:
    """A correction by hand to someone's commission of a month not closed yet (plus or minus), with the reason:
    permission "commissions.adjust". A closed month is reopened first: closed figures are not changed freely."""
    ctx = permissions.require(session, ctx, "commissions.adjust")
    load_branch(session, ctx, branch_id)
    parse_month(month)
    if _period(session, branch_id, month) is not None:
        raise Conflict("This month is closed: it is reopened, with a reason, before it is corrected",
                       code="commission_month_closed", details={"month": month})
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found", code="employee_not_found")
    permissions.refuse_own(ctx, employee.id)
    if role is not None and role not in COMMISSION_ROLES:
        raise InvalidRequest("Unknown role", code="invalid_role")
    if not isinstance(amount_vnd, int) or amount_vnd == 0 or abs(amount_vnd) > 10_000_000_000:
        raise InvalidRequest("The amount is not zero", code="invalid_amount")
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say why the commission is corrected", code="adjustment_reason_required")
    session.add(CommissionAdjustment(organization_id=ctx.organization_id, branch_id=branch_id, month=month,
                                     employee_id=employee.id, role=role, amount_vnd=amount_vnd, reason=reason,
                                     created_by_user_id=ctx.user_id, created_at=timeutil.now()))
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


def delete_adjustment(session: Session, ctx: TenantContext, adjustment_id: str) -> dict:
    ctx = permissions.require(session, ctx, "commissions.adjust")
    row = session.get(CommissionAdjustment, adjustment_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Adjustment not found", code="adjustment_not_found")
    load_branch(session, ctx, row.branch_id)
    permissions.refuse_own(ctx, row.employee_id)
    if _period(session, row.branch_id, row.month) is not None:
        raise Conflict("This month is closed", code="commission_month_closed", details={"month": row.month})
    branch_id, month = row.branch_id, row.month
    session.delete(row)
    session.commit()
    return statement(session, ctx, branch_id=branch_id, month=month)


# --------------------------------------------------------------------------- summary and reports

def _require_everyone(session: Session, ctx: TenantContext) -> None:
    if not sees_everyone(session, ctx):
        raise permissions.refuse("commissions.view_all")


def _revenue(line: dict) -> int:
    """The revenue a line stands on: paid in the month (commission on payment) or charged."""
    return line["paid_vnd"] if line.get("paid_vnd") is not None else (line.get("revenue_vnd") or 0)


def summary(session: Session, ctx: TenantContext, *, branch_id: str, month: str, data: dict | None = None) -> dict:
    """Bảng tổng hợp công và hoa hồng: per staff member, workdays (from the timesheet), services done, the revenue
    of the services they took part in (each service once, however many roles they had), commission per role,
    corrections, total, paid, left, and the state (chưa chốt, chờ duyệt, đã duyệt, đã thanh toán)."""
    from spa.services import timesheet  # noqa: PLC0415

    _require_everyone(session, ctx)
    data = data or statement(session, ctx, branch_id=branch_id, month=month)
    branch = session.get(Branch, branch_id)
    first, last = parse_month(month)
    staff = timesheet._employees(session, ctx.organization_id, branch.id)
    days = timesheet.days(session, ctx.organization_id, branch, first, last, staff)
    revenue: dict[str, dict[tuple, int]] = defaultdict(dict)
    every: dict[tuple, int] = {}  # the whole branch: each service (and each refund of it) once, however many took part
    performed: set[str] = set()
    for l in data["lines"]:
        key = (l["booking_id"], l.get("refund_payment_id"))
        revenue[l["employee_id"]][key] = every[key] = _revenue(l)
        if l["role"] == "performer" and not l.get("refund_payment_id"):
            performed.add(l["booking_id"])
    by_id = {r["employee_id"]: r for r in data["employees"]}
    ids = list(by_id)
    for e in staff:
        if e.id not in by_id and (e.is_active or days.get(e.id)):
            ids.append(e.id)
    people = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(ids))).scalars()} if ids else {}
    rows = []
    for emp_id in ids:
        e, c = people.get(emp_id), by_id.get(emp_id, {})
        work = timesheet.totals(days.get(emp_id, {})) if emp_id in days else None
        state = c.get("state") or ("open" if data["state"] == "open" else data["state"] if data["state"] == "pending"
                                   else "approved")
        rows.append({
            "employee_id": emp_id, "code": e.code if e else None, "full_name": e.full_name if e else "?",
            "department": e.department if e else None, "job_title": e.job_title if e else None,
            "workdays": work["paid_units"] if work else None,
            "worked_units": work["worked_units"] if work else None,
            "services": c.get("services", 0),
            "revenue_vnd": sum(revenue.get(emp_id, {}).values()),
            "seller_vnd": c.get("seller_vnd", 0), "performer_vnd": c.get("performer_vnd", 0),
            "assistant_vnd": c.get("assistant_vnd", 0), "referrer_vnd": c.get("referrer_vnd", 0),
            "collaborator_vnd": c.get("collaborator_vnd", 0), "manual_vnd": c.get("manual_vnd", 0),
            "total_vnd": c.get("total_vnd", 0), "paid_vnd": c.get("paid_vnd", 0),
            "remaining_vnd": c.get("remaining_vnd", 0), "missing_rate": c.get("missing_rate", 0),
            "state": state, "state_label": PERIOD_STATUS_LABELS[state],
        })
    rows.sort(key=lambda r: (r["department"] == "collaborator", -r["total_vnd"], r["full_name"]))
    keys = ("workdays", "services", "revenue_vnd", "seller_vnd", "performer_vnd", "assistant_vnd", "referrer_vnd",
            "collaborator_vnd", "manual_vnd", "total_vnd", "paid_vnd", "remaining_vnd")
    return {
        "branch_id": branch_id, "month": month, "state": data["state"], "state_label": data["state_label"],
        "status": data["status"], "closed_by": data["closed_by"], "closed_at": data["closed_at"],
        "approved_by": data["approved_by"], "approved_at": data["approved_at"], "month_over": data["month_over"],
        "unresolved_bookings": data["unresolved_bookings"], "reconcile": data["reconcile"],
        "basis_label": data["basis_label"],
        "rows": rows,
        # Revenue and services: the branch's, each service once (adding up the rows would count a service once per
        # person who took part in it). The other columns add up.
        "totals": {**{k: sum(r[k] or 0 for r in rows) for k in keys},
                   "revenue_vnd": sum(every.values()), "services": len(performed)},
        "can": {"close": permissions.has(session, ctx, "commissions.close"),
                "approve": permissions.has(session, ctx, "commissions.approve"),
                "pay": permissions.has(session, ctx, "commissions.pay"),
                "adjust": permissions.has(session, ctx, "commissions.adjust"),
                "reopen": permissions.has(session, ctx, "commissions.reopen"),
                "export": permissions.has(session, ctx, "reports.export")},
    }


def by_service(session: Session, ctx: TenantContext, *, branch_id: str, month: str, data: dict | None = None) -> dict:
    """Commission per service: how many done, their revenue (each service once), commission per role."""
    _require_everyone(session, ctx)
    data = data or statement(session, ctx, branch_id=branch_id, month=month)
    rows: dict[str, dict] = {}
    seen: dict[str, dict[tuple, int]] = defaultdict(dict)
    for l in data["lines"]:
        key = l.get("service_id") or "?"
        row = rows.setdefault(key, {"service_id": l.get("service_id"), "service_name": l.get("service_name") or "?",
                                    "bookings": set(), "revenue_vnd": 0, "total_vnd": 0,
                                    **{f"{r}_vnd": 0 for r in COMMISSION_ROLES}})
        if not l["earlier"]:
            row["bookings"].add(l["booking_id"])
        seen[key][(l["booking_id"], l.get("refund_payment_id"))] = _revenue(l)
        row[f"{l['role']}_vnd"] += l["commission_vnd"]
        row["total_vnd"] += l["commission_vnd"]
    out = []
    for key, row in rows.items():
        out.append({**row, "bookings": len(row["bookings"]), "revenue_vnd": sum(seen[key].values())})
    out.sort(key=lambda r: (-r["total_vnd"], r["service_name"]))
    return {"branch_id": branch_id, "month": month, "rows": out,
            "total_vnd": sum(r["total_vnd"] for r in out), "revenue_vnd": sum(r["revenue_vnd"] for r in out)}


def by_month(session: Session, ctx: TenantContext, *, branch_id: str, month: str, months: int = 6) -> dict:
    """The commission of the months up to ``month``: total, paid, left, state."""
    _require_everyone(session, ctx)
    first, _ = parse_month(month)
    year, mon = first.year, first.month
    out = []
    for _ in range(max(1, min(months, 12))):
        key = f"{year:04d}-{mon:02d}"
        data = statement(session, ctx, branch_id=branch_id, month=key)
        out.append({"month": key, "total_vnd": data["total_vnd"], "paid_vnd": data["paid_vnd"],
                    "remaining_vnd": data["total_vnd"] - data["paid_vnd"], "state": data["state"],
                    "state_label": data["state_label"], "people": len(data["employees"]),
                    "lines": len(data["lines"])})
        mon -= 1
        if mon == 0:
            year, mon = year - 1, 12
    return {"branch_id": branch_id, "month": month, "rows": out}


def export_xlsx(session: Session, ctx: TenantContext, *, branch_id: str, month: str) -> bytes:
    """The month in Excel, for accounting and paying: the summary, every allocation (who, which service, role,
    part, base, rate, formula, commission), per service, the timesheet totals, corrections and payouts."""
    from spa.models.hr import DEPARTMENT_LABELS  # noqa: PLC0415
    from spa.services import timesheet, xlsx  # noqa: PLC0415

    _require_everyone(session, ctx)
    ctx = permissions.require(session, ctx, "reports.export")
    data = statement(session, ctx, branch_id=branch_id, month=month)
    total = summary(session, ctx, branch_id=branch_id, month=month, data=data)
    services = by_service(session, ctx, branch_id=branch_id, month=month, data=data)
    branch = session.get(Branch, branch_id)
    year, mon = month.split("-")
    head = f"{branch.name} · tháng {mon}/{year} · {data['state_label']} · {data['basis_label']}"

    def dept(d):
        return DEPARTMENT_LABELS.get(d, d) if d else ""

    def formula(l):
        if l["kind"] == "fixed":
            return f"{l['amount_vnd']:,}đ × {l['share_pct']:g}%".replace(",", ".")
        if l["percent"] is None:
            return "Chưa có tỷ lệ"
        return f"{l['base_vnd']:,}đ × {l['percent']:g}%".replace(",", ".")

    first, last = parse_month(month)
    sheet = timesheet.sheet(session, ctx, branch_id=branch_id, start_day=first, end_day=last) \
        if permissions.has(session, ctx, "timesheet.view") \
        else {"employees": []}
    return xlsx.workbook([
        {"name": "Tổng hợp", "title": f"Bảng tổng hợp công và hoa hồng · {head}",
         "header": ["Mã NV", "Họ tên", "Bộ phận", "Tổng số công", "Tổng dịch vụ thực hiện", "Doanh thu liên quan",
                    "Hoa hồng tư vấn", "Hoa hồng thực hiện", "Hoa hồng phụ tá", "Hoa hồng giới thiệu", "Hoa hồng CTV",
                    "Điều chỉnh", "Tổng hoa hồng", "Đã chi", "Còn lại", "Trạng thái"],
         "widths": [10, 26, 14, 12, 12, 16, 14, 14, 14, 14, 14, 12, 14, 14, 14, 16],
         "rows": [[r["code"], r["full_name"], dept(r["department"]), r["workdays"], r["services"], r["revenue_vnd"],
                   r["seller_vnd"], r["performer_vnd"], r["assistant_vnd"], r["referrer_vnd"], r["collaborator_vnd"],
                   r["manual_vnd"], r["total_vnd"], r["paid_vnd"], r["remaining_vnd"], r["state_label"]]
                  for r in total["rows"]]
         + [["", "Tổng cộng", "", total["totals"]["workdays"], total["totals"]["services"],
             total["totals"]["revenue_vnd"], total["totals"]["seller_vnd"], total["totals"]["performer_vnd"],
             total["totals"]["assistant_vnd"], total["totals"]["referrer_vnd"], total["totals"]["collaborator_vnd"],
             total["totals"]["manual_vnd"], total["totals"]["total_vnd"], total["totals"]["paid_vnd"],
             total["totals"]["remaining_vnd"], ""]]},
        {"name": "Phân bổ chi tiết", "title": f"Phân bổ hoa hồng theo từng dịch vụ · {head}",
         "header": ["Ngày", "Khách hàng", "Dịch vụ", "Mã NV", "Nhân viên", "Vai trò", "Phần chia (%)",
                    "Doanh thu dịch vụ", "Doanh thu đã thu (tháng)", "Giá vốn", "Cơ sở tính", "Tỷ lệ (%)",
                    "Cách tính", "Công thức", "Hoa hồng", "Tháng trước / hoàn tiền", "Cùng tham gia"],
         "widths": [16, 22, 24, 10, 22, 12, 10, 14, 14, 12, 14, 10, 16, 22, 14, 12, 50],
         "rows": [[l.get("start_at"), l.get("customer_name"), l.get("service_name"), l["employee_code"],
                   l["employee_name"], l["role_label"], l["share_pct"], l["revenue_vnd"], l["paid_vnd"],
                   l["cost_vnd"], l["base_vnd"], l["percent"], l["kind_label"], formula(l), l["commission_vnd"],
                   l["earlier"],
                   "; ".join(f"{p['full_name']} – {p['role_label']} {p['share_pct']:g}%: "
                             f"{p['commission_vnd']:,}đ".replace(",", ".") for p in l.get("participants", []))]
                  for l in data["lines"]]},
        {"name": "Theo dịch vụ", "title": f"Hoa hồng theo dịch vụ · {head}",
         "header": ["Dịch vụ", "Số lượt", "Doanh thu", "Tư vấn", "Thực hiện", "Phụ tá", "Giới thiệu", "CTV",
                    "Tổng hoa hồng"],
         "widths": [30, 10, 16, 14, 14, 14, 14, 14, 16],
         "rows": [[r["service_name"], r["bookings"], r["revenue_vnd"], r["seller_vnd"], r["performer_vnd"],
                   r["assistant_vnd"], r["referrer_vnd"], r["collaborator_vnd"], r["total_vnd"]]
                  for r in services["rows"]]},
        {"name": "Bảng công", "title": f"Bảng công · {head}",
         "header": ["Mã NV", "Họ tên", "Bộ phận", "Đi làm (công)", "Nghỉ phép có lương", "Nghỉ lễ", "Nghỉ ốm",
                    "Nghỉ không lương", "Vắng", "Tổng công tính lương", "Ngày có ca", "Đi muộn (phút)",
                    "Thiếu giờ ra", "Ngày sửa tay"],
         "widths": [10, 26, 14, 12, 12, 10, 10, 12, 10, 14, 10, 12, 10, 10],
         "rows": [[e["code"], e["full_name"], dept(e["department"]), e["totals"]["worked_units"],
                   e["totals"]["paid_leave_days"], e["totals"]["holiday_days"], e["totals"]["sick_days"],
                   e["totals"]["unpaid_days"], e["totals"]["absent_days"], e["totals"]["paid_units"],
                   e["totals"]["shift_days"], e["totals"]["late_minutes"], e["totals"]["missing_checkout"],
                   e["totals"]["adjusted_days"]] for e in sheet["employees"]]},
        {"name": "Điều chỉnh", "title": f"Điều chỉnh hoa hồng · {head}",
         "header": ["Ngày", "Mã NV", "Nhân viên", "Vai trò", "Số tiền", "Lý do", "Người điều chỉnh"],
         "widths": [16, 10, 24, 12, 14, 40, 20],
         "rows": [[a["created_at"], a["code"], a["full_name"], a["role_label"], a["amount_vnd"], a["reason"],
                   a["created_by"]] for a in data["adjustments"]]},
        {"name": "Thanh toán", "title": f"Lịch sử chi hoa hồng · {head}",
         "header": ["Ngày chi", "Mã NV", "Nhân viên", "Số tiền", "Hình thức", "Chứng từ", "Ghi chú", "Người chi",
                    "Đã hủy", "Lý do hủy"],
         "widths": [12, 10, 24, 14, 14, 16, 30, 20, 16, 30],
         "rows": [[p["paid_on"], p["code"], p["full_name"], p["amount_vnd"], p["method_label"], p["reference"],
                   p["note"], p["paid_by"], p["voided_at"], p["void_reason"]] for p in data["payouts"]]},
    ])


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
    ctx = permissions.require(session, ctx, "revenue.record")
    booking = _booking_for_staff(session, ctx, booking_id)
    if booking.status in ("cancelled", "expired", "no_show"):
        raise Conflict("Nobody earns on a service that did not happen", code="booking_not_done")
    ensure_month_open(session, booking)
    after = apply_staff(session, ctx, booking, staff)
    session.commit()
    return after


def apply_staff(session: Session, ctx: TenantContext, booking: Booking, staff: list[dict]) -> dict:
    """Check and write who took part in a booking (see set_booking_staff), logged; the caller commits."""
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
        # No part given (left out, or null from the API): the role is shared equally; parts given for some
        # people of a role and not for others is refused (normalize_shares).
        grouped[role].append((employee_id, item.get("share")))
    parts: dict[str, list[int]] = {}
    for role, people in grouped.items():
        given = [s for _, s in people]
        parts[role] = normalize_shares([1] * len(given) if all(s is None for s in given) else given)
    before = staff_out(session, booking)
    session.execute(delete(BookingStaff).where(BookingStaff.booking_id == booking.id))
    for role, people in grouped.items():
        for (employee_id, _), share_bp in zip(people, parts[role], strict=True):
            session.add(BookingStaff(organization_id=ctx.organization_id, booking_id=booking.id,
                                     employee_id=employee_id, role=role, share_bp=share_bp))
    # The booking's single fields follow the main person of each role, for screens that show one name.
    for role, column in (("assistant", "assistant_employee_id"), ("seller", "sales_employee_id")):
        if role in grouped:
            setattr(booking, column, max(zip(grouped[role], parts[role]), key=lambda p: p[1])[0][0])
    booking.updated_at = timeutil.now()
    session.flush()
    from spa.services import bookings  # noqa: PLC0415

    bookings.sync_team(session, ctx, booking)  # a visit still to come: their time is taken, or given back
    after = staff_out(session, booking)
    from spa.services import audit  # noqa: PLC0415

    def text(out: dict) -> str:
        return "; ".join(f"{r['label']}: " + ", ".join(f"{p['full_name']} {p['share_pct']:g}%" for p in r["people"])
                         for r in out["roles"])

    audit.note(session, ctx.organization_id, entity_type="booking_staff", entity_id=booking.id,
               label=f"Nhân viên tham gia lịch {booking.start_at:%d/%m/%Y}", branch_id=booking.branch_id,
               changes={"staff": [text(before), text(after)]})
    return after
