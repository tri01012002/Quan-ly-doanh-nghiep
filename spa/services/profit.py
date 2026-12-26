"""Business results (phase 3 of accounting): profit and loss for any period, broken down by service, by the
person who did the work and by customer source, quote conversion, and weak spots found by rules.

Revenue is the work done in the period (completed bookings not part of a plan + plan lines marked done),
not the money collected: collected money is on the cashier page. Costs:
- materials: what the standard usage (and manual use for a patient) took from stock for that work;
- lab work received in the period;
- commission of the bookings done (live rates), the whole commission the work earns once paid in full (with
  commission on payment the statement spreads it over the months the money comes in), split by who earns it: the
  doctor or technician who did the work, the assistant who helped, the consultant, the referrer, the CTV;
- operating expenses (not supplier payments: the goods are the cost), spread by day over the month they
  belong to, plus fixed monthly costs not paid yet (estimated);
- stock losses: count shortages and write-offs.

Weak spots are deterministic rules with the numbers behind them and likely causes, so the owner can check
them; nothing here needs the AI.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import (
    Booking,
    Branch,
    Customer,
    Employee,
    Expense,
    LabOrder,
    Payment,
    RecurringExpense,
    Service,
    StockMovement,
    TreatmentPlan,
    TreatmentPlanItem,
)
from spa.models.commission import COMMISSION_ROLES
from spa.models.feedback import BookingRating
from spa.services import commissions, reports
from spa.services import permissions
from spa.tenancy import TenantContext, load_branch

# Commission lines in the per-service profit: price − materials − lab − each of these.
COMMISSION_TEXT = {"performer": "hoa hồng bác sĩ / KTV", "assistant": "hoa hồng phụ tá",
                   "seller": "hoa hồng tư vấn", "referrer": "hoa hồng giới thiệu", "collaborator": "hoa hồng CTV"}

VIEWERS = ("owner", "manager", "accountant")
MAX_DAYS = 366
FIXED_CATEGORIES = ("rent", "salary", "utilities")
SOURCE_LABELS = {
    "facebook": "Facebook", "instagram": "Instagram", "tiktok": "TikTok", "zalo": "Zalo", "google": "Google",
    "website": "Website", "referral": "Người quen giới thiệu", "walk_in": "Khách vãng lai", "phone": "Gọi điện",
    "other": "Khác",
}

# Thresholds of the weak-spot rules (the README lists them).
LOW_MARGIN_PCT = 20
REVENUE_DROP_PCT = 15
DISCOUNT_PCT = 10
CONVERSION_PCT = 50
CONVERSION_GAP = 25
UTILIZATION_PCT = 50
NO_SHOW_PCT = 10
LOSS_PCT = 5
LOW_RATING = 4.0
FIXED_SHARE_PCT = 60
OVERDUE_SHARE_PCT = 10


def _pct(part: float, whole: float) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def _days_in_month(year: int, month: int) -> int:
    return ((date(year, month, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day


def _share(period: str, start_day: date, end_day: date) -> float:
    """Part of a month (YYYY-MM) that falls inside the range."""
    year, month = int(period[:4]), int(period[5:7])
    first = date(year, month, 1)
    last = date(year, month, _days_in_month(year, month))
    overlap = (min(last, end_day) - max(first, start_day)).days + 1
    return max(overlap, 0) / _days_in_month(year, month)


def _months(start_day: date, end_day: date) -> list[str]:
    out, day = [], start_day.replace(day=1)
    while day <= end_day:
        out.append(f"{day.year:04d}-{day.month:02d}")
        day = (day + timedelta(days=32)).replace(day=1)
    return out


# ------------------------------------------------------------------ the figures of one period


def _work(session: Session, branch: Branch, start, end) -> tuple[list[dict], list[Booking]]:
    """Every piece of work done in [start, end): one row per unlinked booking and per plan line done."""
    linked = {b for (b,) in session.execute(select(TreatmentPlanItem.booking_id).where(
        TreatmentPlanItem.booking_id.is_not(None)))}
    bookings = session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.status == "completed", Booking.start_at >= start,
        Booking.start_at < end)).scalars().all()
    rows = []
    for b in bookings:
        if b.id in linked:
            continue
        amount = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
        rows.append({"key": f"b:{b.id}", "booking_id": b.id, "plan_item_id": None, "service_id": b.service_id,
                     "employee_id": b.employee_id, "customer_id": b.customer_id, "at": b.start_at,
                     "revenue": amount, "list": max(b.price_vnd, amount), "discount": max(b.price_vnd - amount, 0)})
    items = session.execute(select(TreatmentPlanItem, TreatmentPlan).join(
        TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
        TreatmentPlan.branch_id == branch.id, TreatmentPlanItem.status == "done",
        TreatmentPlanItem.done_at >= start, TreatmentPlanItem.done_at < end)).all()
    for item, plan in items:
        rows.append({"key": f"i:{item.id}", "booking_id": item.booking_id, "plan_item_id": item.id,
                     "service_id": item.service_id, "employee_id": item.employee_id or plan.doctor_employee_id,
                     "customer_id": plan.customer_id, "at": item.done_at, "revenue": item.amount_vnd,
                     "list": item.unit_price_vnd * item.quantity, "discount": item.discount_vnd})
    # Bookings whose commission counts: every completed booking of the period (linked ones carry the plan price).
    return rows, bookings


def _figures(session: Session, branch: Branch, start_day: date, end_day: date) -> dict:
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    rows, bookings = _work(session, branch, start, end)
    by_key = {r["key"]: r for r in rows}
    by_booking = {r["booking_id"]: r for r in rows if r["booking_id"]}
    by_item = {r["plan_item_id"]: r for r in rows if r["plan_item_id"]}
    for r in rows:
        r.update(materials=0, lab=0, commission=0, **{f"commission_{role}": 0 for role in COMMISSION_ROLES})

    # Materials taken for the work (net of what was put back); manual use for nobody; stock losses.
    unallocated_materials, stock_loss = 0, 0
    for m in session.execute(select(StockMovement).where(
            StockMovement.branch_id == branch.id, StockMovement.at >= start, StockMovement.at < end,
            StockMovement.kind.in_(("use", "return", "adjust")))).scalars():
        signed = m.cost_vnd if m.quantity_milli < 0 else -m.cost_vnd
        if m.kind == "adjust":
            stock_loss += signed
            continue
        row = by_item.get(m.plan_item_id) if m.plan_item_id else by_booking.get(m.booking_id) if m.booking_id else None
        if row is None:
            # Usage of work outside the period (a plan line done earlier, undone now) or use with no service.
            unallocated_materials += signed
        else:
            row["materials"] += signed

    # Lab work counts with the treatment it was made for: in the period the plan line is done, or, with no
    # plan line, when it is fitted (a crown received in December and fitted in January is January's cost).
    # Received and not used yet is work in progress, not a cost. A piece sent back for a remake counts
    # when it was received: the clinic paid for it and it was not used.
    unallocated_lab, lab_waiting = 0, 0
    labs = session.execute(select(LabOrder, TreatmentPlanItem.status).outerjoin(
        TreatmentPlanItem, TreatmentPlanItem.id == LabOrder.plan_item_id).where(
        LabOrder.branch_id == branch.id, LabOrder.received_at.is_not(None),
        LabOrder.status != "cancelled")).all()
    for lab, item_status in labs:
        if item_status == "done":
            row = by_item.get(lab.plan_item_id)
            if row is not None:
                row["lab"] += lab.cost_vnd
        elif lab.status == "remake" or item_status == "cancelled":
            # Not used: sent back, or the treatment was called off.
            if start <= lab.received_at < end:
                unallocated_lab += lab.cost_vnd
        elif item_status == "planned":
            lab_waiting += lab.cost_vnd
        elif lab.status == "fitted" and lab.fitted_at is not None:
            if start <= lab.fitted_at < end:
                unallocated_lab += lab.cost_vnd
        else:
            lab_waiting += lab.cost_vnd

    # Commission at the current rates, all of what the work earns (the monthly statement counts it as the
    # customer pays, and a closed month keeps its own figures).
    for line in commissions._live_lines(session, branch.organization_id, bookings):
        row = by_booking.get(line["booking_id"])
        if row is not None:
            row["commission"] += line["commission_vnd"]
            row[f"commission_{line['role']}"] += line["commission_vnd"]

    # Operating expenses spread over their month, and fixed costs of those months not paid yet.
    expenses_by_category: dict[str, float] = defaultdict(float)
    for e in session.execute(select(Expense).where(
            Expense.branch_id == branch.id, Expense.voided_at.is_(None), Expense.category != "supplier",
            Expense.period.in_(_months(start_day, end_day)))).scalars():
        expenses_by_category[e.category] += e.amount_vnd * _share(e.period, start_day, end_day)
    estimated: list[dict] = []
    recurring = session.execute(select(RecurringExpense).where(RecurringExpense.branch_id == branch.id,
                                                               RecurringExpense.is_active.is_(True))).scalars().all()
    if recurring:
        paid = {(rid, p) for rid, p in session.execute(select(Expense.recurring_id, Expense.period).where(
            Expense.recurring_id.in_([r.id for r in recurring]), Expense.voided_at.is_(None)))}
        # Estimate from the first month it was paid (or this month, if never): nothing is known before.
        today = timeutil.local_today(branch.timezone)
        this_month = f"{today.year:04d}-{today.month:02d}"
        first_paid: dict[str, str] = {}
        for rid, month in paid:
            first_paid[rid] = min(first_paid.get(rid, month), month)
        for month in _months(start_day, end_day):
            for r in recurring:
                if month < min(first_paid.get(r.id, this_month), this_month) or month > this_month:
                    continue
                if (r.id, month) not in paid:
                    amount = r.amount_vnd * _share(month, start_day, end_day)
                    expenses_by_category[r.category] += amount
                    estimated.append({"name": r.name, "month": month, "amount_vnd": round(amount)})
    expenses_by_category = {k: round(v) for k, v in expenses_by_category.items()}

    revenue = sum(r["revenue"] for r in rows)
    materials = sum(r["materials"] for r in rows) + unallocated_materials
    lab = sum(r["lab"] for r in rows) + unallocated_lab
    commission = sum(r["commission"] for r in rows)
    commission_by_role = {f"commission_{role}_vnd": sum(r[f"commission_{role}"] for r in rows) for role in COMMISSION_ROLES}
    gross = revenue - materials - lab - commission
    opex = sum(expenses_by_category.values())
    net = gross - opex - stock_loss
    statuses = Counter(s for (s,) in session.execute(select(Booking.status).where(
        Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end)))
    collected = session.execute(select(func.coalesce(func.sum(Payment.amount_vnd), 0)).where(
        Payment.branch_id == branch.id, Payment.voided_at.is_(None), Payment.kind == "payment",
        Payment.received_at >= start, Payment.received_at < end)).scalar_one()
    refunded = session.execute(select(func.coalesce(func.sum(Payment.amount_vnd), 0)).where(
        Payment.branch_id == branch.id, Payment.voided_at.is_(None), Payment.kind == "refund",
        Payment.received_at >= start, Payment.received_at < end)).scalar_one()
    return {
        "start_day": start_day, "end_day": end_day, "rows": rows, "by_key": by_key,
        "revenue_vnd": revenue, "list_vnd": sum(r["list"] for r in rows), "discount_vnd": sum(r["discount"] for r in rows),
        "materials_vnd": materials, "unallocated_materials_vnd": unallocated_materials, "lab_vnd": lab,
        "unallocated_lab_vnd": unallocated_lab, "lab_waiting_vnd": lab_waiting, "commission_vnd": commission, **commission_by_role, "gross_profit_vnd": gross,
        "gross_margin_pct": _pct(gross, revenue), "expenses_vnd": opex, "expenses_by_category": expenses_by_category,
        "estimated_fixed": estimated, "stock_loss_vnd": stock_loss, "net_profit_vnd": net,
        "net_margin_pct": _pct(net, revenue), "jobs": len(rows), "collected_vnd": int(collected) - int(refunded),
        "completed": statuses.get("completed", 0), "no_show": statuses.get("no_show", 0),
        "cancelled": statuses.get("cancelled", 0),
    }


def _summary(f: dict) -> dict:
    return {k: v for k, v in f.items() if k not in ("rows", "by_key")}


# ------------------------------------------------------------------ breakdowns


def _group(rows: list[dict], key: str) -> dict[str | None, dict]:
    out: dict[str | None, dict] = defaultdict(lambda: {"jobs": 0, "revenue_vnd": 0, "list_vnd": 0, "discount_vnd": 0,
                                                       "materials_vnd": 0, "lab_vnd": 0, "commission_vnd": 0,
                                                       **{f"commission_{role}_vnd": 0 for role in COMMISSION_ROLES},
                                                       "customers": set()})
    for r in rows:
        g = out[r[key]]
        g["jobs"] += 1
        g["revenue_vnd"] += r["revenue"]
        g["list_vnd"] += r["list"]
        g["discount_vnd"] += r["discount"]
        g["materials_vnd"] += r["materials"]
        g["lab_vnd"] += r["lab"]
        g["commission_vnd"] += r["commission"]
        for role in COMMISSION_ROLES:
            g[f"commission_{role}_vnd"] += r[f"commission_{role}"]
        g["customers"].add(r["customer_id"])
    for g in out.values():
        g["gross_profit_vnd"] = g["revenue_vnd"] - g["materials_vnd"] - g["lab_vnd"] - g["commission_vnd"]
        g["margin_pct"] = _pct(g["gross_profit_vnd"], g["revenue_vnd"])
        g["discount_pct"] = _pct(g["discount_vnd"], g["list_vnd"])
        g["customers"] = len(g["customers"])
    return out


def _ratings(session: Session, branch: Branch, start, end, column) -> dict[str, dict]:
    rows = session.execute(select(column, func.avg(BookingRating.rating), func.count(BookingRating.id)).join(
        Booking, Booking.id == BookingRating.booking_id).where(
        BookingRating.branch_id == branch.id, BookingRating.rating.is_not(None), Booking.start_at >= start,
        Booking.start_at < end).group_by(column)).all()
    return {k: {"rating_avg": round(float(avg), 1), "ratings": n} for k, avg, n in rows}


def _quotes(session: Session, branch: Branch, start, end) -> dict:
    """Treatment plans (quotes) made in the period and what became of them."""
    plans = session.execute(select(TreatmentPlan).where(TreatmentPlan.branch_id == branch.id,
                                                        TreatmentPlan.created_at >= start,
                                                        TreatmentPlan.created_at < end)).scalars().all()
    if not plans:
        return {"made": 0, "won": 0, "lost": 0, "waiting": 0, "conversion_pct": None, "won_vnd": 0, "lost_vnd": 0,
                "waiting_vnd": 0, "reasons": [], "by_doctor": {}, "waiting_list": []}
    items = session.execute(select(TreatmentPlanItem).where(
        TreatmentPlanItem.plan_id.in_([p.id for p in plans]))).scalars().all()
    # Value quoted: every line, cancelled ones included (a declined quote has all its lines cancelled).
    quoted: dict[str, int] = defaultdict(int)
    done: set[str] = set()
    for i in items:
        quoted[i.plan_id] += i.amount_vnd
        if i.status == "done":
            done.add(i.plan_id)
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({p.customer_id for p in plans}))).all())
    out = {"made": len(plans), "won": 0, "lost": 0, "waiting": 0, "won_vnd": 0, "lost_vnd": 0, "waiting_vnd": 0}
    reasons: Counter = Counter()
    by_doctor: dict[str | None, Counter] = defaultdict(Counter)
    waiting_list = []
    today = timeutil.now()
    for p in plans:
        if p.status in ("accepted", "completed") or p.id in done:
            state = "won"
        elif p.status == "cancelled":
            state = "lost"
            reasons[(p.cancel_reason or "Không ghi lý do").strip()] += 1
        else:
            state = "waiting"
            waiting_list.append({"plan_id": p.id, "customer_id": p.customer_id, "customer_name": customers.get(p.customer_id),
                                 "title": p.title, "value_vnd": quoted[p.id],
                                 "age_days": (today - p.created_at).days})
        out[state] += 1
        out[f"{state}_vnd"] += quoted[p.id]
        by_doctor[p.doctor_employee_id][state] += 1
    decided = out["won"] + out["lost"]
    out["conversion_pct"] = _pct(out["won"], decided)
    out["reasons"] = [{"reason": r, "count": n} for r, n in reasons.most_common(5)]
    out["by_doctor"] = {k: {"won": c["won"], "lost": c["lost"], "waiting": c["waiting"],
                            "conversion_pct": _pct(c["won"], c["won"] + c["lost"])} for k, c in by_doctor.items()}
    out["waiting_list"] = sorted(waiting_list, key=lambda w: -w["value_vnd"])[:10]
    return out


def _sources(session: Session, branch: Branch, f: dict, start, end) -> list[dict]:
    rows = f["rows"]
    ids = {r["customer_id"] for r in rows}
    info = {c.id: c for c in session.execute(select(Customer).where(Customer.id.in_(ids))).scalars()} if ids else {}
    # New customer: the first work ever done for them falls in the period.
    seen_before = {c for (c,) in session.execute(select(Booking.customer_id).where(
        Booking.branch_id == branch.id, Booking.status == "completed", Booking.start_at < start,
        Booking.customer_id.in_(ids)))} | {c for (c,) in session.execute(
        select(TreatmentPlan.customer_id).join(TreatmentPlanItem, TreatmentPlanItem.plan_id == TreatmentPlan.id).where(
            TreatmentPlan.branch_id == branch.id, TreatmentPlanItem.status == "done", TreatmentPlanItem.done_at < start,
            TreatmentPlan.customer_id.in_(ids)))}
    out: dict[str, dict] = defaultdict(lambda: {"revenue_vnd": 0, "jobs": 0, "customers": set(), "new_customers": set(),
                                                  "new_revenue_vnd": 0})
    for r in rows:
        c = info.get(r["customer_id"])
        source = c.source if c else "other"
        g = out[source]
        g["revenue_vnd"] += r["revenue"]
        g["jobs"] += 1
        g["customers"].add(r["customer_id"])
        if r["customer_id"] not in seen_before:
            g["new_customers"].add(r["customer_id"])
            g["new_revenue_vnd"] += r["revenue"]
    result = []
    for source, g in out.items():
        result.append({"source": source, "label": SOURCE_LABELS.get(source, source), "revenue_vnd": g["revenue_vnd"],
                       "jobs": g["jobs"], "customers": len(g["customers"]), "new_customers": len(g["new_customers"]),
                       "new_revenue_vnd": g["new_revenue_vnd"],
                       "revenue_per_customer_vnd": g["revenue_vnd"] // max(len(g["customers"]), 1)})
    result.sort(key=lambda r: -r["revenue_vnd"])
    return result


def _names(session: Session, model, ids) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    column = model.full_name if hasattr(model, "full_name") else model.name
    return dict(session.execute(select(model.id, column).where(model.id.in_(ids))).all())


# ------------------------------------------------------------------ weak spots


def _finding(severity: str, area: str, title: str, detail: str, causes: list[str], actions: list[str],
             link: str | None = None) -> dict:
    return {"severity": severity, "area": area, "title": title, "detail": detail, "causes": causes,
            "actions": actions, "link": link}


def _vnd(n: float) -> str:
    return f"{round(n):,}".replace(",", ".") + "đ"


def _upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def _p(value: float | None) -> str:
    """12.5 -> "12,5" (Vietnamese decimal comma)."""
    return f"{value:g}".replace(".", ",") if value is not None else "?"


def weak_spots(cur: dict, prev: dict, services: list[dict], people: list[dict], quotes: dict, util: dict | None,
               sources: list[dict], debts: dict | None) -> list[dict]:
    found: list[dict] = []
    revenue = cur["revenue_vnd"]

    if revenue and cur["net_profit_vnd"] < 0:
        costs = {"Vật tư": cur["materials_vnd"], "Labo": cur["lab_vnd"],
                 **{_upper_first(COMMISSION_TEXT[role]): cur[f"commission_{role}_vnd"] for role in COMMISSION_ROLES},
                 "Chi phí vận hành": cur["expenses_vnd"], "Hao hụt kho": cur["stock_loss_vnd"]}
        top = sorted(costs.items(), key=lambda kv: -kv[1])[:3]
        found.append(_finding(
            "high", "overall", "Kỳ này đang lỗ",
            f"Doanh thu {_vnd(revenue)}, lỗ {_vnd(-cur['net_profit_vnd'])}.",
            [f"{name} chiếm {_p(_pct(v, revenue))}% doanh thu" for name, v in top if v > 0],
            ["Xem các dịch vụ biên thấp bên dưới", "Xem chi phí cố định so với điểm hòa vốn"]))
    elif not revenue and cur["expenses_vnd"]:
        found.append(_finding("high", "overall", "Có chi phí nhưng chưa có doanh thu",
                              f"Chi phí vận hành {_vnd(cur['expenses_vnd'])}.", [], ["Kiểm tra lịch hẹn và việc đánh dấu hoàn thành"]))

    if prev["revenue_vnd"] and revenue < prev["revenue_vnd"] * (1 - REVENUE_DROP_PCT / 100):
        drop = prev["revenue_vnd"] - revenue
        causes = []
        if prev["completed"] and cur["completed"] < prev["completed"]:
            causes.append(f"Ít lịch hoàn thành hơn: {cur['completed']} so với {prev['completed']}")
        if cur["no_show"] > prev["no_show"]:
            causes.append(f"Khách không đến tăng: {cur['no_show']} so với {prev['no_show']}")
        prev_by_service = {s["service_id"]: s["revenue_vnd"] for s in prev.get("services", [])}
        changes = sorted(((s["name"], s["revenue_vnd"] - prev_by_service.get(s["service_id"], 0)) for s in services),
                         key=lambda x: x[1])
        lost_services = {sid for sid in prev_by_service} - {s["service_id"] for s in services}
        for name, diff in changes[:2]:
            if diff < 0:
                causes.append(f"{name} giảm {_vnd(-diff)}")
        if lost_services:
            causes.append(f"{len(lost_services)} dịch vụ kỳ trước có doanh thu, kỳ này không có")
        if cur["discount_vnd"] > prev["discount_vnd"]:
            causes.append(f"Giảm giá tăng: {_vnd(cur['discount_vnd'])} so với {_vnd(prev['discount_vnd'])}")
        found.append(_finding(
            "high" if drop > prev["revenue_vnd"] * 0.3 else "medium", "revenue",
            f"Doanh thu giảm {_p(_pct(drop, prev['revenue_vnd']))}% so với kỳ trước",
            f"{_vnd(revenue)} so với {_vnd(prev['revenue_vnd'])}.", causes,
            ["Gọi lại khách đến hạn tái khám / bảo trì", "Đẩy ưu đãi vào giờ trống", "Theo dõi báo giá đang chờ"]))

    for s in services:
        if s["revenue_vnd"] <= 0 or s["margin_pct"] is None or s["margin_pct"] >= LOW_MARGIN_PCT:
            continue
        parts = {"vật tư": s["materials_vnd"], "labo": s["lab_vnd"],
                 **{COMMISSION_TEXT[role]: s[f"commission_{role}_vnd"] for role in COMMISSION_ROLES}}
        causes = [f"{_upper_first(k)} {_p(_pct(v, s['revenue_vnd']))}% giá thu" for k, v in sorted(parts.items(), key=lambda kv: -kv[1]) if v]
        if s["discount_pct"] and s["discount_pct"] >= DISCOUNT_PCT:
            causes.append(f"Giảm giá {_p(s['discount_pct'])}% so với giá niêm yết")
        found.append(_finding(
            "high" if s["margin_pct"] < 0 else "medium", "service",
            f"{s['name']}: {'lỗ' if s['margin_pct'] < 0 else 'biên lợi nhuận thấp'} ({_p(s['margin_pct'])}%)",
            f"{s['jobs']} lần, thu {_vnd(s['revenue_vnd'])}, lãi gộp {_vnd(s['gross_profit_vnd'])}.", causes,
            ["Xem lại giá bán hoặc giới hạn giảm giá", "Kiểm tra định mức vật tư và giá nhập", "Thương lượng giá labo / nhà cung cấp"],
            "norms"))

    if cur["list_vnd"] and _pct(cur["discount_vnd"], cur["list_vnd"]) >= DISCOUNT_PCT:
        givers = sorted((p for p in people if p["discount_pct"] and p["discount_pct"] >= DISCOUNT_PCT),
                        key=lambda p: -p["discount_vnd"])[:3]
        found.append(_finding(
            "medium", "discount", f"Giảm giá {_p(_pct(cur['discount_vnd'], cur['list_vnd']))}% doanh thu niêm yết",
            f"Tổng giảm {_vnd(cur['discount_vnd'])} trên {_vnd(cur['list_vnd'])}.",
            [f"{p['name']}: giảm {_p(p['discount_pct'])}% ({_vnd(p['discount_vnd'])})" for p in givers],
            ["Đặt mức giảm tối đa theo dịch vụ", "Giảm giá lớn cần quản lý duyệt (đã có cho kế hoạch điều trị)"]))

    decided = quotes["won"] + quotes["lost"]
    if decided >= 3 and quotes["conversion_pct"] is not None and quotes["conversion_pct"] < CONVERSION_PCT:
        found.append(_finding(
            "medium", "quotes", f"Tỷ lệ chốt báo giá thấp: {_p(quotes['conversion_pct'])}%",
            f"{quotes['won']} khách đồng ý, {quotes['lost']} từ chối ({_vnd(quotes['lost_vnd'])}).",
            [f"\"{r['reason']}\": {r['count']} lần" for r in quotes["reasons"][:3]],
            ["Giải thích kế hoạch kèm hình ảnh, chia trả góp", "Gọi lại khách đang cân nhắc trong 3 ngày"], "quotes"))
    rates = [(p, quotes["by_doctor"].get(p["employee_id"])) for p in people]
    rated = [(p, q) for p, q in rates if q and q["won"] + q["lost"] >= 3 and q["conversion_pct"] is not None]
    if len(rated) >= 2:
        best = max(q["conversion_pct"] for _, q in rated)
        for p, q in rated:
            if best - q["conversion_pct"] >= CONVERSION_GAP:
                found.append(_finding(
                    "medium", "quotes", f"{p['name']} chốt báo giá {_p(q['conversion_pct'])}%, người tốt nhất {_p(best)}%",
                    f"{q['won']} đồng ý, {q['lost']} từ chối.", [],
                    ["Cho ngồi cùng buổi tư vấn với người chốt tốt", "Dùng chung mẫu kế hoạch và bảng giá"], "quotes"))
    if quotes["waiting"]:
        found.append(_finding(
            "info", "quotes", f"{quotes['waiting']} báo giá đang chờ khách trả lời",
            f"Tổng {_vnd(quotes['waiting_vnd'])} có thể thành doanh thu.", [],
            ["Gọi lại theo danh sách báo giá chờ (giá trị lớn trước)"], "quotes"))

    if util and util.get("utilization_pct") is not None and util["shift_minutes"] >= 600 \
            and util["utilization_pct"] < UTILIZATION_PCT:
        quiet = [f"{h['hour']}h" for h in util["by_hour"] if h["shift_minutes"] >= 60 and (h["utilization_pct"] or 0) < 30]
        found.append(_finding(
            "medium", "capacity", f"Lịch làm mới lấp {_p(util['utilization_pct'])}% giờ làm",
            f"{util['booked_minutes'] // 60} giờ có khách trên {util['shift_minutes'] // 60} giờ ca.",
            [f"Giờ vắng: {', '.join(quiet[:6])}"] if quiet else [],
            ["Ưu đãi giờ vắng", "Bớt ca vào giờ vắng", "Nhắc khách đặt lịch tái khám"]))
    # One person idle while the others are busy (when everyone is idle, the line above says it).
    busy = util and util.get("utilization_pct") is not None and util["utilization_pct"] >= UTILIZATION_PCT
    for p in people if busy else []:
        if p.get("utilization_pct") is not None and p.get("shift_hours", 0) >= 20 and p["utilization_pct"] < 40:
            found.append(_finding(
                "medium", "capacity", f"{p['name']} chỉ có khách {_p(p['utilization_pct'])}% giờ làm",
                f"{_p(p['shift_hours'])} giờ ca, doanh thu {_vnd(p['revenue_vnd'])}.", [],
                ["Xếp khách mới cho người này", "Xem lại số ca"]))

    seen = cur["completed"] + cur["no_show"]
    if seen >= 10 and _pct(cur["no_show"], seen) >= NO_SHOW_PCT:
        found.append(_finding(
            "medium", "no_show", f"Khách không đến {_p(_pct(cur['no_show'], seen))}%",
            f"{cur['no_show']} lịch không đến trên {seen} lịch.", [],
            ["Nhắc lịch trước 1 ngày và 2 giờ (đã có, kiểm tra kênh gửi)", "Đặt cọc cho dịch vụ dài"]))

    material_base = cur["materials_vnd"] + max(cur["stock_loss_vnd"], 0)
    if cur["stock_loss_vnd"] > 200_000 and _pct(cur["stock_loss_vnd"], material_base) >= LOSS_PCT:
        found.append(_finding(
            "medium", "stock", f"Hao hụt kho {_vnd(cur['stock_loss_vnd'])}",
            f"Bằng {_p(_pct(cur['stock_loss_vnd'], material_base))}% vật tư đã dùng.",
            ["Kiểm kê thiếu, hàng hết hạn hoặc hỏng phải hủy"],
            ["Nhập hàng ít mà thường hơn với hàng có hạn ngắn", "Kiểm kê hằng tuần hàng đắt"], "stock"))

    for kind, rows in (("service", services), ("people", people)):
        for r in rows:
            if r.get("ratings", 0) >= 3 and r["rating_avg"] < LOW_RATING:
                found.append(_finding(
                    "medium", "rating", f"{r['name']}: khách chấm trung bình {_p(r['rating_avg'])}/5",
                    f"{r['ratings']} lượt đánh giá.", [], ["Đọc góp ý của khách ở mục Báo cáo", "Gọi lại khách chấm thấp"]))

    fixed = sum(v for k, v in cur["expenses_by_category"].items() if k in FIXED_CATEGORIES)
    if revenue and fixed and _pct(fixed, revenue) >= FIXED_SHARE_PCT:
        ratio = cur["gross_profit_vnd"] / revenue if revenue else 0
        days = (cur["end_day"] - cur["start_day"]).days + 1
        causes = []
        if ratio > 0:
            breakeven = cur["expenses_vnd"] / ratio
            causes.append(f"Cần doanh thu khoảng {_vnd(breakeven)} (≈ {_vnd(breakeven / days)}/ngày) để hòa vốn")
        found.append(_finding(
            "medium", "fixed_costs", f"Chi phí cố định bằng {_p(_pct(fixed, revenue))}% doanh thu",
            f"Thuê, lương, điện nước {_vnd(fixed)} trên doanh thu {_vnd(revenue)}.", causes,
            ["Tăng số khách mỗi ngày trước khi thêm người / thêm chỗ", "Xem lại ca làm giờ vắng"]))

    if debts and revenue and debts["overdue_vnd"] and _pct(debts["overdue_vnd"], revenue) >= OVERDUE_SHARE_PCT:
        found.append(_finding(
            "medium", "debts", f"Nợ quá hạn {_vnd(debts['overdue_vnd'])}",
            f"{debts['overdue_customers']} khách trễ kỳ trả góp.", [],
            ["Gọi khách quá hạn (mục Thu ngân → Công nợ)", "Thu đặt cọc cao hơn cho kế hoạch dài"]))

    marketing = cur["expenses_by_category"].get("marketing", 0)
    new_customers = sum(s["new_customers"] for s in sources)
    if marketing >= 1_000_000:
        if not new_customers:
            found.append(_finding("medium", "marketing", f"Chi quảng cáo {_vnd(marketing)} nhưng chưa có khách mới làm dịch vụ",
                                  "Khách mới: lần đầu làm dịch vụ rơi vào kỳ này.", [],
                                  ["Ghi nguồn khách khi tạo khách", "Xem lại kênh quảng cáo"]))
        else:
            cac = marketing / new_customers
            first = sum(s["new_revenue_vnd"] for s in sources) / new_customers
            if cac > first:
                found.append(_finding(
                    "medium", "marketing", f"Mỗi khách mới tốn {_vnd(cac)} quảng cáo",
                    f"{new_customers} khách mới, chi quảng cáo {_vnd(marketing)}.",
                    [f"Hơn doanh thu lần đầu trung bình của khách mới ({_vnd(first)})"],
                    ["Dồn ngân sách vào nguồn mang nhiều khách (bảng Nguồn khách)", "Chăm khách cũ để họ giới thiệu"],
                    "sources"))

    order = {"high": 0, "medium": 1, "info": 2}
    found.sort(key=lambda x: order[x["severity"]])
    return found


# ------------------------------------------------------------------ public


def _check_range(start_day: date, end_day: date) -> None:
    if end_day < start_day or (end_day - start_day).days >= MAX_DAYS:
        raise InvalidRequest("Choose up to one year, start before end", code="invalid_profit_range")


def _analyse(session: Session, branch: Branch, start_day: date, end_day: date) -> tuple[dict, list, list]:
    f = _figures(session, branch, start_day, end_day)
    services = _group(f["rows"], "service_id")
    names = _names(session, Service, services)
    svc = [{"service_id": k, "name": names.get(k, "Khác (không gắn dịch vụ)"), **v} for k, v in services.items()]
    svc.sort(key=lambda r: -r["revenue_vnd"])
    return f, svc, f["rows"]


def report(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date) -> dict:
    ctx = permissions.require(session, ctx, "profit.view")
    _check_range(start_day, end_day)
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    length = (end_day - start_day).days + 1
    prev_end = start_day - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)

    cur, services, rows = _analyse(session, branch, start_day, end_day)
    prev, prev_services, _ = _analyse(session, branch, prev_start, prev_end)
    service_ratings = _ratings(session, branch, start, end, BookingRating.service_id)
    for s in services:
        s.update(service_ratings.get(s["service_id"], {"rating_avg": None, "ratings": 0}))

    util = reports.utilization(session, ctx, branch_id=branch.id, start_day=start_day, end_day=end_day) \
        if permissions.has(session, ctx, "reports.view") else None
    util_by = {e["employee_id"]: e for e in (util or {}).get("employees", [])} if util else {}
    people_groups = _group(rows, "employee_id")
    employee_names = _names(session, Employee, set(people_groups) | set(util_by))
    people_ratings = _ratings(session, branch, start, end, BookingRating.employee_id)
    no_shows = Counter(e for (e,) in session.execute(select(Booking.employee_id).where(
        Booking.branch_id == branch.id, Booking.status == "no_show", Booking.start_at >= start, Booking.start_at < end)))
    quotes = _quotes(session, branch, start, end)
    people = []
    for k in set(people_groups) | {e for e, u in util_by.items() if u["bookings"]}:
        g = people_groups.get(k) or {
            "jobs": 0, "revenue_vnd": 0, "list_vnd": 0, "discount_vnd": 0, "materials_vnd": 0, "lab_vnd": 0,
            "commission_vnd": 0, **{f"commission_{role}_vnd": 0 for role in COMMISSION_ROLES},
            "customers": 0, "gross_profit_vnd": 0, "margin_pct": None, "discount_pct": None}
        u = util_by.get(k, {})
        booked_hours = round((u.get("booked_minutes") or 0) / 60, 1)
        people.append({
            "employee_id": k, "name": employee_names.get(k, "Chưa ghi người làm"), **g,
            "shift_hours": round((u.get("shift_minutes") or 0) / 60, 1), "booked_hours": booked_hours,
            "utilization_pct": u.get("utilization_pct"),
            "revenue_per_hour_vnd": round(g["revenue_vnd"] / booked_hours) if booked_hours else None,
            "no_show": no_shows.get(k, 0), **people_ratings.get(k, {"rating_avg": None, "ratings": 0}),
            **{f"quote_{k2}": v for k2, v in (quotes["by_doctor"].get(k) or {}).items()},
        })
    people.sort(key=lambda r: -r["revenue_vnd"])
    sources = _sources(session, branch, cur, start, end)
    doctor_names = _names(session, Employee, quotes["by_doctor"])
    quotes["by_doctor"] = [{"employee_id": k, "name": doctor_names.get(k, "Chưa ghi bác sĩ"), **v}
                           for k, v in quotes["by_doctor"].items()]

    from spa.services import finance

    debts = finance.debts(session, ctx, branch.id) if finance.can_see_debts(session, ctx) else None
    prev_summary = {**_summary(prev), "services": prev_services}
    findings = weak_spots(cur, prev_summary, services, people, {**quotes, "by_doctor": {
        q["employee_id"]: q for q in quotes["by_doctor"]}}, util, sources, debts)
    return {
        "branch_id": branch.id, "start_day": start_day, "end_day": end_day,
        "previous": {k: v for k, v in _summary(prev).items() if not isinstance(v, (list, dict))},
        **_summary(cur), "services": services, "people": people, "sources": sources, "quotes": quotes,
        "by_hour": (util or {}).get("by_hour", []), "utilization_pct": (util or {}).get("utilization_pct"),
        "debts": {k: debts[k] for k in ("owed_vnd", "overdue_vnd", "overdue_customers")} if debts else None,
        "findings": findings,
    }


def trend(session: Session, ctx: TenantContext, branch_id: str, months: int = 6) -> list[dict]:
    """Month by month: revenue, gross and net profit (the current month so far)."""
    ctx = permissions.require(session, ctx, "profit.view")
    if not 1 <= months <= 24:
        raise InvalidRequest("1 to 24 months", code="invalid_profit_range")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    first = today.replace(day=1)
    out = []
    for n in range(months - 1, -1, -1):
        year, month = first.year, first.month - n
        while month <= 0:
            month += 12
            year -= 1
        start_day = date(year, month, 1)
        end_day = min(date(year, month, _days_in_month(year, month)), today)
        f = _figures(session, branch, start_day, end_day)
        out.append({"month": f"{year:04d}-{month:02d}", "partial": end_day < date(year, month, _days_in_month(year, month)),
                    "revenue_vnd": f["revenue_vnd"], "gross_profit_vnd": f["gross_profit_vnd"],
                    "expenses_vnd": f["expenses_vnd"], "net_profit_vnd": f["net_profit_vnd"],
                    "collected_vnd": f["collected_vnd"], "jobs": f["jobs"]})
    return out


def report_facts(session: Session, branch: Branch, day: date) -> dict:
    """Profit line of the evening report."""
    f = _figures(session, branch, day, day)
    return {"revenue_vnd": f["revenue_vnd"], "gross_profit_vnd": f["gross_profit_vnd"],
            "gross_margin_pct": f["gross_margin_pct"], "materials_vnd": f["materials_vnd"]}
