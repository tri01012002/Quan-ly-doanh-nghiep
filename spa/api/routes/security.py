"""Who opened customer data, and alerts about unusual access (owner, or the security.view permission)."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import Field

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import _In
from spa.services import security

router = APIRouter(prefix="/security", tags=["security"])


class SettingsIn(_In):
    alerts_enabled: bool | None = None
    max_customers_per_hour: int | None = None
    max_export_rows: int | None = None
    max_failed_logins: int | None = None
    work_start_hour: int | None = None
    work_end_hour: int | None = None


class ResolveIn(_In):
    note: str = Field(min_length=1, max_length=500)


@router.get("")
def overview(session: SessionDep, ctx: ContextDep) -> dict:
    return {**security.overview(session, ctx), "users": security.access_users(session, ctx), "actions": security.ACTIONS}


@router.patch("/settings")
def update_settings(body: SettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    return security.update_settings(session, ctx, **body.model_dump(exclude_unset=True, exclude_none=True))


@router.post("/alerts/{alert_id}/resolve")
def resolve(alert_id: str, body: ResolveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return security.resolve(session, ctx, alert_id, body.note)


@router.get("/access")
def access(session: SessionDep, ctx: ContextDep, user_id: str | None = None, customer_id: str | None = None,
           action: str | None = None, days: int = 7) -> list[dict]:
    return security.access_log(session, ctx, user_id=user_id or None, customer_id=customer_id or None, action=action or None, days=days)
