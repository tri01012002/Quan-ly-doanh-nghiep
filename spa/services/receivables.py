"""Revenue and receivables over a period, by branch, by employee and by who collected (acceptance 2.7–2.9).

For each branch: what was owed at the start (work done before minus money taken before), the work done
in the period (phải thu phát sinh), money taken net of refunds (đã thu), and what is left (còn phải thu)
at the end. Every figure is a sum of the detail lines returned with it, so the report and the detail
always agree. Work counts at the branch that did it, money at the branch that took it; a customer
paying at one branch for work at another shows owed at one and paid in advance at the other, and the
totals across branches are the customers' real balances.

Work = completed bookings that are not part of a plan (their charged amount, or list price) + plan lines
marked done. Money = receipts not cancelled; refunds count once approved (a refund request waiting for
approval changes nothing).
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Booking, Branch, Customer, Employee, Payment, Service, TreatmentPlan, TreatmentPlanItem, User
from spa.models.finance import PAYMENT_METHODS
from spa.services import permissions
from spa.tenancy import TenantContext, load_branch

READERS = ("owner", "manager", "accountant")
MAX_LINES = 5000
MAX_DAYS = 366


def _linked_bookings():
    return select(TreatmentPlanItem.booking_id).where(TreatmentPlanItem.booking_id.is_not(None))


def _branches(session: Session, ctx: TenantContext, branch_id: str | None) -> list[Branch]:
    if branch_id:
        return [load_branch(session, ctx, branch_id)]
    if ctx.branch_id:
        return [load_branch(session, ctx, ctx.branch_id)]
    return session.execute(select(Branch).where(Branch.organization_id == ctx.organization_id)
                           .order_by(Branch.name)).scalars().all()


def _work_rows(session: Session, branch_ids: list[str], start=None, end=None) -> list[dict]:
    rows = []
    q = (select(Booking.id, Booking.branch_id, Booking.customer_id, Booking.employee_id, Booking.service_id,
                Booking.start_at, func.coalesce(Booking.charged_vnd, Booking.price_vnd))
         .where(Booking.branch_id.in_(branch_ids), Booking.status == "completed", Booking.id.not_in(_linked_bookings())))
    if start is not None:
        q = q.where(Booking.start_at >= start)
    if end is not None:
        q = q.where(Booking.start_at < end)
    for bid, branch, customer, employee, service, at, amount in session.execute(q):
        rows.append({"type": "visit", "ref": bid, "branch_id": branch, "customer_id": customer, "employee_id": employee,
                     "service_id": service, "at": at, "amount_vnd": int(amount or 0)})
    q = (select(TreatmentPlanItem.id, TreatmentPlan.branch_id, TreatmentPlan.customer_id, TreatmentPlanItem.employee_id,
                TreatmentPlanItem.service_id, TreatmentPlanItem.done_at,
                TreatmentPlanItem.unit_price_vnd * TreatmentPlanItem.quantity - TreatmentPlanItem.discount_vnd,
                TreatmentPlan.title)
         .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id)
         .where(TreatmentPlan.branch_id.in_(branch_ids), TreatmentPlanItem.status == "done"))
    if start is not None:
        q = q.where(TreatmentPlanItem.done_at >= start)
    if end is not None:
        q = q.where(TreatmentPlanItem.done_at < end)
    for iid, branch, customer, employee, service, at, amount, title in session.execute(q):
        rows.append({"type": "plan_work", "ref": iid, "branch_id": branch, "customer_id": customer,
                     "employee_id": employee, "service_id": service, "at": at, "amount_vnd": int(amount or 0),
                     "plan_title": title})
    return rows


def _money_rows(session: Session, branch_ids: list[str], start=None, end=None) -> list[Payment]:
    q = select(Payment).where(Payment.branch_id.in_(branch_ids), Payment.voided_at.is_(None))
    if start is not None:
        q = q.where(Payment.received_at >= start)
    if end is not None:
        q = q.where(Payment.received_at < end)
    return session.execute(q).scalars().all()


def _signed(p: Payment) -> int:
    return p.amount_vnd if p.kind == "payment" else -p.amount_vnd


def report(session: Session, ctx: TenantContext, *, start_day: date, end_day: date,
           branch_id: str | None = None) -> dict:
    permissions.require(session, ctx, "reports.accounting")
    if end_day < start_day:
        raise InvalidRequest("The end day is before the start day", code="invalid_range")
    if (end_day - start_day).days >= MAX_DAYS:
        raise InvalidRequest("At most one year at a time", code="range_too_long")
    branches = _branches(session, ctx, branch_id)
    ids = [b.id for b in branches]
    tz = branches[0].timezone if branches else "Asia/Ho_Chi_Minh"
    start, end = timeutil.range_bounds(start_day, end_day, tz)

    before_work = _work_rows(session, ids, end=start)
    before_money = _money_rows(session, ids, end=start)
    work = _work_rows(session, ids, start, end)
    money = _money_rows(session, ids, start, end)

    per_branch = {b.id: {"branch_id": b.id, "branch_name": b.name, "opening_vnd": 0, "work_vnd": 0,
                         "collected_vnd": 0, "refunds_vnd": 0} for b in branches}
    for r in before_work:
        per_branch[r["branch_id"]]["opening_vnd"] += r["amount_vnd"]
    for p in before_money:
        per_branch[p.branch_id]["opening_vnd"] -= _signed(p)
    for r in work:
        per_branch[r["branch_id"]]["work_vnd"] += r["amount_vnd"]
    for p in money:
        row = per_branch[p.branch_id]
        if p.kind == "payment":
            row["collected_vnd"] += p.amount_vnd
        else:
            row["refunds_vnd"] += p.amount_vnd
    for row in per_branch.values():
        row["net_collected_vnd"] = row["collected_vnd"] - row["refunds_vnd"]
        row["closing_vnd"] = row["opening_vnd"] + row["work_vnd"] - row["net_collected_vnd"]

    employees = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.organization_id == ctx.organization_id)).all())
    users = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({p.received_by_user_id for p in money}))).all()) if money else {}
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.organization_id == ctx.organization_id)).all())
    customer_ids = {r["customer_id"] for r in work} | {p.customer_id for p in money}
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_(customer_ids))).all()) if customer_ids else {}
    branch_names = {b.id: b.name for b in branches}

    by_employee: dict = defaultdict(lambda: {"lines": 0, "work_vnd": 0})
    for r in work:
        row = by_employee[r["employee_id"]]
        row["lines"] += 1
        row["work_vnd"] += r["amount_vnd"]
    by_collector: dict = defaultdict(lambda: {"receipts": 0, "collected_vnd": 0, "refunds_vnd": 0})
    for p in money:
        row = by_collector[p.received_by_user_id]
        if p.kind == "payment":
            row["receipts"] += 1
            row["collected_vnd"] += p.amount_vnd
        else:
            row["refunds_vnd"] += p.amount_vnd

    lines = [{"type": r["type"], "at": r["at"], "branch_name": branch_names[r["branch_id"]],
              "customer_id": r["customer_id"], "customer_name": customers.get(r["customer_id"]),
              "description": services.get(r["service_id"]) + (f" · {r['plan_title']}" if r.get("plan_title") else ""),
              "person": employees.get(r["employee_id"]), "work_vnd": r["amount_vnd"], "money_vnd": 0,
              "method": None, "receipt_no": None} for r in work]
    lines += [{"type": p.kind, "at": p.received_at, "branch_name": branch_names[p.branch_id],
               "customer_id": p.customer_id, "customer_name": customers.get(p.customer_id),
               "description": ("Thu tiền" if p.kind == "payment" else "Hoàn tiền") + f" {p.receipt_no}",
               "person": users.get(p.received_by_user_id), "work_vnd": 0, "money_vnd": _signed(p),
               "method": p.method, "receipt_no": p.receipt_no} for p in money]
    lines.sort(key=lambda r: r["at"])

    totals = {k: sum(r[k] for r in per_branch.values())
              for k in ("opening_vnd", "work_vnd", "collected_vnd", "refunds_vnd", "net_collected_vnd", "closing_vnd")}
    return {
        "start_day": start_day, "end_day": end_day, "totals": totals,
        "branches": list(per_branch.values()),
        "by_employee": sorted(({"employee_id": k, "employee_name": employees.get(k) or "Chưa gán người làm", **v}
                               for k, v in by_employee.items()), key=lambda r: -r["work_vnd"]),
        "by_collector": sorted(({"user_id": k, "user_name": users.get(k), **v,
                                 "net_vnd": v["collected_vnd"] - v["refunds_vnd"]}
                                for k, v in by_collector.items()), key=lambda r: -r["collected_vnd"]),
        "by_method": {m: sum(_signed(p) for p in money if p.method == m) for m in PAYMENT_METHODS},
        "lines": lines[:MAX_LINES], "lines_total": len(lines),
    }


TYPE_LABELS = {"visit": "Lượt hẹn", "plan_work": "Kế hoạch điều trị", "payment": "Thu tiền", "refund": "Hoàn tiền"}
METHOD_LABELS = {"cash": "Tiền mặt", "bank_transfer": "Chuyển khoản", "card": "Thẻ", "ewallet": "Ví điện tử"}


def export_csv(session: Session, ctx: TenantContext, *, start_day: date, end_day: date,
               branch_id: str | None = None) -> str:
    """The detail lines, one per row, with the period's totals at the end (UTF-8 with BOM, opens in Excel)."""
    permissions.require(session, ctx, "reports.export")
    data = report(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)
    tz = "Asia/Ho_Chi_Minh"
    out = io.StringIO()
    out.write("﻿")
    w = csv.writer(out)
    w.writerow(["Thời gian", "Chi nhánh", "Loại", "Khách", "Nội dung", "Người làm / người thu", "Hình thức",
                "Phải thu (đ)", "Đã thu (đ)"])
    for r in data["lines"]:
        w.writerow([r["at"].astimezone(timeutil.zone(tz)).strftime("%d/%m/%Y %H:%M"), r["branch_name"],
                    TYPE_LABELS[r["type"]], r["customer_name"], r["description"], r["person"] or "",
                    METHOD_LABELS.get(r["method"], ""), r["work_vnd"] or "", r["money_vnd"] or ""])
    t = data["totals"]
    w.writerow([])
    w.writerow(["Đầu kỳ còn phải thu", t["opening_vnd"]])
    w.writerow(["Phải thu phát sinh", t["work_vnd"]])
    w.writerow(["Đã thu (trừ hoàn)", t["net_collected_vnd"]])
    w.writerow(["Cuối kỳ còn phải thu", t["closing_vnd"]])
    return out.getvalue()
