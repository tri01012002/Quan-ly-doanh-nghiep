"""Work by category: staff notifications, the assignment queue, "Đã nhận việc", and category leads."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter
from pydantic import Field

from spa.api.deps import ContextDep, SessionDep
from spa.api.routes.bookings import _out
from spa.schemas.api import BookingOut, _In
from spa.services import assignments, notifications

router = APIRouter(tags=["work by category"])


class ReadIn(_In):
    # None: mark every notification read.
    ids: list[str] | None = Field(default=None, max_length=200)


class AssignIn(_In):
    employee_id: str
    expected_version: int


class LeadsIn(_In):
    user_ids: list[str] = Field(default_factory=list, max_length=50)


@router.get("/notifications")
def my_notifications(session: SessionDep, ctx: ContextDep) -> dict:
    return notifications.list_mine(session, ctx)


@router.post("/notifications/read")
def read_notifications(body: ReadIn, session: SessionDep, ctx: ContextDep) -> dict:
    return {"marked": notifications.mark_read(session, ctx, body.ids)}


@router.get("/work/me")
def my_work(session: SessionDep, ctx: ContextDep) -> dict:
    """Which categories this user assigns (null: all of them; []: none, so no queue screen)."""
    categories = assignments.my_categories(session, ctx)
    return {"categories": None if categories is None else sorted(categories)}


@router.get("/work/queue")
def work_queue(branch_id: str, session: SessionDep, ctx: ContextDep, day: date | None = None) -> dict:
    return assignments.queue(session, ctx, branch_id=branch_id, day=day)


@router.get("/work/bookings/{booking_id}/candidates")
def candidates(booking_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return assignments.candidates(session, ctx, booking_id)


@router.post("/work/bookings/{booking_id}/assign", response_model=BookingOut)
def assign(booking_id: str, body: AssignIn, session: SessionDep, ctx: ContextDep):
    return _out(assignments.assign(session, ctx, booking_id, employee_id=body.employee_id,
                                   expected_version=body.expected_version))


@router.post("/bookings/{booking_id}/accept", response_model=BookingOut)
def accept(booking_id: str, session: SessionDep, ctx: ContextDep):
    return _out(assignments.accept(session, ctx, booking_id))


@router.get("/work/leads")
def list_leads(session: SessionDep, ctx: ContextDep) -> dict:
    return assignments.list_leads(session, ctx)


@router.put("/work/leads/{category}")
def set_leads(category: str, body: LeadsIn, session: SessionDep, ctx: ContextDep) -> dict:
    return assignments.set_leads(session, ctx, category, body.user_ids)
