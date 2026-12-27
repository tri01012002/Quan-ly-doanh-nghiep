"""Customer 360 and leads: list, pipeline, one customer's page, timeline, notes, service records, sources report."""

from __future__ import annotations

from datetime import date, datetime
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.api.routes.workspace import _body
from spa.services import charts, crm, guard, security

router = APIRouter(prefix="/crm", tags=["crm"])


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LeadIn(_In):
    stage: str | None = None
    lost_reason: str | None = Field(default=None, max_length=300)
    assigned_user_id: str | None = None
    follow_up_at: AwareDatetime | None = None
    interest: str | None = Field(default=None, max_length=200)
    health_consent: bool | None = None


class NoteIn(_In):
    kind: str = "note"
    body: str = Field(min_length=1, max_length=4000)
    follow_up_at: AwareDatetime | None = None


class RecordIn(_In):
    title: str = Field(min_length=1, max_length=200)
    record_day: date | None = None
    booking_id: str | None = None
    category: str | None = None
    findings: str | None = None
    treatment: str | None = None
    advice: str | None = None
    chart: dict | None = None


class RecordUpdate(_In):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    findings: str | None = None
    treatment: str | None = None
    advice: str | None = None
    chart: dict | None = None


@router.get("/customers")
def list_customers(session: SessionDep, ctx: ContextDep, q: str | None = None, stage: str | None = None,
                   assigned: str | None = None, source: str | None = None, temperature: str | None = None,
                   follow_up: str | None = None, limit: int = Query(default=50, ge=1, le=5000),
                   offset: int = Query(default=0, ge=0)) -> dict:
    return guard.hide(session, ctx, crm.list_customers(session, ctx, q=q, stage=stage, assigned=assigned, source=source,
                              temperature=temperature, follow_up=follow_up, limit=limit, offset=offset))


@router.get("/pipeline")
def pipeline(session: SessionDep, ctx: ContextDep) -> dict:
    return crm.pipeline(session, ctx)


@router.get("/assignees")
def assignees(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return crm.assignees(session, ctx)


@router.get("/customers/{customer_id}")
def profile(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    out = crm.profile(session, ctx, customer_id)
    security.record(session, ctx, "customer", customer_id, ip=client_ip(request))
    return out


@router.patch("/customers/{customer_id}/lead")
def update_lead(customer_id: str, body: LeadIn, session: SessionDep, ctx: ContextDep) -> dict:
    return crm.update_lead(session, ctx, customer_id, **body.model_dump(exclude_unset=True))


@router.post("/customers/{customer_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(customer_id: str, body: NoteIn, session: SessionDep, ctx: ContextDep) -> dict:
    return crm.add_note(session, ctx, customer_id, kind=body.kind, body=body.body, follow_up_at=body.follow_up_at)


@router.get("/customers/{customer_id}/timeline")
def timeline(customer_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return crm.timeline(session, ctx, customer_id)


@router.get("/customers/{customer_id}/records")
def list_records(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> list[dict]:
    out = crm.list_records(session, ctx, customer_id)
    security.record(session, ctx, "record", customer_id, ip=client_ip(request))
    return out


@router.get("/customers/{customer_id}/charts")
def customer_charts(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    out = crm.customer_charts(session, ctx, customer_id)
    security.record(session, ctx, "record", customer_id, ip=client_ip(request))
    return out


@router.get("/chart-options")
def chart_options(ctx: ContextDep) -> dict:
    return charts.options()


@router.post("/customers/{customer_id}/records", status_code=status.HTTP_201_CREATED)
def create_record(customer_id: str, body: RecordIn, session: SessionDep, ctx: ContextDep) -> dict:
    return crm.create_record(session, ctx, customer_id, **body.model_dump())


@router.patch("/records/{record_id}")
def update_record(record_id: str, body: RecordUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return crm.update_record(session, ctx, record_id, **body.model_dump(exclude_unset=True))


@router.post("/records/{record_id}/files", status_code=status.HTTP_201_CREATED)
async def add_record_file(record_id: str, name: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    return crm.add_record_file(session, ctx, record_id, name=name, data=await _body(request))


@router.get("/record-files/{file_id}/content")
def record_file(file_id: str, request: Request, session: SessionDep, ctx: ContextDep, inline: bool = False):
    path, f = crm.record_file(session, ctx, file_id)
    security.record(session, ctx, "file", crm.file_customer_id(session, f), label=f"Tệp {f.id[:8]}", ip=client_ip(request))
    disposition = "inline" if inline and f.content_type != "image/heic" else "attachment"
    return FileResponse(path, media_type=f.content_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(f.name)}",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox",
    })


@router.get("/reports/sources")
def source_report(session: SessionDep, ctx: ContextDep, start: date, end: date) -> dict:
    return crm.source_report(session, ctx, start_day=start, end_day=end)
