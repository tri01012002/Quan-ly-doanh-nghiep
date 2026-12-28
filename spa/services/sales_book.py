"""The clinic's monthly sheet "Bảng tổng hợp doanh thu", as its accountant keeps it (confirmed 28/12/2026).

Two figures, side by side:

- **Doanh số** (sales): what the customer agreed to, after discount, on the day they agreed, whether or not the work
  has started. A long treatment marked ``sales_by_stage`` (braces, implants) is booked line by line instead, each on
  the day it is started (or done). A visit that belongs to no plan is booked on the day of the visit.
- **Doanh thu** (money in): what was received that day, deposits included. A later payment is a new row in its own
  month with no sales.

Customers who came without paying (a free cleaning, work already sold, a visit not finished) are rows too, at 0.

Cancelling or giving money back is a new row with a minus on the day it happens: past rows never change. That is why
sales of plans are written down in ``SalesEntry`` when they happen (``sync``) and not worked out from the plan later.

This is not the revenue of the other accounting reports (revenue_reports): those count the work done.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import (
    Booking,
    BookingRating,
    CareTask,
    Customer,
    Employee,
    FeedbackRequest,
    Payment,
    SalesEntry,
    Service,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.tenancy import TenantContext

METHOD_LABELS = {"cash": "Tiền mặt", "bank_transfer": "Chuyển khoản", "card": "Quẹt thẻ", "ewallet": "Ví điện tử"}
MAX_ROWS = 5000
CAME = ("checked_in", "completed")  # visits of a customer who was there
VISIT_TYPES = {"new": "Mới", "returning": "Tái khám"}
NO_GROUP = "Chưa xếp nhóm"


# ------------------------------------------------------------------ writing the book


def _sold(plan: TreatmentPlan, item: TreatmentPlanItem) -> int:
    """What this line counts for in the sales now."""
    if plan.accepted_at is None or item.status == "cancelled":
        return 0
    if plan.sales_by_stage and item.status != "done" and item.started_at is None:
        return 0
    return item.amount_vnd


def sync(session: Session, plan: TreatmentPlan) -> None:
    """Bring the book in step with the plan: what each line is sold for now, less what is already written, is written
    today. Called by everything that changes a plan or its lines, before the commit."""
    session.flush()
    if plan.accepted_at is None:
        return
    written: dict[str, list[int]] = defaultdict(list)
    for item_id, amount in session.execute(select(SalesEntry.item_id, SalesEntry.amount_vnd).where(
            SalesEntry.plan_id == plan.id)):
        written[item_id].append(amount)
    now = timeutil.now()
    for item in session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id == plan.id)
                                .order_by(TreatmentPlanItem.sort_order)).scalars():
        target, before = _sold(plan, item), sum(written[item.id])
        if target == before:
            continue
        kind = "cancelled" if target == 0 else "sale" if before == 0 else "changed"
        session.add(SalesEntry(organization_id=plan.organization_id, branch_id=plan.branch_id, plan_id=plan.id,
                               item_id=item.id, kind=kind, amount_vnd=target - before, recorded_at=now,
                               quantity=item.quantity, unit_price_vnd=item.unit_price_vnd))
    session.flush()


# ------------------------------------------------------------------ the month


def _month(month: str) -> tuple[date, date]:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month or ""):
        raise InvalidRequest("Month: YYYY-MM", code="invalid_month")
    first = date(int(month[:4]), int(month[5:]), 1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def _age(born: date | None, day: date) -> int | None:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day)) if born else None


def _line_name(service: str | None, tooth: str | None) -> str:
    name = service or "?"
    if not tooth:
        return name
    return f"{name} R{tooth}" if tooth[:1].isdigit() else f"{name} {tooth}"


def _first_days(session: Session, branch_ids: list[str], customer_ids: set[str], tz: dict) -> dict[tuple, date]:
    """(branch, customer) -> the first day they came, agreed to something or paid there."""
    out: dict[tuple, date] = {}
    if not customer_ids:
        return out
    for query in (
        select(Booking.branch_id, Booking.customer_id, func.min(Booking.start_at)).where(
            Booking.branch_id.in_(branch_ids), Booking.customer_id.in_(customer_ids), Booking.status.in_(CAME))
        .group_by(Booking.branch_id, Booking.customer_id),
        select(Payment.branch_id, Payment.customer_id, func.min(Payment.received_at)).where(
            Payment.branch_id.in_(branch_ids), Payment.customer_id.in_(customer_ids), Payment.voided_at.is_(None))
        .group_by(Payment.branch_id, Payment.customer_id),
        select(TreatmentPlan.branch_id, TreatmentPlan.customer_id, func.min(TreatmentPlan.accepted_at)).where(
            TreatmentPlan.branch_id.in_(branch_ids), TreatmentPlan.customer_id.in_(customer_ids),
            TreatmentPlan.accepted_at.is_not(None)).group_by(TreatmentPlan.branch_id, TreatmentPlan.customer_id),
        select(TreatmentPlan.branch_id, TreatmentPlan.customer_id, func.min(TreatmentPlanItem.done_at))
        .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
            TreatmentPlan.branch_id.in_(branch_ids), TreatmentPlan.customer_id.in_(customer_ids),
            TreatmentPlanItem.status == "done").group_by(TreatmentPlan.branch_id, TreatmentPlan.customer_id),
    ):
        for branch, customer_id, at in session.execute(query):
            if at is None:
                continue
            day = at.astimezone(tz[branch]).date()
            out[branch, customer_id] = min(day, out.get((branch, customer_id), day))
    return out


def _balances(session: Session, branch_ids: list[str], ends: dict) -> dict[str, int]:
    """customer -> sales less money in, from the beginning to the end of the month: above 0 they still owe, below 0
    they paid ahead."""
    from spa.services.receivables import _linked_bookings  # noqa: PLC0415

    out: dict[str, int] = defaultdict(int)
    for b in branch_ids:
        for customer_id, amount in session.execute(
                select(TreatmentPlan.customer_id, func.sum(SalesEntry.amount_vnd))
                .join(TreatmentPlan, TreatmentPlan.id == SalesEntry.plan_id)
                .where(SalesEntry.branch_id == b, SalesEntry.recorded_at < ends[b]).group_by(TreatmentPlan.customer_id)):
            out[customer_id] += int(amount or 0)
        for customer_id, amount in session.execute(
                select(Booking.customer_id, func.sum(func.coalesce(Booking.charged_vnd, Booking.price_vnd)))
                .where(Booking.branch_id == b, Booking.status == "completed", Booking.start_at < ends[b],
                       Booking.id.not_in(_linked_bookings())).group_by(Booking.customer_id)):
            out[customer_id] += int(amount or 0)
        for customer_id, amount in session.execute(
                select(Payment.customer_id, func.sum(case((Payment.kind == "refund", -Payment.amount_vnd),
                                                          else_=Payment.amount_vnd)))
                .where(Payment.branch_id == b, Payment.voided_at.is_(None), Payment.received_at < ends[b])
                .group_by(Payment.customer_id)):
            out[customer_id] -= int(amount or 0)
    return out


def _after_care(session: Session, organization_id: str, customer_ids: set[str], since) -> dict[str, dict]:
    """What customer care noted after the treatment: the last after-visit call and the customer's own rating."""
    out: dict[str, dict] = defaultdict(lambda: {"care_note": None, "called": False, "satisfaction": None, "complaint": None})
    if not customer_ids:
        return out
    for t in session.execute(select(CareTask).where(
            CareTask.organization_id == organization_id, CareTask.customer_id.in_(customer_ids),
            CareTask.kind == "after_visit", CareTask.status == "done", CareTask.done_at >= since)
            .order_by(CareTask.done_at)).scalars():
        out[t.customer_id].update(care_note=t.result_note, called=True)
    for customer_id, rating, comment in session.execute(
            select(FeedbackRequest.customer_id, BookingRating.rating, BookingRating.comment)
            .join(FeedbackRequest, FeedbackRequest.id == BookingRating.request_id)
            .where(BookingRating.organization_id == organization_id, FeedbackRequest.customer_id.in_(customer_ids),
                   BookingRating.rating.is_not(None), BookingRating.rated_at >= since).order_by(BookingRating.rated_at)):
        out[customer_id].update(satisfaction="Hài lòng" if rating >= 4 else "Bình thường" if rating == 3 else "Chưa hài lòng",
                                complaint=comment)
    return out


