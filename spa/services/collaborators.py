"""Cộng tác viên (CTV): people outside the payroll who bring customers, paid commission only.

A CTV is an employee record of the department "collaborator"; their code (CTV001…) is the referral code put on the
customers they bring (customers.set_collaborator). Their commission comes from the "CTV" rates (spa-wide, per
service or group, or their own), computed and closed with everyone's (commissions.py): this module adds managing
them (add, edit, lock), their customers, the services of those customers, and what they earned, were paid and are
owed, and their rates (the "CTV" rates, spa-wide or a CTV's own: collaborators.manage is enough for these, the
other roles' rates stay with "commissions.configure"). Permissions "collaborators.*" (manager, accountant,
chief accountant, owner) to manage; the accounting reports permission to look.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    CommissionAdjustment,
    CommissionLine,
    CommissionPayout,
    CommissionPeriod,
    CommissionRule,
    Customer,
    Employee,
    Service,
)
from spa.services import audit, commissions, permissions, revenue_reports
from spa.tenancy import TenantContext, load_branch

CODE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,31}$")


def _may_view(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "collaborators.view", "reports.accounting")


def _get(session: Session, ctx: TenantContext, employee_id: str) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id or employee.department != "collaborator":
        raise NotFound("Collaborator not found", code="collaborator_not_found")
    ctx.check_branch(employee.branch_id)
    return employee


def rates(session: Session, ctx: TenantContext) -> dict:
    """The CTV rates: for every CTV (all services, a service, a commission group) and each CTV's own, with the
    version history (effective from)."""
    _may_view(session, ctx)
    rules = session.execute(select(CommissionRule).where(CommissionRule.organization_id == ctx.organization_id,
                                                         CommissionRule.role == "collaborator")).scalars().all()
    rules = [r for r in rules if r.branch_id is None or ctx.sees_branch(r.branch_id)]
    people = {e.id: e for e in session.execute(select(Employee).where(
        Employee.id.in_([r.employee_id for r in rules if r.employee_id]))).scalars()} if rules else {}
    services = {s.id: s.name for s in session.execute(select(Service).where(
        Service.id.in_([r.service_id for r in rules if r.service_id]))).scalars()} if rules else {}
    out = []
    for r in sorted(rules, key=lambda r: (r.employee_id is not None, r.scope_key, r.effective_from)):
        row = commissions._rule_out(r)
        person = people.get(r.employee_id)
        row.update({"employee_code": person.code if person else None,
                    "employee_name": person.full_name if person else None,
                    "service_name": services.get(r.service_id)})
        out.append(row)
    return {"rules": out, "can_edit": _can_set_rates(session, ctx)}


def _can_set_rates(session: Session, ctx: TenantContext) -> bool:
    return permissions.has_any(session, ctx, "commissions.configure", "collaborators.edit")


def set_rate(session: Session, ctx: TenantContext, *, kind: str, employee_id: str | None = None,
             service_id: str | None = None, service_group: str | None = None, percent: float | None = None,
             amount_vnd: int | None = None, tiers: list[dict] | None = None, base: str = "revenue",
             effective_from: date | None = None) -> dict:
    """Set a CTV rate: for every CTV (``employee_id`` none) or one CTV, for every service, one service or a
    group, from a day on. Open months follow it; closed months keep what they froze. Logged in the history."""
    if not _can_set_rates(session, ctx):
        ctx = permissions.require(session, ctx, "collaborators.edit")
    if employee_id is not None:
        _get(session, ctx, employee_id)  # one of the CTV, of a branch the caller may see
    return commissions._put_rule(session, ctx, role="collaborator", kind=kind, service_id=service_id,
                                 employee_id=employee_id, percent=percent, amount_vnd=amount_vnd,
                                 effective_from=effective_from, service_group=service_group, staff_status=None,
                                 base=base, tiers=tiers, department=None)


def delete_rate(session: Session, ctx: TenantContext, rule_id: str) -> None:
    if not _can_set_rates(session, ctx):
        ctx = permissions.require(session, ctx, "collaborators.edit")
    commissions._delete_rule(session, ctx, rule_id, role="collaborator")


def _next_code(session: Session, organization_id: str) -> str:
    codes = session.execute(select(Employee.code).where(Employee.organization_id == organization_id,
                                                        Employee.code.like("CTV%"))).scalars().all()
    numbers = [int(c[3:]) for c in codes if c[3:].isdigit()]
    return f"CTV{(max(numbers) + 1 if numbers else 1):03d}"


def _code(session: Session, ctx: TenantContext, code: str | None, own_id: str | None = None) -> str:
    code = (code or "").strip().upper()
    if not code:
        return _next_code(session, ctx.organization_id)
    if not CODE.match(code):
        raise InvalidRequest("A referral code is 2 to 32 letters, digits, - or _", code="invalid_referral_code")
    taken = session.execute(select(Employee.id).where(Employee.organization_id == ctx.organization_id,
                                                      func.upper(Employee.code) == code)).scalar_one_or_none()
    if taken is not None and taken != own_id:
        raise Conflict("This code is already used", code="employee_code_taken", details={"code": code})
    return code


def _phone(phone: str | None) -> str | None:
    phone = re.sub(r"[\s.]", "", phone or "")
    if phone and not re.fullmatch(r"\+?\d{8,15}", phone):
        raise InvalidRequest("Check the phone number", code="invalid_phone")
    return phone or None


def create(session: Session, ctx: TenantContext, *, branch_id: str, full_name: str, phone: str | None = None,
           code: str | None = None, job_title: str | None = None) -> dict:
    """Add a CTV, with their referral code (CTV001… when none is given)."""
    ctx = permissions.require(session, ctx, "collaborators.add")
    load_branch(session, ctx, branch_id)
    full_name = (full_name or "").strip()[:200]
    if len(full_name) < 2:
        raise InvalidRequest("Enter the collaborator's name", code="name_required")
    employee = Employee(organization_id=ctx.organization_id, branch_id=branch_id, full_name=full_name,
                        code=_code(session, ctx, code), phone=_phone(phone), department="collaborator",
                        job_title=(job_title or "").strip()[:100] or "Cộng tác viên", is_active=True)
    session.add(employee)
    session.commit()
    return detail(session, ctx, employee.id)


def update(session: Session, ctx: TenantContext, employee_id: str, *, full_name: str | None = None,
           phone: str | None = None, code: str | None = None, job_title: str | None = None) -> dict:
    """Edit a CTV. A new code applies to the customers already linked (they are linked to the person)."""
    ctx = permissions.require(session, ctx, "collaborators.edit")
    employee = _get(session, ctx, employee_id)
    if full_name is not None:
        full_name = full_name.strip()[:200]
        if len(full_name) < 2:
            raise InvalidRequest("Enter the collaborator's name", code="name_required")
        employee.full_name = full_name
    if phone is not None:
        employee.phone = _phone(phone)
    if code is not None and code.strip().upper() != employee.code.upper():
        employee.code = _code(session, ctx, code, employee.id)
    if job_title is not None:
        employee.job_title = job_title.strip()[:100] or None
    session.commit()
    return detail(session, ctx, employee.id)


def set_active(session: Session, ctx: TenantContext, employee_id: str, active: bool, reason: str | None = None) -> dict:
    """Lock (no new customer can be put on their code) or unlock a CTV. What they earned stays: the customers
    already linked keep them as their CTV, and their commission follows the rates as before."""
    ctx = permissions.require(session, ctx, "collaborators.unlock" if active else "collaborators.lock")
    employee = _get(session, ctx, employee_id)
    reason = (reason or "").strip()[:300]
    if not active and len(reason) < 3:
        raise InvalidRequest("Say why the collaborator is locked", code="lock_reason_required")
    if employee.is_active != active:
        employee.is_active = active
        audit.note(session, ctx.organization_id, entity_type="collaborator", entity_id=employee.id,
                   label=f"{'Mở khóa' if active else 'Khóa'} CTV {employee.full_name} ({employee.code})",
                   branch_id=employee.branch_id,
                   changes={"is_active": [not active, active], **({"reason": [None, reason]} if reason else {})})
        session.commit()
    return detail(session, ctx, employee.id)


def _money(session: Session, ids: list[str]) -> dict[str, dict]:
    """Per CTV: commission of the closed months, paid, owed."""
    out: dict[str, dict] = defaultdict(lambda: {"accrued_vnd": 0, "paid_vnd": 0})
    if not ids:
        return out
    for employee_id, amount in session.execute(
            select(CommissionLine.employee_id, func.sum(CommissionLine.commission_vnd))
            .where(CommissionLine.employee_id.in_(ids)).group_by(CommissionLine.employee_id)).all():
        out[employee_id]["accrued_vnd"] += int(amount or 0)
    closed = {(b, m) for b, m in session.execute(select(CommissionPeriod.branch_id, CommissionPeriod.month)).all()}
    for a in session.execute(select(CommissionAdjustment).where(CommissionAdjustment.employee_id.in_(ids))).scalars():
        if (a.branch_id, a.month) in closed:
            out[a.employee_id]["accrued_vnd"] += a.amount_vnd
    for employee_id, amount in session.execute(
            select(CommissionPayout.employee_id, func.sum(CommissionPayout.amount_vnd))
            .where(CommissionPayout.employee_id.in_(ids), CommissionPayout.voided_at.is_(None))
            .group_by(CommissionPayout.employee_id)).all():
        out[employee_id]["paid_vnd"] += int(amount or 0)
    return out


def list_collaborators(session: Session, ctx: TenantContext, *, branch_id: str, month: str,
                       include_inactive: bool = True) -> dict:
    """Every CTV of the branch: code, contact, state, customers brought, the month's revenue and commission, and
    commission earned (closed months), paid and still owed."""
    _may_view(session, ctx)
    branch = load_branch(session, ctx, branch_id)
    first, last = commissions.parse_month(month)
    query = select(Employee).where(Employee.organization_id == ctx.organization_id, Employee.branch_id == branch.id,
                                   Employee.department == "collaborator")
    if not include_inactive:
        query = query.where(Employee.is_active.is_(True))
    ctvs = session.execute(query.order_by(Employee.code)).scalars().all()
    ids = [e.id for e in ctvs]
    brought = dict(session.execute(select(Customer.collaborator_id, func.count()).where(
        Customer.collaborator_id.in_(ids), Customer.deleted_at.is_(None)).group_by(Customer.collaborator_id)).all()) \
        if ids else {}
    report = {r["employee_id"]: r for r in revenue_reports.by_collaborator(
        session, ctx, start_day=first, end_day=last, branch_id=branch.id)["rows"]} \
        if permissions.has(session, ctx, "reports.accounting") else {}
    month_commission = {}
    if commissions.sees_everyone(session, ctx):
        data = commissions.statement(session, ctx, branch_id=branch.id, month=month)
        month_commission = {r["employee_id"]: r["total_vnd"] for r in data["employees"]}
    rules = defaultdict(int)
    for (employee_id,) in session.execute(select(CommissionRule.employee_id).where(
            CommissionRule.employee_id.in_(ids))).all() if ids else []:
        rules[employee_id] += 1
    money = _money(session, ids)
    rows = []
    for e in ctvs:
        r = report.get(e.id, {})
        m = money[e.id]
        rows.append({"employee_id": e.id, "code": e.code, "full_name": e.full_name, "phone": e.phone,
                     "job_title": e.job_title, "is_active": e.is_active,
                     "customers_total": int(brought.get(e.id, 0)), "customers_served": r.get("customers_served", 0),
                     "services": r.get("services", 0), "revenue_vnd": r.get("revenue_vnd", 0),
                     "month_commission_vnd": month_commission.get(e.id, 0), "own_rules": rules[e.id],
                     "accrued_vnd": m["accrued_vnd"], "paid_vnd": m["paid_vnd"],
                     "owed_vnd": m["accrued_vnd"] - m["paid_vnd"]})
    keys = ("customers_total", "services", "revenue_vnd", "month_commission_vnd", "accrued_vnd", "paid_vnd", "owed_vnd")
    return {"branch_id": branch.id, "month": month, "rows": rows,
            "totals": {k: sum(r[k] for r in rows) for k in keys},
            "can_manage": permissions.has(session, ctx, "collaborators.edit"),
            "next_code": _next_code(session, ctx.organization_id)}


def detail(session: Session, ctx: TenantContext, employee_id: str) -> dict:
    """One CTV: their record, own rates, customers, and earned / paid / owed per closed month."""
    _may_view(session, ctx)
    e = _get(session, ctx, employee_id)
    from spa.services import customers as customer_records  # noqa: PLC0415

    linked = session.execute(select(Customer).where(Customer.collaborator_id == e.id, Customer.deleted_at.is_(None))
                             .order_by(Customer.created_at.desc()).limit(500)).scalars().all()
    rules = [r for r in commissions.list_rules(session, ctx) if r.get("employee_id") == e.id] \
        if commissions.sees_everyone(session, ctx) or permissions.has(session, ctx, "commissions.configure") else []
    months: dict[str, dict] = defaultdict(lambda: {"accrued_vnd": 0, "paid_vnd": 0})
    for period, amount in session.execute(
            select(CommissionPeriod, func.sum(CommissionLine.commission_vnd))
            .join(CommissionLine, CommissionLine.period_id == CommissionPeriod.id)
            .where(CommissionLine.employee_id == e.id).group_by(CommissionPeriod.id)).all():
        row = months[period.month]
        row["accrued_vnd"] += int(amount or 0)
        row["state"] = period.status
    for period, amount in session.execute(
            select(CommissionPeriod, func.sum(CommissionAdjustment.amount_vnd))
            .join(CommissionAdjustment, (CommissionAdjustment.branch_id == CommissionPeriod.branch_id)
                  & (CommissionAdjustment.month == CommissionPeriod.month))
            .where(CommissionAdjustment.employee_id == e.id).group_by(CommissionPeriod.id)).all():
        row = months[period.month]  # corrections by hand count in the totals above: in their month too
        row["accrued_vnd"] += int(amount or 0)
        row["state"] = period.status
    for p in session.execute(select(CommissionPayout).where(CommissionPayout.employee_id == e.id,
                                                            CommissionPayout.voided_at.is_(None))).scalars():
        months[p.month]["paid_vnd"] += p.amount_vnd
    money = _money(session, [e.id])[e.id]
    return {
        "employee_id": e.id, "code": e.code, "full_name": e.full_name, "phone": e.phone, "job_title": e.job_title,
        "is_active": e.is_active, "branch_id": e.branch_id,
        "customers": customer_records.to_out(session, ctx, linked) if linked else [],
        "rules": rules,
        "months": [{"month": k, **v, "owed_vnd": v["accrued_vnd"] - v["paid_vnd"]}
                   for k, v in sorted(months.items(), reverse=True)],
        "accrued_vnd": money["accrued_vnd"], "paid_vnd": money["paid_vnd"],
        "owed_vnd": money["accrued_vnd"] - money["paid_vnd"],
    }


def transactions(session: Session, ctx: TenantContext, employee_id: str, *, start_day: date, end_day: date) -> dict:
    """The services the CTV's customers had in a range (visits and plan lines done), with the amount."""
    ctx = permissions.require(session, ctx, "reports.accounting")
    e = _get(session, ctx, employee_id)
    branches, bounds = revenue_reports._range(session, ctx, start_day, end_day, None)
    mine = set(session.execute(select(Customer.id).where(Customer.collaborator_id == e.id)).scalars())
    names = dict(session.execute(select(Customer.id, Customer.full_name).where(Customer.id.in_(mine))).all()) \
        if mine else {}
    services = dict(session.execute(select(Service.id, Service.name)).all())
    rows = []
    for b in revenue_reports._visits(session, branches, bounds):
        if b.customer_id in mine:
            rows.append({"kind": "visit", "id": b.id, "at": b.start_at, "customer_id": b.customer_id,
                         "customer_name": names.get(b.customer_id), "service_name": services.get(b.service_id),
                         "amount_vnd": b.charged_vnd if b.charged_vnd is not None else b.price_vnd})
    for item, _, customer_id in revenue_reports._plan_work(session, branches, bounds):
        if customer_id in mine:
            rows.append({"kind": "plan", "id": item.id, "at": item.done_at, "customer_id": customer_id,
                         "customer_name": names.get(customer_id), "service_name": services.get(item.service_id),
                         "amount_vnd": item.amount_vnd})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return {"employee_id": e.id, "start_day": start_day, "end_day": end_day, "rows": rows,
            "total_vnd": sum(r["amount_vnd"] for r in rows)}

