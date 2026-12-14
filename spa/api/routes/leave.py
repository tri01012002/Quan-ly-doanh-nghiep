"""Leave requests: staff file their own, managers file for anyone in their branch and decide."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import LeaveDecision, LeaveIn
from spa.services import leave

router = APIRouter(prefix="/leave", tags=["leave"])


@router.get("/requests")
def list_requests(branch_id: str, year: int, session: SessionDep, ctx: ContextDep, status: str | None = None) -> list[dict]:
    return leave.list_requests(session, ctx, branch_id=branch_id, year=year, status=status)


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_request(body: LeaveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.request_out(session, leave.create_request(session, ctx, **body.model_dump()))


@router.post("/requests/{request_id}/approve")
def approve(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    result = leave.approve(session, ctx, request_id, note=body.note)
    return {**leave.request_out(session, result["request"]), "cancelled_shifts": result["cancelled_shifts"]}


@router.post("/requests/{request_id}/reject")
def reject(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    return leave.request_out(session, leave.reject(session, ctx, request_id, note=body.note))


@router.post("/requests/{request_id}/cancel")
def cancel(request_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    result = leave.cancel(session, ctx, request_id)
    return {**leave.request_out(session, result["request"]), "restored_shifts": result["restored_shifts"]}


@router.get("/balances")
def balances(branch_id: str, year: int, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return leave.balances(session, ctx, branch_id=branch_id, year=year)
