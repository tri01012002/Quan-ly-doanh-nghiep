"""Every booking in a period, filtered by several things at once, with totals and a file of the same rows
(test sheet TC-002-32). A removed filter only ever adds rows: all conditions are joined with AND."""

from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Booking, Customer, Employee, Service
from spa.services import permissions
from spa.services.receivables import _branches
from spa.tenancy import TenantContext

STATUS = {"confirmed": "Đã xác nhận", "checked_in": "Đang phục vụ", "completed": "Hoàn thành", "no_show": "Không đến",
          "cancelled": "Đã hủy"}
MAX_DAYS = 366


def report(session: Session, ctx: TenantContext, *, start_day: date, end_day: date, branch_id: str | None = None,
           service_id: str | None = None, employee_id: str | None = None, status: str | None = None,
           limit: int | None = 300) -> dict:
    ctx = permissions.require(session, ctx, "reports.accounting")
    if end_day < start_day:
        raise InvalidRequest("The end day is before the start day", code="invalid_range")
    if (end_day - start_day).days >= MAX_DAYS:
        raise InvalidRequest("At most one year at a time", code="range_too_long")
    if status and status not in STATUS:
        raise InvalidRequest("Unknown status", code="invalid_status")
    rows = []
    for branch in _branches(session, ctx, branch_id):  # days are each branch's own
        start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
        q = (select(Booking, Customer.full_name, Customer.code, Service.name, Employee.full_name)
             .join(Customer, Customer.id == Booking.customer_id).join(Service, Service.id == Booking.service_id)
             .join(Employee, Employee.id == Booking.employee_id)
             .where(Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end,
                    Booking.status == status if status else Booking.status.in_(STATUS)))
        if service_id:
            q = q.where(Booking.service_id == service_id)
        if employee_id:
            q = q.where(Booking.employee_id == employee_id)
        for b, customer, code, service, employee in session.execute(q):
            amount = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
            rows.append({"id": b.id, "start_at": b.start_at, "branch_name": branch.name, "timezone": branch.timezone,
                         "customer_id": b.customer_id, "customer_name": customer, "customer_code": code, "service_name": service,
                         "employee_name": employee, "status": b.status, "status_label": STATUS[b.status],
                         "price_vnd": b.price_vnd, "amount_vnd": amount if b.status == "completed" else 0})
    rows.sort(key=lambda r: r["start_at"], reverse=True)
    return {"count": len(rows), "amount_vnd": sum(r["amount_vnd"] for r in rows),
            "by_status": {k: sum(r["status"] == k for r in rows) for k in STATUS}, "rows": rows[:limit]}


def _cell(value) -> str:
    """A name starting with = + - @ would run as a formula when the file is opened in Excel."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text


def export_csv(session: Session, ctx: TenantContext, **filters) -> str:
    ctx = permissions.require(session, ctx, "reports.export")
    data = report(session, ctx, **filters, limit=None)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Ngày giờ", "Chi nhánh", "Mã khách", "Khách", "Dịch vụ", "Người làm", "Trạng thái", "Giá niêm yết", "Thành tiền"])
    for r in data["rows"]:
        w.writerow([r["start_at"].astimezone(timeutil.zone(r["timezone"])).strftime("%d/%m/%Y %H:%M"), _cell(r["branch_name"]),
                    r["customer_code"], _cell(r["customer_name"]), _cell(r["service_name"]), _cell(r["employee_name"]),
                    r["status_label"], r["price_vnd"], r["amount_vnd"]])
    w.writerow(["Tổng", "", "", "", "", "", f"{data['count']} lịch", "", data["amount_vnd"]])
    return "\ufeff" + out.getvalue()
