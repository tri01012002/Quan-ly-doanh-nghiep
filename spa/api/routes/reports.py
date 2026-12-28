"""Manager dashboards."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request, Response

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.services import booking_report, guard, reports, revenue_reports, sales_book

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/utilization")
def utilization(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Schedule fill rate per employee and per hour of day (find empty hours to fill)."""
    return reports.utilization(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/kpi")
def kpi(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Revenue, completed services, returning customers, sales show-up rate, channels."""
    return reports.kpi(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/ai-assistant")
def ai_assistant(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """Chat assistant KPIs: conversations, handoffs by reason, first response time, bookings and revenue."""
    return reports.ai_assistant(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/revenue")
def revenue(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep, group: str = "day",
            branch_id: str | None = None) -> dict:
    """Revenue, discounts and money in per day or month (accounting)."""
    return revenue_reports.revenue(session, ctx, start_day=start_day, end_day=end_day, group=group, branch_id=branch_id)


@router.get("/revenue/employees")
def revenue_by_employee(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                        branch_id: str | None = None) -> dict:
    """Each employee's part of the revenue, per role."""
    return revenue_reports.by_employee(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)


@router.get("/revenue/services")
def revenue_by_service(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                       branch_id: str | None = None) -> dict:
    """Revenue per service: how many done, customers, list price, discount, revenue."""
    return revenue_reports.by_service(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)


@router.get("/revenue/collaborators")
def revenue_by_collaborator(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
                            branch_id: str | None = None) -> dict:
    """Revenue of the customers each CTV brought."""
    return revenue_reports.by_collaborator(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id)


@router.get("/sales-book")
def sales_book_report(month: str, session: SessionDep, ctx: ContextDep, branch_id: str | None = None) -> dict:
    """The month as the clinic's own sheet (bảng tổng hợp doanh thu): sales, money in, what is still owed, totals."""
    return sales_book.report(session, ctx, month=month, branch_id=branch_id)


@router.get("/sales-book/export.xlsx")
def sales_book_export(month: str, request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep,
                      branch_id: str | None = None) -> Response:
    body, rows = sales_book.export_xlsx(session, ctx, month=month, branch_id=branch_id)
    guard.log_export(session, ctx, f"Bảng tổng hợp doanh thu {month}", why, rows=rows, ip=client_ip(request))
    return Response(content=body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="tong-hop-doanh-thu-{month}.xlsx"'})


@router.get("/bookings")
def bookings_report(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep, branch_id: str | None = None,
                    service_id: str | None = None, employee_id: str | None = None, status: str | None = None) -> dict:
    """Bookings filtered by period, branch, service, person and status together."""
    return booking_report.report(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id,
                                 service_id=service_id, employee_id=employee_id, status=status)


@router.get("/bookings/export")
def bookings_export(start_day: date, end_day: date, request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep, branch_id: str | None = None,
                    service_id: str | None = None, employee_id: str | None = None, status: str | None = None) -> Response:
    text = booking_report.export_csv(session, ctx, start_day=start_day, end_day=end_day, branch_id=branch_id,
                                     service_id=service_id, employee_id=employee_id, status=status)
    guard.log_export(session, ctx, "Danh sách lịch hẹn", why, rows=max(0, text.count("\n") - 1), ip=client_ip(request))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="lich-hen-{start_day}-{end_day}.csv"'})