def report(session: Session, ctx: TenantContext, *, month: str, branch_id: str | None = None) -> dict:
    """The rows of the month, oldest first, and its totals. Permission "reports.accounting"."""
    from spa.services import commissions, permissions  # noqa: PLC0415
    from spa.services.customers import OWN_CODE, mask_phone  # noqa: PLC0415
    from spa.services.revenue_reports import _plan_work, _range, _visits  # noqa: PLC0415  (it leads back here through finance)

    first, last = _month(month)
    branches, bounds = _range(session, ctx, first, last, branch_id)
    tz = {b.id: timeutil.zone(b.timezone) for b in branches}

    entries, payments = [], []
    for b in branches:
        start, end = bounds[b.id]
        entries += session.execute(
            select(SalesEntry, TreatmentPlanItem, TreatmentPlan)
            .join(TreatmentPlanItem, TreatmentPlanItem.id == SalesEntry.item_id)
            .join(TreatmentPlan, TreatmentPlan.id == SalesEntry.plan_id)
            .where(SalesEntry.branch_id == b.id, SalesEntry.recorded_at >= start, SalesEntry.recorded_at < end)
            .order_by(SalesEntry.recorded_at, TreatmentPlanItem.sort_order)).all()
        payments += session.execute(select(Payment).where(
            Payment.branch_id == b.id, Payment.voided_at.is_(None), Payment.received_at >= start,
            Payment.received_at < end).order_by(Payment.received_at)).scalars().all()
    visits = _visits(session, branches, bounds)
    unfinished = [v for b in branches for v in session.execute(select(Booking).where(
        Booking.branch_id == b.id, Booking.status == "checked_in", Booking.start_at >= bounds[b.id][0],
        Booking.start_at < bounds[b.id][1])).scalars()]
    done = _plan_work(session, branches, bounds)
    paid_visits = ({p.booking_id for p in payments} | {item.booking_id for item, _, _ in done}) - {None}
    paid_visits -= {v.id for v in [*visits, *unfinished]}
    others = session.execute(select(Booking).where(Booking.id.in_(paid_visits))).scalars().all() if paid_visits else []
    people = commissions.earners(session, [*visits, *unfinished, *others])
    services, service_group = {}, {}
    for sid, label, kind in session.execute(select(Service.id, Service.name, Service.commission_group).where(
            Service.organization_id == ctx.organization_id)):
        services[sid], service_group[sid] = label, kind or NO_GROUP
    plans = {plan.id: plan for _, _, plan in entries}
    missing = ({p.plan_id for p in payments if p.plan_id} | {item.plan_id for item, _, _ in done}) - set(plans)
    if missing:
        plans.update({p.id: p for p in session.execute(select(TreatmentPlan).where(TreatmentPlan.id.in_(missing))).scalars()})
    # A plan without a doctor of its own: who is on its first line.
    line_doctor: dict[str, str] = {}
    if plans:
        for plan_id, employee_id in session.execute(
                select(TreatmentPlanItem.plan_id, TreatmentPlanItem.employee_id).where(
                    TreatmentPlanItem.plan_id.in_(plans), TreatmentPlanItem.employee_id.is_not(None))
                .order_by(TreatmentPlanItem.sort_order)):
            line_doctor.setdefault(plan_id, employee_id)

    # One row per customer, day and plan (or visits of the day), money given back or cancelled apart.
    groups: dict[tuple, dict] = {}

    def group(branch: str, at, customer_id: str, plan_id: str | None, minus: bool) -> dict:
        day = at.astimezone(tz[branch]).date()
        key = (day, branch, customer_id, plan_id, minus)
        row = groups.get(key)
        if row is None:
            row = groups[key] = {"day": day, "at": at, "branch_id": branch, "customer_id": customer_id, "plan_id": plan_id,
                                 "minus": minus, "lines": [], "money": defaultdict(int), "deposit": defaultdict(int), "notes": [],
                                 "main": [], "second": [], "sellers": []}
            plan = plans.get(plan_id)
            if plan is not None:
                doctor = plan.doctor_employee_id or line_doctor.get(plan.id)
                row["main"] = [(doctor, 10000)] if doctor else []
                row["second"] = [(plan.assistant_employee_id, 10000)] if plan.assistant_employee_id else []
                if plan.note and not minus:
                    row["notes"].append(plan.note)
        row["at"] = min(row["at"], at)
        return row

    def visit_people(booking_id: str | None) -> tuple[list, list, list]:
        roles = people.get(booking_id, {})
        return tuple(list(roles.get(role, [])) for role in ("performer", "assistant", "seller"))

    def note_down(row: dict, text: str | None) -> None:
        if text and text not in row["notes"]:
            row["notes"].append(text)

    def add_line(row: dict, service_id: str, tooth: str | None, sales: int, *, quantity=None, price=None, main=None,
                 second=None) -> None:
        """A service on the row; the sessions of a package (same service, price and people) are one line."""
        gross = quantity * price if quantity is not None and price is not None else None
        line = {"work": _line_name(services.get(service_id), tooth), "group": service_group.get(service_id, NO_GROUP),
                "quantity": quantity, "price": price, "discount": max(0, gross - sales) if gross is not None and sales >= 0 else 0,
                "sales": sales, "main": main or row["main"], "second": second or row["second"]}
        same = ("work", "price", "main", "second")
        for old in row["lines"]:
            if quantity is not None and old["quantity"] is not None and all(old[k] == line[k] for k in same):
                for k in ("quantity", "discount", "sales"):
                    old[k] += line[k]
                return
        row["lines"].append(line)

    for entry, item, plan in entries:
        row = group(entry.branch_id, entry.recorded_at, plan.customer_id, plan.id, entry.amount_vnd < 0)
        figures = {} if entry.kind == "changed" else {"quantity": entry.quantity, "price": entry.unit_price_vnd}
        add_line(row, item.service_id, item.tooth, entry.amount_vnd, **figures)
        if entry.kind != "sale":
            note_down(row, plan.cancel_reason or "Hủy dịch vụ" if entry.kind == "cancelled" else "Điều chỉnh giá")
    for v in sorted([*visits, *unfinished], key=lambda v: v.start_at):
        row = group(v.branch_id, v.start_at, v.customer_id, None, False)
        main, second, sellers = visit_people(v.id)
        if v.status == "completed":
            add_line(row, v.service_id, None, v.charged_vnd if v.charged_vnd is not None else v.price_vnd, quantity=1,
                     price=v.price_vnd, main=main, second=second)
        else:
            add_line(row, v.service_id, None, 0, main=main, second=second)
            note_down(row, "Chưa hoàn thành dịch vụ")
        row["sellers"] += [x for x in sellers if x not in row["sellers"]]
    # Work of a plan sold on another day: the customer came, nothing new is sold.
    for item, item_branch, customer_id in done:
        row = group(item_branch, item.done_at, customer_id, item.plan_id, False)
        label = _line_name(services.get(item.service_id), item.tooth)
        if any(line["work"] == label for line in row["lines"]):
            continue
        main, second, _ = visit_people(item.booking_id)
        add_line(row, item.service_id, item.tooth, 0, main=main or ([(item.employee_id, 10000)] if item.employee_id else None),
                 second=second)
        note_down(row, "Làm theo kế hoạch đã ghi doanh số")
    for p in payments:
        minus = p.kind == "refund"
        plan_id = p.plan_id
        if plan_id is None and p.booking_id is None:  # on the account: with what the customer did that day, if one thing
            day = p.received_at.astimezone(tz[p.branch_id]).date()
            same = [k for k in groups if k[0] == day and k[1] == p.branch_id and k[2] == p.customer_id and k[4] == minus]
            if len(same) == 1:
                plan_id = same[0][3]
        row = group(p.branch_id, p.received_at, p.customer_id, plan_id, minus)
        row["money"][p.method] += -p.amount_vnd if minus else p.amount_vnd
        if not minus and p.purpose in ("deposit", "advance"):
            row["deposit"][p.method] += p.amount_vnd
        if p.booking_id:
            for target, found_people in zip(("main", "second", "sellers"), visit_people(p.booking_id), strict=True):
                row[target] = row[target] or found_people
        note_down(row, p.note)

    found = sorted(groups.values(), key=lambda g: (g["day"], g["at"], g["minus"]))
    customer_ids = {g["customer_id"] for g in found}
    balances = _balances(session, [b.id for b in branches], {b.id: bounds[b.id][1] for b in branches})
    customers = {c.id: c for c in session.execute(select(Customer).where(Customer.id.in_(customer_ids))).scalars()} \
        if customer_ids else {}
    employees = {e.id: e for e in session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id)).scalars()}
    # Who advised (tư vấn): whoever made the quote, as on the dashboard; on a visit, its seller.
    makers = {p.created_by_user_id for p in plans.values() if p.created_by_user_id}
    users = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(makers))).all()) if makers else {}
    care = _after_care(session, ctx.organization_id, customer_ids, min((s for s, _ in bounds.values()), default=None))
    contact = permissions.has(session, ctx, "customers.contact")
    last_row = {g["customer_id"]: id(g) for g in found}

    def name(employee_id: str) -> str:
        return employees[employee_id].full_name if employee_id in employees else "?"

    first_days = _first_days(session, [b.id for b in branches], customer_ids, tz)
    totals = {"sales_vnd": 0, "collected_vnd": 0, "refund_vnd": 0, "deposit_vnd": 0, "discount_vnd": 0}
    kinds: dict[str, dict] = {k: {"customers": set(), "sales_vnd": 0, "collected_vnd": 0} for k in VISIT_TYPES}
    service_groups: dict[str, dict] = defaultdict(lambda: {"customers": set(), "sales_vnd": 0, "discount_vnd": 0})
    paying: set[str] = set()
    by_method = dict.fromkeys(METHOD_LABELS, 0)
    doctors: dict[str | None, dict] = defaultdict(lambda: {"main_sales_vnd": 0, "main_collected_vnd": 0,
                                                           "second_sales_vnd": 0, "second_collected_vnd": 0})
    consultants: dict[str, dict] = defaultdict(lambda: {"sales_vnd": 0, "collected_vnd": 0})
    brought: dict[tuple, dict] = defaultdict(lambda: {"customers": set(), "sales_vnd": 0, "collected_vnd": 0})
    rows = []
    for g in found:
        c, money = customers[g["customer_id"]], sum(g["money"].values())
        sales = sum(line["sales"] for line in g["lines"])
        totals["sales_vnd"] += sales
        totals["collected_vnd"] += money
        totals["refund_vnd"] -= min(0, money) if g["minus"] else 0
        totals["deposit_vnd"] += sum(g["deposit"].values())
        if sales or money:
            paying.add(c.id)
        for method, amount in g["money"].items():
            by_method[method] += amount
        # Each line is its own doctors' sale; the money of the day follows the lines, by what each was sold for.
        lines = g["lines"] or [{"sales": 0, "main": g["main"], "second": g["second"]}]
        weights = [abs(line["sales"]) for line in lines]
        for line, paid in zip(lines, commissions.split(money, weights if any(weights) else [1] * len(lines)), strict=True):
            for role, members in (("main", line["main"] or [(None, 10000)]), ("second", line["second"])):
                for what, amount in (("sales", line["sales"]), ("collected", paid)):
                    shares = commissions.split(amount, [s for _, s in members])
                    for (employee_id, _), part in zip(members, shares, strict=True):
                        doctors[employee_id][f"{role}_{what}_vnd"] += part
        for line in g["lines"]:
            totals["discount_vnd"] += line["discount"]
            of_group = service_groups[line["group"]]
            of_group["customers"].add(c.id)
            of_group["sales_vnd"] += line["sales"]
            of_group["discount_vnd"] += line["discount"]
        # A customer who already has a code in the clinic's old books has been here before.
        visit_type = "new" if first_days.get((g["branch_id"], c.id), g["day"]) == g["day"] and (
            not c.code or OWN_CODE.fullmatch(c.code)) else "returning"
        kinds[visit_type]["customers"].add(c.id)
        kinds[visit_type]["sales_vnd"] += sales
        kinds[visit_type]["collected_vnd"] += money
        plan = plans.get(g["plan_id"])
        advisers = [users.get(plan.created_by_user_id, "?")] if plan is not None and plan.created_by_user_id \
            else [name(e) for e, _ in g["sellers"]]
        consultants[", ".join(advisers) or "Chưa ghi"]["sales_vnd"] += sales
        consultants[", ".join(advisers) or "Chưa ghi"]["collected_vnd"] += money
        source = ("ctv", c.collaborator_id) if c.collaborator_id else ("staff", c.referrer_employee_id) \
            if c.referrer_employee_id else ("none", None)
        brought[source]["customers"].add(c.id)
        brought[source]["sales_vnd"] += sales
        brought[source]["collected_vnd"] += money
        end = last_row[c.id] == id(g)
        base = {
            "day": g["day"], "customer_id": c.id, "code": c.code, "full_name": c.full_name, "gender": c.gender,
            "age": _age(c.date_of_birth, g["day"]), "date_of_birth": c.date_of_birth if contact else None,
            "address": c.address if contact else None, "phone": c.phone if contact else mask_phone(c.phone),
            "visit_type": visit_type, "consultants": advisers, "brought_by": name(source[1]) if source[1] else None, "brought_kind": source[0],
            "note": " · ".join(g["notes"]),
        }
        # One service a row, and one way of paying a row: whichever are more sets the number of rows.
        ways = [m for m in METHOD_LABELS if g["money"].get(m)]
        count = max(len(g["lines"]), len(ways))
        for n in range(count):
            final = end and n == count - 1
            line = g["lines"][n] if n < len(g["lines"]) else None
            shown = line or (g["lines"][0] if g["lines"] else {
                "work": plan.title if plan is not None else "", "group": None, "main": g["main"], "second": g["second"]})
            method = ways[n] if n < len(ways) else None
            rows.append({
                **base, "work": shown["work"], "service_group": shown["group"],
                "doctors": [name(e) for e, _ in shown["main"]], "second_doctors": [name(e) for e, _ in shown["second"]],
                "quantity": line and line["quantity"], "unit_price_vnd": line and line["price"],
                "discount_vnd": line["discount"] if line else 0, "sales_vnd": line["sales"] if line else 0,
                "collected_vnd": g["money"][method] if method else 0, "deposit_vnd": g["deposit"].get(method, 0),
                "method": method, "debt_vnd": balances.get(c.id, 0) if final else None,
                **(care[c.id] if final else {"care_note": None, "called": None, "satisfaction": None, "complaint": None})})
    totals["debt_vnd"] = sum(v for v in balances.values() if v > 0)
    totals["prepaid_vnd"] = -sum(v for v in balances.values() if v < 0)
    totals.update(customers=len(customer_ids), paying_customers=len(paying), free_customers=len(customer_ids - paying))

    def sources(kind: str) -> dict:
        people_rows = sorted(({"employee_id": e, "code": employees[e].code if e in employees else None,
                               "full_name": name(e) if e else "Khách tự đến / chưa ghi", "customers": len(v["customers"]),
                               "sales_vnd": v["sales_vnd"], "collected_vnd": v["collected_vnd"]}
                              for (k, e), v in brought.items() if k == kind), key=lambda r: (-r["sales_vnd"], r["full_name"]))
        return {"customers": sum(r["customers"] for r in people_rows), "sales_vnd": sum(r["sales_vnd"] for r in people_rows),
                "collected_vnd": sum(r["collected_vnd"] for r in people_rows), "rows": people_rows}

    return {
        "month": month, "start_day": first, "end_day": last, "rows": rows[:MAX_ROWS], "rows_total": len(rows),
        "totals": totals, "by_method": by_method,
        "by_visit_type": {k: {**v, "customers": len(v["customers"])} for k, v in kinds.items()},
        "by_service_group": sorted(({"full_name": k, **v, "customers": len(v["customers"])} for k, v in service_groups.items()),
                                   key=lambda r: (-r["sales_vnd"], r["full_name"])),
        "by_doctor": sorted(({"employee_id": e, "full_name": name(e) if e else "Chưa ghi bác sĩ", **v}
                             for e, v in doctors.items()), key=lambda r: (-r["main_sales_vnd"], r["full_name"])),
        "by_consultant": sorted(({"full_name": k, **v} for k, v in consultants.items()),
                                key=lambda r: (-r["sales_vnd"], r["full_name"])),
        "by_source": {"staff": sources("staff"), "ctv": sources("ctv"), "none": sources("none")},
    }


