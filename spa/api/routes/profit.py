"""Business results: profit and loss of a period, breakdowns, weak spots, monthly trend."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from spa.api.deps import ContextDep, SessionDep
from spa.services import profit

router = APIRouter(prefix="/profit", tags=["profit"])


@router.get("")
def report(branch_id: str, start: date, end: date, session: SessionDep, ctx: ContextDep) -> dict:
    return profit.report(session, ctx, branch_id, start, end)


@router.get("/trend")
def trend(branch_id: str, session: SessionDep, ctx: ContextDep, months: int = 6) -> list[dict]:
    return profit.trend(session, ctx, branch_id, months)
