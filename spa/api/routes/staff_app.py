"""Endpoints of the staff app (Danama Staff) that the website did not have."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.schemas.api import AttendanceOut, LeaveDecision
from spa.services import staff_app, workdays

router = APIRouter(tags=["staff app"])


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NetworksIn(_In):
    branch_id: str
    addresses: str = Field(max_length=2000)


class WeekIn(_In):
    week: date
    off: list[date] = Field(max_length=7)
    half: dict[date, Literal["am", "pm"]] = Field(default_factory=dict, max_length=7)  # works only that half
    note: str | None = Field(default=None, max_length=200)


class MyAttendanceOut(AttendanceOut):
    shift_start_at: datetime | None
    shift_end_at: datetime | None


class WorkMonthIn(_In):
    branch_id: str
    month: str
    workdays: int | None  # None: back to the general number


class PhotoIn(_In):
    photo: str | None = Field(max_length=staff_app.MAX_PHOTO)


@router.get("/attendance/mine", response_model=list[MyAttendanceOut])
def my_attendance(start_day: date, end_day: date, session: SessionDep, ctx: ContextDep):
    return staff_app.my_attendance(session, ctx, start_day=start_day, end_day=end_day)


@router.get("/attendance/my-month")
def my_month(month: str, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.my_month(session, ctx, month)


@router.put("/work-month")
def set_work_month(body: WorkMonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    """How many workdays make a full month, for one branch and month."""
    return workdays.set_month(session, ctx, branch_id=body.branch_id, month=body.month, workdays=body.workdays)


@router.get("/attendance/network")
def my_network(request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    """Is the caller on the network of their branch? Judged by the address this server sees."""
    return staff_app.my_network(session, ctx, client_ip(request))


@router.get("/attendance/networks")
def get_networks(branch_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.get_networks(session, ctx, branch_id=branch_id, ip=client_ip(request))


@router.put("/attendance/networks")
def set_networks(body: NetworksIn, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.set_networks(session, ctx, branch_id=body.branch_id, addresses=body.addresses, ip=client_ip(request))


@router.get("/week-requests/mine")
def my_week_request(week: date, session: SessionDep, ctx: ContextDep) -> dict | None:
    return staff_app.my_week_request(session, ctx, week)


@router.put("/week-requests/mine")
def save_week_request(body: WeekIn, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.save_week_request(session, ctx, week=body.week, off=body.off, half=body.half, note=body.note)


@router.get("/week-requests")
def list_week_requests(branch_id: str, session: SessionDep, ctx: ContextDep, status: str = "pending") -> list[dict]:
    return staff_app.list_week_requests(session, ctx, branch_id=branch_id, status=status)


@router.post("/week-requests/{request_id}/approve")
def approve_week(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.approve_week(session, ctx, request_id, note=body.note)


@router.post("/week-requests/{request_id}/reject")
def reject_week(request_id: str, body: LeaveDecision, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.reject_week(session, ctx, request_id, note=body.note)


@router.get("/me/photo")
def my_photo(session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.my_photo(session, ctx)


@router.put("/me/photo")
def set_photo(body: PhotoIn, session: SessionDep, ctx: ContextDep) -> dict:
    return staff_app.set_photo(session, ctx, body.photo)