COLUMNS = (("STT", 6), ("NGÀY", 12), ("MÃ SỐ", 11), ("HỌ VÀ TÊN", 24), ("PHÂN LOẠI", 11), ("NHÓM DỊCH VỤ", 18),
           ("KẾ HOẠCH ĐIỀU TRỊ", 34), ("SỐ LƯỢNG", 10), ("ĐƠN GIÁ", 14), ("CHIẾT KHẤU", 13), ("DOANH SỐ", 15),
           ("DOANH THU", 15), ("TRONG ĐÓ ĐẶT CỌC / TẠM ỨNG", 18), ("PHƯƠNG THỨC TT", 15), ("CÒN NỢ CUỐI THÁNG", 18),
           ("BÁC SỸ", 22), ("BÁC SỸ PHỤ", 22), ("TƯ VẤN", 20), ("NGƯỜI DẪN KHÁCH", 24), ("GHI CHÚ", 30), ("NAM", 6), ("NỮ", 6),
           ("NGÀY THÁNG NĂM SINH", 14), ("ĐỊA CHỈ", 30), ("SĐT", 14), ("CHĂM SÓC KHÁCH SAU ĐIỀU TRỊ", 30), ("CSKH ĐÃ GỌI", 10),
           ("TRẢI NGHIỆM DỊCH VỤ", 16), ("GHI NHẬN PHẢN ÁNH", 30))
