"""Leave requests: staff write their own, managers for the staff in their scope, and decide."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import Response

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import LeaveAdjustIn, LeaveDecision, LeaveIn, LeavePolicyIn, LeaveUpdate
from spa.services import leave

router = APIRouter(prefix="/leave", tags=["leave"])


@router.get("/requests")
def list_requests(branch_id: str, year: int, session: SessionDep, ctx: ContextDep, status: str | None = None) -> list[dict]:
    return leave.list_requests(session, ctx, branch_id=branch_id, year=year, status=status)


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_request(body: LeaveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.request_out(session, leave.create_request(session, ctx, **body.model_dump()), ctx)


@router.get("/requests/{request_id}")
def get_request(request_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """With its history: who entered, corrected, sent, decided it, and what changed."""
    return leave.get_request(session, ctx, request_id)


@router.patch("/requests/{request_id}")
def update_request(request_id: str, body: LeaveUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    """While it is a draft, waiting, or sent back."""
    return leave.request_out(session, leave.update_request(session, ctx, request_id, **body.model_dump(exclude_unset=True)), ctx)


@router.post("/requests/{request_id}/send")
def send(request_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.request_out(session, leave.send(session, ctx, request_id), ctx)


@router.post("/requests/{request_id}/approve")
def approve(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    result = leave.approve(session, ctx, request_id, note=body.note)
    return {**leave.request_out(session, result["request"], ctx), "cancelled_shifts": result["cancelled_shifts"]}


@router.post("/requests/{request_id}/reject")
def reject(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.request_out(session, leave.reject(session, ctx, request_id, note=body.note), ctx)


@router.post("/requests/{request_id}/return")
def send_back(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    """Back to the employee to correct and send again."""
    return leave.request_out(session, leave.reject(session, ctx, request_id, note=body.note, back=True), ctx)


@router.post("/requests/{request_id}/cancel")
def cancel(request_id: str, session: SessionDep, ctx: ContextDep, body: LeaveDecision | None = None) -> dict:
    result = leave.cancel(session, ctx, request_id, note=body.note if body else None)
    return {**leave.request_out(session, result["request"], ctx), "restored_shifts": result["restored_shifts"]}


@router.post("/requests/{request_id}/adjust", status_code=status.HTTP_201_CREATED)
def adjust(request_id: str, body: LeaveAdjustIn, session: SessionDep, ctx: ContextDep) -> dict:
    """An approved leave with other days: cancelled and asked again."""
    return leave.request_out(session, leave.adjust(session, ctx, request_id, **body.model_dump(exclude_unset=True)), ctx)


@router.post("/requests/{request_id}/files", status_code=status.HTTP_201_CREATED)
async def add_file(request_id: str, filename: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    """The file is the request body; its name is in the query."""
    return leave.add_file(session, ctx, request_id, filename=filename,
                          content_type=request.headers.get("content-type", ""), data=await request.body())


@router.get("/files/{file_id}")
def read_file(file_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    row, data = leave.read_file(session, ctx, file_id)
    return Response(data, media_type=row.content_type, headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f"inline; filename*=UTF-8''{_quote(row.filename)}"})


def _quote(name: str) -> str:
    from urllib.parse import quote  # noqa: PLC0415

    return quote(name, safe="")


@router.get("/policy")
def policy(session: SessionDep, ctx: ContextDep) -> dict:
    return leave.policy(session, ctx.organization_id)


@router.put("/policy")
def set_policy(body: LeavePolicyIn, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.set_policy(session, ctx, independent_approval=body.independent_approval)


@router.get("/balances")
def balances(branch_id: str, year: int, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return leave.balances(session, ctx, branch_id=branch_id, year=year)
