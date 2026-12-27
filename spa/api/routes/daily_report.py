"""The owner's daily report: settings, Zalo recipients, preview, history."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, Response, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import DailyReportSettingsIn
from spa.services import ai_config, daily_report

router = APIRouter(prefix="/daily-report", tags=["daily report"])


@router.get("/settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    return daily_report.get_settings(session, ctx)


@router.patch("/settings")
def update_settings(body: DailyReportSettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Turn the report on or off and set the local time it is made and sent ("21:00")."""
    return daily_report.update_settings(session, ctx, enabled=body.enabled, time=body.time)


@router.post("/link-code")
def link_code(session: SessionDep, ctx: ContextDep) -> dict:
    """A code valid 15 minutes: send "BC <code>" from your own Zalo to the spa's Zalo OA to receive the report."""
    return daily_report.create_link_code(session, ctx)


@router.delete("/recipients/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_recipient(recipient_id: str, session: SessionDep, ctx: ContextDep):
    daily_report.remove_recipient(session, ctx, recipient_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/preview")
def preview(day: date, session: SessionDep, ctx: ContextDep) -> dict:
    """A day's figures and report text as they stand now (no AI comment, nothing sent)."""
    return daily_report.preview(session, ctx, day)


@router.get("/history")
def history(session: SessionDep, ctx: ContextDep, limit: int = Query(30, ge=1, le=90)) -> list[dict]:
    """Reports made, newest first, with how many Zalo sends went out or failed."""
    return daily_report.list_reports(session, ctx, limit)


@router.post("/send-test")
def send_test(session: SessionDep, ctx: ContextDep) -> dict:
    """Send today's figures so far to every linked Zalo now, marked as a test (uses the AI if configured)."""
    return daily_report.send_test(session, ctx, ai_config.llm_for(session, ctx.organization_id, "report"))
