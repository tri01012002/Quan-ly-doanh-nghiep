"""Where customers come from and what they cost (test sheet TC-006-03, TC-007-02).

Reach, visits and advertising cost are typed in from each platform's report. Everything after that (leads, bookings,
visits, revenue) is counted from the CRM, so the revenue can be traced to receipts.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Booking, ChannelMetric, Conversation, Customer, Payment
from spa.models.crm import LEAD_SOURCES
from spa.services import customers, permissions
from spa.tenancy import TenantContext


def _month(month: str) -> tuple[date, date]:
    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month):
        raise InvalidRequest("Month must look like 2027-01", code="invalid_month")
    year, m = int(month[:4]), int(month[5:])
    first = date(year, m, 1)
    return first, date(year + (m == 12), m % 12 + 1, 1)


def save_metric(session: Session, ctx: TenantContext, *, month: str, source: str, reach: int, visits: int, cost_vnd: int) -> None:
    permissions.require(session, ctx, "marketing.manage")
    _month(month)
    if source not in LEAD_SOURCES:
        raise InvalidRequest("Unknown source", code="invalid_source")
    row = session.execute(select(ChannelMetric).where(
        ChannelMetric.organization_id == ctx.organization_id, ChannelMetric.month == month,
        ChannelMetric.source == source)).scalar_one_or_none()
    if row is None:
        row = ChannelMetric(organization_id=ctx.organization_id, month=month, source=source)
        session.add(row)
    row.reach, row.visits, row.cost_vnd = reach, visits, cost_vnd
    row.updated_by_user_id, row.updated_at = ctx.user_id, timeutil.now()
    session.commit()


def report(session: Session, ctx: TenantContext, month: str) -> dict:
    """Customers first seen in the month, by source, campaign, country and language, and what became of them."""
    permissions.require(session, ctx, "customers.view")
    ctx.require("owner", "manager", "marketing", "telesale", "receptionist", "accountant")
    first, after = _month(month)
    start, _ = timeutil.day_bounds(first, "Asia/Ho_Chi_Minh")
    end, _ = timeutil.day_bounds(after, "Asia/Ho_Chi_Minh")
    new = session.execute(select(Customer).where(customers.visible_condition(session, ctx), Customer.created_at >= start,
                                                 Customer.created_at < end)).scalars().all()
    ids = [c.id for c in new]
    booked, came, paid = set(), set(), defaultdict(int)
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for cid, status in session.execute(select(Booking.customer_id, Booking.status).where(
                Booking.customer_id.in_(part), Booking.status.in_(("confirmed", "checked_in", "completed", "no_show")))):
            booked.add(cid)
            if status == "completed":
                came.add(cid)
        for cid, kind, total in session.execute(select(Payment.customer_id, Payment.kind, func.sum(Payment.amount_vnd)).where(
                Payment.customer_id.in_(part), Payment.voided_at.is_(None)).group_by(Payment.customer_id, Payment.kind)):
            paid[cid] += total if kind == "payment" else -total

    def group(of) -> list[dict]:
        rows: dict[str, dict] = {}
        for c in new:
            r = rows.setdefault(of(c), {"key": of(c), "leads": 0, "booked": 0, "came": 0, "declined": 0, "revenue_vnd": 0})
            r["leads"] += 1
            r["booked"] += c.id in booked
            r["came"] += c.id in came
            r["declined"] += c.lead_status == "declined"
            r["revenue_vnd"] += paid.get(c.id, 0)
        return sorted(rows.values(), key=lambda r: (-r["leads"], str(r["key"])))

    metrics = {m.source: m for m in session.execute(select(ChannelMetric).where(
        ChannelMetric.organization_id == ctx.organization_id, ChannelMetric.month == month)).scalars()}
    channels = {r["key"]: r for r in group(lambda c: c.source)}
    for source in metrics:
        channels.setdefault(source, {"key": source, "leads": 0, "booked": 0, "came": 0, "declined": 0, "revenue_vnd": 0})
    for source, r in channels.items():
        m = metrics.get(source)
        cost = m.cost_vnd if m else 0
        r.update(reach=m.reach if m else 0, visits=m.visits if m else 0, cost_vnd=cost,
                 cost_per_lead_vnd=cost // r["leads"] if cost and r["leads"] else None,
                 revenue_per_cost=round(r["revenue_vnd"] / cost, 1) if cost else None)
    chats = dict(session.execute(select(Conversation.channel, func.count()).where(
        Conversation.organization_id == ctx.organization_id, Conversation.created_at >= start,
        Conversation.created_at < end).group_by(Conversation.channel)).all())
    rows = sorted(channels.values(), key=lambda r: (-r["leads"], -r["cost_vnd"]))
    return {
        "month": month, "sources": rows, "campaigns": [r for r in group(lambda c: c.campaign or "") if r["key"]],
        "countries": group(lambda c: c.country or "VN"), "languages": group(lambda c: c.language or "vi"),
        "statuses": {s: sum(1 for c in new if c.lead_status == s) for s in customers.STATUS_LABELS},
        "conversations": chats, "can_edit": permissions.has(session, ctx, "marketing.manage"),
        "totals": {k: sum(r[k] for r in rows) for k in ("leads", "booked", "came", "declined", "revenue_vnd", "cost_vnd",
                                                       "reach", "visits")},
    }