HEADER = [h for h, _ in COLUMNS]
MONEY_COLUMNS = {HEADER.index(h) for h in ("ĐƠN GIÁ", "CHIẾT KHẤU", "DOANH SỐ", "DOANH THU", "TRONG ĐÓ ĐẶT CỌC / TẠM ỨNG",
                                           "CÒN NỢ CUỐI THÁNG")}
GROUPS = (("staff", "CSKH / nhân viên dẫn khách"), ("ctv", "CTV dẫn khách"), ("none", "Khách tự đến / chưa ghi"))


def export_xlsx(session: Session, ctx: TenantContext, *, month: str, branch_id: str | None = None) -> tuple[bytes, int]:
    """The month as an Excel file: the sheet in the clinic's own column order, then its totals."""
    from spa.services import permissions, xlsx  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "reports.export")
    data = report(session, ctx, month=month, branch_id=branch_id)
    if data["rows_total"] > MAX_ROWS:
        raise InvalidRequest("Too many rows: export one branch at a time", code="export_too_long")
    label = f"{month[5:]}/{month[:4]}"
    rows = []
    for n, r in enumerate(data["rows"], start=1):
        who = r["brought_by"] and (f"CTV {r['brought_by']}" if r["brought_kind"] == "ctv" else r["brought_by"])
        age = r["age"] if r["age"] is not None else "x"
        cells = {
            "STT": n, "NGÀY": r["day"], "MÃ SỐ": r["code"], "HỌ VÀ TÊN": r["full_name"], "PHÂN LOẠI": VISIT_TYPES[r["visit_type"]],
            "NHÓM DỊCH VỤ": r["service_group"], "KẾ HOẠCH ĐIỀU TRỊ": r["work"], "SỐ LƯỢNG": r["quantity"],
            "ĐƠN GIÁ": r["unit_price_vnd"], "CHIẾT KHẤU": r["discount_vnd"] or None, "DOANH SỐ": r["sales_vnd"],
            "DOANH THU": r["collected_vnd"], "TRONG ĐÓ ĐẶT CỌC / TẠM ỨNG": r["deposit_vnd"] or None,
            "PHƯƠNG THỨC TT": METHOD_LABELS.get(r["method"]), "CÒN NỢ CUỐI THÁNG": r["debt_vnd"],
            "BÁC SỸ": " + ".join(r["doctors"]), "BÁC SỸ PHỤ": " + ".join(r["second_doctors"]), "TƯ VẤN": ", ".join(r["consultants"]),
            "NGƯỜI DẪN KHÁCH": who, "GHI CHÚ": r["note"], "NAM": age if r["gender"] == "male" else None,
            "NỮ": age if r["gender"] == "female" else None, "NGÀY THÁNG NĂM SINH": r["date_of_birth"], "ĐỊA CHỈ": r["address"],
            "SĐT": r["phone"], "CHĂM SÓC KHÁCH SAU ĐIỀU TRỊ": r["care_note"], "CSKH ĐÃ GỌI": "Đã gọi" if r["called"] else None,
            "TRẢI NGHIỆM DỊCH VỤ": r["satisfaction"], "GHI NHẬN PHẢN ÁNH": r["complaint"]}
        rows.append([cells[h] for h in HEADER])
    t = data["totals"]
    total = {"HỌ VÀ TÊN": "TỔNG CỘNG", "CHIẾT KHẤU": t["discount_vnd"], "DOANH SỐ": t["sales_vnd"], "DOANH THU": t["collected_vnd"],
             "TRONG ĐÓ ĐẶT CỌC / TẠM ỨNG": t["deposit_vnd"], "CÒN NỢ CUỐI THÁNG": sum(r["debt_vnd"] or 0 for r in data["rows"])}
    rows.append([total.get(h) for h in HEADER])
    # "Còn nợ" of the sheet covers the customers of the month; the second sheet has every customer's.
    summary: list[list] = [
        ["Tổng doanh số", t["sales_vnd"], None], ["Tổng doanh thu (đã trừ hoàn tiền)", None, t["collected_vnd"]],
        ["Trong đó đặt cọc, tạm ứng", None, t["deposit_vnd"]], ["Đã hoàn lại khách", None, -t["refund_vnd"]],
        ["Chiết khấu trên doanh số mới ghi", t["discount_vnd"], None], ["Tất cả khách còn nợ đến cuối tháng", t["debt_vnd"], None],
        ["Tất cả khách trả trước đến cuối tháng", None, t["prepaid_vnd"]], []]
    bold = {0, 1, 3}

    def block(title: str, lines: list[list]) -> None:
        bold.add(len(summary))
        summary.extend([[title], *lines, []])

    block(f"KHÁCH TRONG THÁNG: {t['customers']}, trong đó {t['free_customers']} khách không phát sinh tiền", [
        [f"{label_} ({data['by_visit_type'][k]['customers']} khách)", data["by_visit_type"][k]["sales_vnd"],
         data["by_visit_type"][k]["collected_vnd"]] for k, label_ in VISIT_TYPES.items()])
    block("THEO NHÓM DỊCH VỤ", [[f"{r['full_name']} ({r['customers']} khách)", r["sales_vnd"], None]
                                for r in data["by_service_group"]])
    block("THEO PHƯƠNG THỨC THANH TOÁN", [[label_, None, data["by_method"][m]] for m, label_ in METHOD_LABELS.items()])
    block("THEO BÁC SĨ (làm chính)", [[r["full_name"], r["main_sales_vnd"], r["main_collected_vnd"]] for r in data["by_doctor"]
                                      if r["main_sales_vnd"] or r["main_collected_vnd"]])
    block("THEO BÁC SĨ (làm phụ, đã nằm trong số của bác sĩ chính)",
          [[r["full_name"], r["second_sales_vnd"], r["second_collected_vnd"]] for r in data["by_doctor"]
           if r["second_sales_vnd"] or r["second_collected_vnd"]])
    block("THEO NGƯỜI TƯ VẤN", [[r["full_name"], r["sales_vnd"], r["collected_vnd"]] for r in data["by_consultant"]])
    for key, title in GROUPS:
        g = data["by_source"][key]
        bold.add(len(summary))
        summary.append([f"{title.upper()}: {g['customers']} khách", g["sales_vnd"], g["collected_vnd"]])
        if key != "none":
            summary.extend([[f"{r['full_name']} ({r['customers']} khách)", r["sales_vnd"], r["collected_vnd"]] for r in g["rows"]])
        summary.append([])
    body = xlsx.workbook([
        {"name": f"Tháng {month[5:]}-{month[:4]}", "title": f"BẢNG TỔNG HỢP DOANH THU THÁNG {label}", "header": HEADER,
         "rows": rows, "widths": [w for _, w in COLUMNS], "money": MONEY_COLUMNS, "bold": {len(rows) - 1}},
        {"name": "Tổng hợp", "title": f"TỔNG HỢP THÁNG {label}", "header": ["", "Doanh số (đ)", "Doanh thu (đ)"],
         "rows": summary, "widths": [58, 18, 18], "money": {1, 2}, "bold": bold}])
    return body, len(data["rows"])
