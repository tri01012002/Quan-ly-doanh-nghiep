"""Accounting revenue reports (Excel "Nghiệp vụ kế toán": KT-027 day, KT-028 month, KT-029 per employee,
KT-030 per collaborator). Permission "reports.accounting".

Revenue is the work done in the range: completed visits that are not part of a plan (amount charged, or list
price) and plan lines marked done, the same figures as the receivables and profit reports. The discount is list
price minus what was charged. Money in is counted on the day it was received: by method, with deposits and
advances apart, and refunds taken off. Days and months are those of each branch's time zone.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Booking, Branch, Customer, Employee, Payment, Service, TreatmentPlan, TreatmentPlanItem
from spa.models.commission import COMMISSION_ROLES, ROLE_LABELS
from spa.services import commissions, permissions
from spa.services.receivables import _branches, _linked_bookings
from spa.tenancy import TenantContext

METHODS = ("cash", "bank_transfer", "card", "ewallet")
MAX_DAYS = 366


def _range(session: Session, ctx: TenantContext, start_day: date, end_day: date, branch_id: str | None):
    ctx = permissions.require(session, ctx, "reports.accounting")
    if end_day < start_day or (end_day - start_day).days >= MAX_DAYS:
        raise InvalidRequest("Pick a range of at most a year", code="report_range")
    branches = _branches(session, ctx, branch_id)
    bounds = {b.id: timeutil.range_bounds(start_day, end_day, b.timezone) for b in branches}
    return branches, bounds


def _visits(session: Session, branches: list[Branch], bounds: dict) -> list[Booking]:
    out = []
    for b in branches:
        start, end = bounds[b.id]
        out += session.execute(select(Booking).where(
            Booking.branch_id == b.id, Booking.status == "completed", Booking.start_at >= start,
            Booking.start_at < end, Booking.id.not_in(_linked_bookings()))).scalars().all()
    return out


def _plan_work(session: Session, branches: list[Branch], bounds: dict) -> list[tuple]:
    out = []
    for b in branches:
        start, end = bounds[b.id]
        out += session.execute(select(TreatmentPlanItem, TreatmentPlan.branch_id, TreatmentPlan.customer_id)
                               .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id)
                               .where(TreatmentPlan.branch_id == b.id, TreatmentPlanItem.status == "done",
                                      TreatmentPlanItem.done_at >= start, TreatmentPlanItem.done_at < end)).all()
    return out


def _key(moment, tz_name: str, group: str) -> str:
    local = moment.astimezone(timeutil.zone(tz_name)).date()
    return local.isoformat() if group == "day" else local.strftime("%Y-%m")


def revenue(session: Session, ctx: TenantContext, *, start_day: date, end_day: date, group: str = "day",
            branch_id: str | None = None) -> dict:
    """Revenue and money in per day or per month (KT-027, KT-028)."""
    if group not in ("day", "month"):
        raise InvalidRequest("Group by day or month", code="invalid_group")
    branches, bounds = _range(session, ctx, start_day, end_day, branch_id)
    tz = {b.id: b.timezone for b in branches}
    empty = {"services": 0, "list_vnd": 0, "discount_vnd": 0, "revenue_vnd": 0, "collected_vnd": 0,
             **{f"{m}_vnd": 0 for m in METHODS}, "deposit_vnd": 0, "advance_vnd": 0, "refund_vnd": 0}
    rows: dict[str, dict] = defaultdict(lambda: dict(empty))
    for v in _visits(session, branches, bounds):
        row = rows[_key(v.start_at, tz[v.branch_id], group)]
        charged = v.charged_vnd if v.charged_vnd is not None else v.price_vnd
        row["services"] += 1
        row["list_vnd"] += v.price_vnd
        row["discount_vnd"] += max(0, v.price_vnd - charged)
        row["revenue_vnd"] += charged
    for item, item_branch, _ in _plan_work(session, branches, bounds):
        row = rows[_key(item.done_at, tz[item_branch], group)]
        row["services"] += 1
        row["list_vnd"] += item.unit_price_vnd * item.quantity
        row["discount_vnd"] += item.discount_vnd
        row["revenue_vnd"] += item.amount_vnd
    for b in branches:
        start, end = bounds[b.id]
        for p in session.execute(select(Payment).where(
                Payment.branch_id == b.id, Payment.voided_at.is_(None), Payment.received_at >= start,
                Payment.received_at < end)).scalars():
            row = rows[_key(p.received_at, b.timezone, group)]
            sign = 1 if p.kind == "payment" else -1
            row[f"{p.method}_vnd"] += sign * p.amount_vnd
            row["collected_vnd"] += sign * p.amount_vnd
            if p.kind == "refund":
                row["refund_vnd"] += p.amount_vnd
            elif p.purpose in ("deposit", "advance"):
                row[f"{p.purpose}_vnd"] += p.amount_vnd
    ordered = [{"period": k, **rows[k]} for k in sorted(rows)]
    totals = dict(empty)
    for r in ordered:
        for k in empty:
            totals[k] += r[k]
    return {"start_day": start_day, "end_day": end_day, "group": group, "rows": ordered, "totals": totals}


def by_employee(session: Session, ctx: TenantContext, *, start_day: date, end_day: date,
                branch_id: str | None = None) -> dict:
    """Revenue per employee and role (KT-029): each person's part of every service they took part in, by the
    shares recorded (BookingStaff), the booking's single fields otherwise. A plan line done in a booking counts
    for everyone recorded on that booking (as its commission does); one done without a booking for its performer."""
    branches, bounds = _range(session, ctx, start_day, end_day, branch_id)
    visits = _visits(session, branches, bounds)
    work = _plan_work(session, branches, bounds)
    linked_ids = {item.booking_id for item, _, _ in work if item.booking_id}
    linked = session.execute(select(Booking).where(Booking.id.in_(linked_ids))).scalars().all() if linked_ids else []
    people = commissions.earners(session, visits + list(linked))
    table: dict[str, dict] = defaultdict(lambda: {**{f"{r}_vnd": 0 for r in COMMISSION_ROLES},
                                                  **{f"{r}_count": 0 for r in COMMISSION_ROLES}})

    def credit(roles: dict, amount: int) -> None:
        for role, members in roles.items():
            for (employee_id, _), part in zip(members, commissions.split(amount, [s for _, s in members]), strict=True):
                table[employee_id][f"{role}_vnd"] += part
                table[employee_id][f"{role}_count"] += 1

    for v in visits:
        credit(people[v.id], v.charged_vnd if v.charged_vnd is not None else v.price_vnd)
    for item, _, _ in work:
        roles = people.get(item.booking_id) if item.booking_id else None
        if roles:
            credit(roles, item.amount_vnd)
        elif item.employee_id:
            table[item.employee_id]["performer_vnd"] += item.amount_vnd
            table[item.employee_id]["performer_count"] += 1
    names = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(set(table)))).scalars()} \
        if table else {}
    rows = []
    for employee_id, row in table.items():
        e = names.get(employee_id)
        rows.append({"employee_id": employee_id, "full_name": e.full_name if e else "?", "code": e.code if e else None,
                     "department": e.department if e else None, **row})
    rows.sort(key=lambda r: (-r["performer_vnd"], -sum(r[f"{x}_vnd"] for x in COMMISSION_ROLES), r["full_name"]))
    return {"start_day": start_day, "end_day": end_day, "role_labels": ROLE_LABELS, "rows": rows}


def by_collaborator(session: Session, ctx: TenantContext, *, start_day: date, end_day: date,
                    branch_id: str | None = None) -> dict:
    """Revenue of the customers each collaborator (CTV) brought (KT-030): customers, services and amount in the
    range, from the CTV code on the customer."""
    branches, bounds = _range(session, ctx, start_day, end_day, branch_id)
    ctv_of = dict(session.execute(select(Customer.id, Customer.collaborator_id).where(
        Customer.organization_id == ctx.organization_id, Customer.collaborator_id.is_not(None))).all())
    table: dict[str, dict] = defaultdict(lambda: {"customers": set(), "services": 0, "revenue_vnd": 0})
    for v in _visits(session, branches, bounds):
        if v.customer_id in ctv_of:
            row = table[ctv_of[v.customer_id]]
            row["customers"].add(v.customer_id)
            row["services"] += 1
            row["revenue_vnd"] += v.charged_vnd if v.charged_vnd is not None else v.price_vnd
    for item, _, customer_id in _plan_work(session, branches, bounds):
        if customer_id in ctv_of:
            row = table[ctv_of[customer_id]]
            row["customers"].add(customer_id)
            row["services"] += 1
            row["revenue_vnd"] += item.amount_vnd
    brought = dict(session.execute(select(Customer.collaborator_id, func.count()).where(
        Customer.organization_id == ctx.organization_id, Customer.collaborator_id.is_not(None),
        Customer.deleted_at.is_(None)).group_by(Customer.collaborator_id)).all())
    ids = set(table) | set(brought)
    names = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(ids))).scalars()} if ids else {}
    rows = [{"employee_id": i, "code": names[i].code if i in names else None,
             "full_name": names[i].full_name if i in names else "?", "customers_total": int(brought.get(i, 0)),
             "customers_served": len(table[i]["customers"]) if i in table else 0,
             "services": table[i]["services"] if i in table else 0,
             "revenue_vnd": table[i]["revenue_vnd"] if i in table else 0} for i in ids]
    rows.sort(key=lambda r: (-r["revenue_vnd"], r["code"] or ""))
    return {"start_day": start_day, "end_day": end_day, "rows": rows,
            "total_vnd": sum(r["revenue_vnd"] for r in rows)}


def by_service(session: Session, ctx: TenantContext, *, start_day: date, end_day: date,
               branch_id: str | None = None) -> dict:
    """Revenue per service in the range (visits done and plan lines done): how many, how many customers, list price,
    discount, revenue; for the reports page, linking the revenue to the services and the customers."""
    branches, bounds = _range(session, ctx, start_day, end_day, branch_id)
    table: dict[str, dict] = defaultdict(lambda: {"services": 0, "customers": set(), "list_vnd": 0, "revenue_vnd": 0})
    for v in _visits(session, branches, bounds):
        row = table[v.service_id]
        row["services"] += 1
        row["customers"].add(v.customer_id)
        row["list_vnd"] += v.price_vnd
        row["revenue_vnd"] += v.charged_vnd if v.charged_vnd is not None else v.price_vnd
    for item, _, customer_id in _plan_work(session, branches, bounds):
        row = table[item.service_id]
        row["services"] += 1
        row["customers"].add(customer_id)
        row["list_vnd"] += item.unit_price_vnd * item.quantity
        row["revenue_vnd"] += item.amount_vnd
    names = {s.id: s for s in session.execute(select(Service).where(Service.id.in_(list(table))))
             .scalars()} if table else {}
    rows = [{"service_id": sid, "code": names[sid].code if sid in names else None,
             "service_name": names[sid].name if sid in names else "?",
             "category": names[sid].category if sid in names else None, "services": r["services"],
             "customers": len(r["customers"]), "list_vnd": r["list_vnd"],
             "discount_vnd": r["list_vnd"] - r["revenue_vnd"], "revenue_vnd": r["revenue_vnd"]}
            for sid, r in table.items()]
    rows.sort(key=lambda r: (-r["revenue_vnd"], r["service_name"]))
    return {"start_day": start_day, "end_day": end_day, "rows": rows,
            "total_vnd": sum(r["revenue_vnd"] for r in rows), "services": sum(r["services"] for r in rows),
            "customers": len(set().union(*(t["customers"] for t in table.values()))) if table else 0}
