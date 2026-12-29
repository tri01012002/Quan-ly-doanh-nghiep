"""Attendance by the company Wi-Fi: the employee's own days, the manager's short list, and the scanner's calls."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, ConfigDict, Field

from spa.api.deps import ContextDep, SessionDep
from spa.models import WifiSite
from spa.services import wifi_attendance as wifi

router = APIRouter(tags=["wifi attendance"])


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartIn(_In):
    branch_id: str
    purpose: Literal["link", "here"]
    consent: bool = False


class ExplainIn(_In):
    check_in: time
    check_out: time
    reason: str = Field(min_length=1, max_length=300)


class DecideIn(_In):
    action: Literal["approve", "reject", "reopen"]
    check_in: time | None = None
    check_out: time | None = None
    note: str | None = Field(default=None, max_length=300)


class ApproveIn(_In):
    ids: list[str] = Field(min_length=1, max_length=500)


class PhoneIn(_In):
    token: str = Field(max_length=2000)
    phone_id: str | None = Field(default=None, max_length=36)


class SeenIn(_In):
    phone_id: str = Field(max_length=36)
    day: date
    first: datetime  # the branch's wall-clock time, without an offset
    last: datetime
    gap: int = Field(ge=0, le=1440)


class ReportIn(_In):
    seen: list[SeenIn] = Field(max_length=5000)


@router.get("/wifi-attendance/me")
def mine(session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.mine(session, ctx)


@router.post("/wifi-attendance/me/start")
def start(body: StartIn, session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.start(session, ctx, **body.model_dump())


@router.delete("/wifi-attendance/me/phone/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink(branch_id: str, session: SessionDep, ctx: ContextDep) -> None:
    wifi.unlink(session, ctx, branch_id)


@router.put("/wifi-attendance/me/days/{day}")
def explain(day: date, body: ExplainIn, session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.explain(session, ctx, day=day, **body.model_dump())


@router.get("/wifi-attendance/staff")
def staff(branch_id: str, day: date, session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.staff(session, ctx, branch_id=branch_id, day=day)


@router.post("/wifi-attendance/approve")
def approve(body: ApproveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.approve_many(session, ctx, body.ids)


@router.post("/wifi-attendance/days/{day_id}")
def decide(day_id: str, body: DecideIn, session: SessionDep, ctx: ContextDep) -> dict:
    return wifi.decide(session, ctx, day_id, **body.model_dump())


# --------------------------------------------------------------------------- the scanner, with its own key


def _site(session: SessionDep, x_wifi_key: Annotated[str | None, Header()] = None) -> WifiSite:
    return wifi.site_by_key(session, x_wifi_key)


SiteDep = Annotated[WifiSite, Depends(_site)]


@router.post("/wifi-scanner/link", include_in_schema=False)
def link(body: PhoneIn, session: SessionDep, site: SiteDep) -> dict:
    return {"phone_id": wifi.link(session, site, **body.model_dump())}


@router.post("/wifi-scanner/here", include_in_schema=False)
def here(body: PhoneIn, session: SessionDep, site: SiteDep) -> dict:
    wifi.here(session, site, **body.model_dump())
    return {"ok": True}


@router.post("/wifi-scanner/report", include_in_schema=False)
def report(body: ReportIn, session: SessionDep, site: SiteDep) -> dict:
    return wifi.report(session, site, [r.model_dump() for r in body.seen])
