"""Service records (hồ sơ dịch vụ / điều trị): fields per business model, history, files, follow-ups."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request, Response, status

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.schemas.api import EntryIn, FileRemoveIn, FollowUpIn, FollowUpUpdate, RecordIn, RecordUpdate
from spa.services import guard, records, security

router = APIRouter(tags=["records"])


@router.get("/records/schema")
def schema(session: SessionDep, ctx: ContextDep) -> dict:
    return records.schema(session, ctx)


@router.get("/records")
def list_records(session: SessionDep, ctx: ContextDep, branch_id: str | None = None, customer_id: str | None = None,
                 status: str | None = None, model: str | None = None, q: str | None = None) -> list[dict]:
    return guard.hide(session, ctx, records.list_records(session, ctx, branch_id=branch_id, customer_id=customer_id, status=status,
                                model=model, q=q))


@router.post("/records", status_code=status.HTTP_201_CREATED)
def create_record(body: RecordIn, session: SessionDep, ctx: ContextDep) -> dict:
    record = records.create_record(session, ctx, **body.model_dump())
    return records.get_record(session, ctx, record.id)


@router.get("/records/follow-ups")
def due_follow_ups(branch_id: str, session: SessionDep, ctx: ContextDep, days: int = 7) -> list[dict]:
    return guard.hide(session, ctx, records.due_follow_ups(session, ctx, branch_id, days))


@router.patch("/records/follow-ups/{follow_up_id}")
def update_follow_up(follow_up_id: str, body: FollowUpUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    row = records.update_follow_up(session, ctx, follow_up_id, **body.model_dump(exclude_unset=True))
    return records.follow_up_out(row)


@router.get("/records/files/{file_id}")
def read_file(file_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> Response:
    """The file itself, after the permission and branch checks: there is no other URL to it."""
    row, data = records.read_file(session, ctx, file_id)
    security.record(session, ctx, "file", records.file_customer_id(session, row), label=f"Tệp {row.id[:8]}", ip=client_ip(request))
    return Response(content=data, media_type=row.content_type, headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(row.filename)}",
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/records/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_file(file_id: str, body: FileRemoveIn, session: SessionDep, ctx: ContextDep) -> None:
    records.remove_file(session, ctx, file_id, body.reason)


@router.get("/records/{record_id}")
def get_record(record_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    out = records.get_record(session, ctx, record_id)
    security.record(session, ctx, "record", out["customer"]["id"], label=f"Hồ sơ {record_id[:8]}", ip=client_ip(request))
    return out


@router.patch("/records/{record_id}")
def update_record(record_id: str, body: RecordUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump(exclude_unset=True)
    set_owner = "owner_employee_id" in data
    records.update_record(session, ctx, record_id, set_owner=set_owner, **data)
    return records.get_record(session, ctx, record_id)


@router.post("/records/{record_id}/entries", status_code=status.HTTP_201_CREATED)
def add_entry(record_id: str, body: EntryIn, session: SessionDep, ctx: ContextDep) -> dict:
    records.add_entry(session, ctx, record_id, **body.model_dump())
    return records.get_record(session, ctx, record_id)


@router.post("/records/{record_id}/files", status_code=status.HTTP_201_CREATED)
async def upload_file(record_id: str, request: Request, session: SessionDep, ctx: ContextDep,
                      filename: str = "tep", category: str = "other", note: str | None = None) -> dict:
    """Body: the raw file; Content-Type: its type (image/jpeg, image/png, image/webp, application/pdf)."""
    row = records.upload_file(session, ctx, record_id, filename=filename,
                              content_type=request.headers.get("content-type", ""), data=await request.body(),
                              category=category, note=note)
    return records.file_out(row)


@router.post("/records/{record_id}/follow-ups", status_code=status.HTTP_201_CREATED)
def add_follow_up(record_id: str, body: FollowUpIn, session: SessionDep, ctx: ContextDep) -> dict:
    return records.follow_up_out(records.add_follow_up(session, ctx, record_id, **body.model_dump()))

