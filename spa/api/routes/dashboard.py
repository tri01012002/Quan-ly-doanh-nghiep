"""Management dashboard: figures by period, company, branch, department and person, the rows behind them, telesales, KPI
targets and the definitions; companies behind the branches."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import Field

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.schemas.api import DecisionIn, _In
from spa.services import companies, dashboard, exports, guard, kpi

router = APIRouter(tags=["dashboard"])


def _filters(start: date, end: date, company_id: str | None = None, branch_id: str | None = None, department: str | None = None,
             employee_id: str | None = None, category: str | None = None, source: str | None = None) -> dict:
    return {"start_day": start, "end_day": end, "company_id": company_id or None, "branch_id": branch_id or None,
            "department": department or None, "employee_id": employee_id or None, "category": category or None, "source": source or None}


FiltersDep = Annotated[dict, Depends(_filters)]


@router.get("/dashboard")
def overview(session: SessionDep, ctx: ContextDep, filters: FiltersDep, group: str | None = None) -> dict:
    """Every figure for the chosen scope, the series (day, week or month) and the tables."""
    return dashboard.overview(session, ctx, group=group, **filters)


@router.get("/dashboard/detail/{metric}")
def detail(metric: str, session: SessionDep, ctx: ContextDep, filters: FiltersDep) -> dict:
    """The rows one figure is made of."""
    return dashboard.detail(session, ctx, metric, **filters)


@router.get("/dashboard/telesales")
def telesales(session: SessionDep, ctx: ContextDep, filters: FiltersDep) -> dict:
    return dashboard.telesales(session, ctx, **filters)


@router.get("/dashboard/definitions")
def definitions(session: SessionDep, ctx: ContextDep) -> dict:
    return dashboard.definitions(session, ctx)


@router.post("/dashboard/definitions/approve")
def approve_definitions(body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    """The owner approves how the figures are worked out, as written now."""
    return dashboard.approve_definitions(session, ctx, body.note)


@router.get("/dashboard/export")
def export(request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep, filters: FiltersDep, view: str = "overview") -> Response:
    """The dashboard (or the telesales report, or one metric's rows) as CSV; needs the export permission and is logged."""
    text, rows, name = exports.dashboard_csv(session, ctx, view, filters)
    guard.log_export(session, ctx, name, why, rows=rows, ip=client_ip(request))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="dieu-hanh-{view}-{filters["start_day"]}-{filters["end_day"]}.csv"'})


# ---------------------------------------------------------------- KPI targets


class TargetIn(_In):
    month: str = Field(min_length=7, max_length=7)
    metric: str
    target_value: int = Field(ge=0, le=10**15)
    branch_id: str | None = None
    department: str | None = None
    employee_id: str | None = None
    note: str | None = Field(default=None, max_length=500)


@router.get("/kpi/{month}")
def kpi_month(month: str, session: SessionDep, ctx: ContextDep) -> dict:
    return kpi.progress(session, ctx, month)


@router.post("/kpi", status_code=status.HTTP_201_CREATED)
def propose(body: TargetIn, session: SessionDep, ctx: ContextDep) -> dict:
    """A manager's target waits for the owner; the owner's own is valid at once."""
    row = kpi.propose(session, ctx, **body.model_dump())
    return kpi.progress(session, ctx, row.month)


@router.post("/kpi/{target_id}/approve")
def approve(target_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return kpi.progress(session, ctx, kpi.decide(session, ctx, target_id, approve=True, note=body.note).month)


@router.post("/kpi/{target_id}/reject")
def reject(target_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return kpi.progress(session, ctx, kpi.decide(session, ctx, target_id, approve=False, note=body.note).month)


@router.delete("/kpi/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw(target_id: str, session: SessionDep, ctx: ContextDep) -> None:
    kpi.withdraw(session, ctx, target_id)


# ---------------------------------------------------------------- companies and brands


class CompanyIn(_In):
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    tax_code: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=300)


class CompanyUpdate(CompanyIn):
    name: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None


@router.get("/companies")
def list_companies(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return companies.list_all(session, ctx)


@router.post("/companies", status_code=status.HTTP_201_CREATED)
def create_company(body: CompanyIn, session: SessionDep, ctx: ContextDep) -> dict:
    return companies.create(session, ctx, **body.model_dump())


@router.patch("/companies/{company_id}")
def update_company(company_id: str, body: CompanyUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return companies.update(session, ctx, company_id, **body.model_dump(exclude_unset=True))
