"""Manager dashboards: schedule fill rate (utilization) and basic KPIs per employee."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.models import Booking, Customer, Employee, EmployeeSkill, Shift
from spa.services import feedback, permissions, workplaces
from spa.services.commissions import _charged
from spa.tenancy import TenantContext, load_branch

# Bookings that actually take (or took) the employee's time.
OCCUPYING = ("held", "confirmed", "checked_in", "completed")
SHOWED_UP = ("checked_in", "completed")
REPORT_ROLES = ("owner", "manager", "marketing", "accountant")


def _minutes(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() // 60))


def _pct(part: float, whole: float) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def utilization(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """How full each employee's schedule is, overall and by local hour of day.

    capacity = planned shift minutes; booked = minutes of occupying bookings
    inside those shifts (service time plus cleanup buffer). Empty hours show
    where to push promotions or telesale effort. Only people who can be booked
    (at least one service in their skill matrix) count: a receptionist's shift
    is not free treatment time.
    """
    ctx = permissions.require(session, ctx, "reports.view")
    branch = load_branch(session, ctx, branch_id)
    tz = timeutil.zone(branch.timezone)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    now = timeutil.now()

    employees = {
        e.id: e
        for e in session.execute(
            select(Employee).where(Employee.organization_id == ctx.organization_id, workplaces.works_at(branch_id),
                                   Employee.id.in_(select(EmployeeSkill.employee_id)))
        ).scalars()
    }
    shifts = session.execute(
        select(Shift).where(Shift.branch_id == branch_id, Shift.status == "planned",
                            Shift.start_at < end, Shift.end_at > start)
    ).scalars().all()
    bookings = session.execute(
        select(Booking).where(Booking.branch_id == branch_id, Booking.status.in_(OCCUPYING),
                              Booking.start_at < end, Booking.block_end_at > start)
    ).scalars().all()
    bookings = [b for b in bookings if not (b.status == "held" and b.hold_expires_at and b.hold_expires_at <= now)]

    per_employee: dict[str, dict[str, int]] = defaultdict(lambda: {"capacity": 0, "booked": 0, "bookings": 0})
    per_hour: dict[int, dict[str, int]] = defaultdict(lambda: {"capacity": 0, "booked": 0})
    shifts_by_employee: dict[str, list[Shift]] = defaultdict(list)

    for shift in shifts:
        if shift.employee_id not in employees:
            continue
        s, e = max(shift.start_at, start), min(shift.end_at, end)
        shifts_by_employee[shift.employee_id].append(shift)
        per_employee[shift.employee_id]["capacity"] += _minutes(s, e)
        _spread_by_hour(per_hour, s, e, tz, "capacity")

    for booking in bookings:
        if booking.employee_id not in employees:
            continue
        stats = per_employee[booking.employee_id]
        stats["bookings"] += 1
        for shift in shifts_by_employee.get(booking.employee_id, []):
            s = max(booking.start_at, shift.start_at, start)
            e = min(booking.block_end_at, shift.end_at, end)
            if e > s:
                stats["booked"] += _minutes(s, e)
                _spread_by_hour(per_hour, s, e, tz, "booked")

    rows = []
    for employee_id, stats in per_employee.items():
        employee = employees.get(employee_id)
        if employee is None:
            continue
        rows.append({
            "employee_id": employee_id,
            "full_name": employee.full_name,
            "department": employee.department,
            "shift_minutes": stats["capacity"],
            "booked_minutes": stats["booked"],
            "free_minutes": max(0, stats["capacity"] - stats["booked"]),
            "bookings": stats["bookings"],
            "utilization_pct": _pct(stats["booked"], stats["capacity"]),
        })
    rows.sort(key=lambda r: (r["utilization_pct"] is None, -(r["utilization_pct"] or 0), r["full_name"]))
    total_capacity = sum(r["shift_minutes"] for r in rows)
    total_booked = sum(r["booked_minutes"] for r in rows)
    return {
        "branch_id": branch_id,
        "start_day": start_day,
        "end_day": end_day,
        "shift_minutes": total_capacity,
        "booked_minutes": total_booked,
        "utilization_pct": _pct(total_booked, total_capacity),
        "employees": rows,
        "by_hour": [
            {
                "hour": hour,
                "shift_minutes": per_hour[hour]["capacity"],
                "booked_minutes": per_hour[hour]["booked"],
                "utilization_pct": _pct(per_hour[hour]["booked"], per_hour[hour]["capacity"]),
            }
            for hour in sorted(per_hour)
        ],
    }


def _spread_by_hour(buckets: dict, start: datetime, end: datetime, tz, field: str) -> None:
    cursor = start
    while cursor < end:
        local = cursor.astimezone(tz)
        next_hour = (local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).astimezone(cursor.tzinfo)
        chunk_end = min(next_hour, end)
        buckets[local.hour][field] += _minutes(cursor, chunk_end)
        cursor = chunk_end


def kpi(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """Per-employee KPIs for a period (bookings by service date, sales by creation date)."""
    ctx = permissions.require(session, ctx, "reports.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    now = timeutil.now()
    employees = {
        e.id: e
        for e in session.execute(
            select(Employee).where(Employee.organization_id == ctx.organization_id, workplaces.works_at(branch_id))
        ).scalars()
    }

    # Performers (technicians, doctors): work done on bookings scheduled in the period.
    performed = session.execute(
        select(Booking).where(Booking.branch_id == branch_id, Booking.start_at >= start, Booking.start_at < end)
    ).scalars().all()
    perf: dict[str, dict] = defaultdict(lambda: {"completed": 0, "revenue_vnd": 0, "no_show": 0, "cancelled": 0, "customers": set()})
    for b in performed:
        row = perf[b.employee_id]
        if b.status == "completed":
            row["completed"] += 1
            row["revenue_vnd"] += _charged(b)
            row["customers"].add(b.customer_id)
        elif b.status == "no_show":
            row["no_show"] += 1
        elif b.status == "cancelled":
            row["cancelled"] += 1

    # Returning customers: completed with this employee before, and again in the period.
    repeat_counts = {
        (emp, cust): count
        for emp, cust, count in session.execute(
            select(Booking.employee_id, Booking.customer_id, func.count())
            .where(Booking.branch_id == branch_id, Booking.status == "completed", Booking.start_at < end)
            .group_by(Booking.employee_id, Booking.customer_id)
        ).all()
    }

    performers = []
    for employee_id, row in perf.items():
        employee = employees.get(employee_id)
        if employee is None:
            continue
        customers = row["customers"]
        returning = sum(1 for c in customers if repeat_counts.get((employee_id, c), 0) >= 2)
        performers.append({
            "employee_id": employee_id,
            "full_name": employee.full_name,
            "department": employee.department,
            "completed": row["completed"],
            "revenue_vnd": row["revenue_vnd"],
            "no_show": row["no_show"],
            "cancelled": row["cancelled"],
            "unique_customers": len(customers),
            "returning_customers": returning,
            "returning_rate_pct": _pct(returning, len(customers)),
        })
    scores = feedback.employee_scores(session, branch_id, start, end)
    for row in performers:
        count, average = scores.get(row["employee_id"], (0, None))
        row["ratings"], row["rating_avg"] = count, average
    performers.sort(key=lambda r: -r["revenue_vnd"])

    # Sales (telesale, reception, AI agent later): bookings they created in the period.
    sold = session.execute(
        select(Booking).where(Booking.branch_id == branch_id, Booking.sales_employee_id.is_not(None),
                              Booking.created_at >= start, Booking.created_at < end)
    ).scalars().all()
    sales: dict[str, dict] = defaultdict(lambda: {"bookings": 0, "showed_up": 0, "no_show": 0, "cancelled": 0, "revenue_vnd": 0})
    for b in sold:
        row = sales[b.sales_employee_id]
        row["bookings"] += 1
        if b.status in SHOWED_UP:
            row["showed_up"] += 1
        if b.status == "completed":
            row["revenue_vnd"] += _charged(b)
        elif b.status == "no_show":
            row["no_show"] += 1
        elif b.status in ("cancelled", "expired"):
            row["cancelled"] += 1
    sellers = []
    for employee_id, row in sales.items():
        employee = employees.get(employee_id)
        if employee is None:
            continue
        sellers.append({
            "employee_id": employee_id,
            "full_name": employee.full_name,
            "department": employee.department,
            **row,
            "show_up_rate_pct": _pct(row["showed_up"], row["showed_up"] + row["no_show"]),
        })
    sellers.sort(key=lambda r: -r["bookings"])

    # Channels: where bookings came from (created in the period).
    by_channel: dict[str, dict] = defaultdict(lambda: {"bookings": 0, "completed": 0, "revenue_vnd": 0})
    for b in session.execute(
        select(Booking).where(Booking.branch_id == branch_id, Booking.created_at >= start, Booking.created_at < end)
    ).scalars():
        row = by_channel[b.channel]
        row["bookings"] += 1
        if b.status == "completed":
            row["completed"] += 1
            row["revenue_vnd"] += _charged(b)
    new_customers = dict(
        session.execute(
            select(Customer.source, func.count())
            .where(Customer.organization_id == ctx.organization_id, Customer.created_at >= start, Customer.created_at < end)
            .group_by(Customer.source)
        ).all()
    )

    return {
        "branch_id": branch_id,
        "start_day": start_day,
        "end_day": end_day,
        "generated_at": now,
        "performers": performers,
        "sales": sellers,
        "channels": [{"channel": k, **v} for k, v in sorted(by_channel.items())],
        "new_customers_by_source": new_customers,
    }


def ai_assistant(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """How the chat assistant performs: volume, handoffs, response time, bookings and revenue it brought."""
    from spa.models import Conversation, Message

    ctx = permissions.require(session, ctx, "reports.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)

    conversations = session.execute(
        select(Conversation).where(Conversation.branch_id == branch_id, Conversation.created_at >= start,
                                   Conversation.created_at < end)
    ).scalars().all()
    ids = [c.id for c in conversations]
    messages = session.execute(
        select(Message).where(Message.conversation_id.in_(ids)).order_by(Message.conversation_id, Message.seq)
    ).scalars().all() if ids else []

    first_in: dict[str, datetime] = {}
    first_reply: dict[str, datetime] = {}
    ai_replies = 0
    handoffs: dict[str, int] = defaultdict(int)
    for m in messages:
        if m.direction == "in":
            first_in.setdefault(m.conversation_id, m.created_at)
        elif m.conversation_id in first_in:
            first_reply.setdefault(m.conversation_id, m.created_at)
        if m.sender_type == "ai":
            ai_replies += 1
            reason = json.loads(m.meta_json or "{}").get("handoff")
            if reason:
                handoffs[reason] += 1
    waits = sorted((first_reply[c] - first_in[c]).total_seconds() for c in first_reply)

    ai_bookings = session.execute(
        select(Booking).where(Booking.branch_id == branch_id, Booking.conversation_id.is_not(None),
                              Booking.created_at >= start, Booking.created_at < end)
    ).scalars().all()
    confirmed = [b for b in ai_bookings if b.status in ("confirmed", "checked_in", "completed", "no_show")]
    completed = [b for b in ai_bookings if b.status == "completed"]
    by_channel: dict[str, int] = defaultdict(int)
    for c in conversations:
        by_channel[c.channel] += 1
    handed_off = sum(handoffs.values())

    return {
        "branch_id": branch_id,
        "start_day": start_day,
        "end_day": end_day,
        "conversations": len(conversations),
        "conversations_by_channel": dict(by_channel),
        "ai_replies": ai_replies,
        "handoffs": handed_off,
        "handoffs_by_reason": dict(handoffs),
        "handoff_rate_pct": _pct(handed_off, len(conversations)),
        "median_first_response_seconds": waits[len(waits) // 2] if waits else None,
        "bookings_held": len(ai_bookings),
        "bookings_confirmed": len(confirmed),
        "bookings_completed": len(completed),
        "no_show": sum(1 for b in ai_bookings if b.status == "no_show"),
        "revenue_vnd": sum(_charged(b) for b in completed),
        "conversation_to_booking_pct": _pct(len({b.conversation_id for b in confirmed}), len(conversations)),
    }
