"""AI helpers for staff: whom to call and what to say, calls made by the system, the accountant's checks, the owner's brief."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from spa.api.deps import ContextDep, SessionDep
from spa.errors import InvalidRequest
from spa.services import ai_accounting, ai_calls, ai_config, ai_owner, ai_sales, guard

router = APIRouter(tags=["ai"])


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- settings (owner)


class SettingsIn(_In):
    api_key: str | None = Field(default=None, max_length=400)
    model: str | None = Field(default=None, max_length=64)
    uses: list[str] | None = Field(default=None, max_length=20)
    daily_limit: int | None = Field(default=None, ge=1, le=10000)
    call_account_id: str | None = None
    caller_number: str | None = Field(default=None, max_length=32)
    staff_number: str | None = Field(default=None, max_length=32)
    voice: str | None = Field(default=None, max_length=48)


@router.get("/ai/settings")
def settings(session: SessionDep, ctx: ContextDep) -> dict:
    """What is on and what each use sends out. The key itself is never returned."""
    return ai_config.out(session, ctx)


@router.patch("/ai/settings")
def update_settings(body: SettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    fields = body.model_dump(exclude_unset=True)
    for name in ("model", "uses", "daily_limit", "voice"):
        if name in fields and fields[name] is None:
            fields.pop(name)
    return ai_config.update(session, ctx, **fields)


@router.post("/ai/settings/test")
def test_settings(session: SessionDep, ctx: ContextDep) -> dict:
    """One tiny request to see that the key works. Sends nothing of the spa."""
    return ai_config.test(session, ctx)


# ---------------------------------------------------------------- telesales


class NoteIn(_In):
    text: str = Field(min_length=3, max_length=1000)


@router.get("/ai/sales/queue")
def sales_queue(session: SessionDep, ctx: ContextDep) -> dict:
    """Whom to call first today, and why (own customers only, for whoever sees only those)."""
    return guard.hide(session, ctx, ai_sales.queue(session, ctx))


@router.get("/ai/sales/customers/{customer_id}")
def sales_brief(customer_id: str, session: SessionDep, ctx: ContextDep, kind: str = Query(default="other", max_length=24)) -> dict:
    """The card to read before dialling: the customer, what to say, prices and free times."""
    return guard.hide(session, ctx, ai_sales.brief(session, ctx, customer_id, kind=kind))


@router.post("/ai/sales/read-note")
def read_note(body: NoteIn, session: SessionDep, ctx: ContextDep) -> dict:
    """What a typed note seems to say (result, when to call again). Saves nothing."""
    return ai_sales.read_note(session, ctx, body.text)


# ---------------------------------------------------------------- calls made by the system


class CampaignIn(_In):
    branch_id: str
    name: str = Field(max_length=200)
    purpose: str = Field(max_length=24)
    message: str = Field(max_length=500)
    daily: bool = False
    start_hour: int = Field(default=9, ge=0, le=23)
    end_hour: int = Field(default=17, ge=1, le=24)
    max_attempts: int = Field(default=2, ge=1, le=3)


class RehearseIn(_In):
    branch_id: str
    purpose: str = Field(max_length=24)
    message: str = Field(max_length=500)


class StatusIn(_In):
    status: str = Field(max_length=16)


@router.get("/ai/calls")
def ai_calls_overview(session: SessionDep, ctx: ContextDep) -> dict:
    return ai_calls.overview(session, ctx)


@router.post("/ai/calls", status_code=201)
def create_campaign(body: CampaignIn, session: SessionDep, ctx: ContextDep) -> dict:
    """A draft: it calls nobody until a manager starts it."""
    return ai_calls.save(session, ctx, None, **body.model_dump())


@router.post("/ai/calls/rehearse")
def rehearse(body: RehearseIn, session: SessionDep, ctx: ContextDep) -> dict:
    """The dialogue as text, for the browser to read aloud. Calls nobody."""
    return ai_calls.rehearse(session, ctx, **body.model_dump())


@router.get("/ai/calls/{campaign_id}")
def campaign(campaign_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return guard.hide(session, ctx, ai_calls.detail(session, ctx, campaign_id))


@router.put("/ai/calls/{campaign_id}")
def save_campaign(campaign_id: str, body: CampaignIn, session: SessionDep, ctx: ContextDep) -> dict:
    return ai_calls.save(session, ctx, campaign_id, **body.model_dump())


@router.get("/ai/calls/{campaign_id}/preview")
def preview_campaign(campaign_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """How many people it would call now, who is left out and why, and the text of the first call."""
    return ai_calls.preview(session, ctx, campaign_id)


@router.post("/ai/calls/{campaign_id}/status")
def campaign_status(campaign_id: str, body: StatusIn, session: SessionDep, ctx: ContextDep) -> dict:
    """``running``, ``paused`` or ``done``."""
    return ai_calls.set_status(session, ctx, campaign_id, body.status)


@router.post("/webhooks/ai-calls/{token}", include_in_schema=False)
async def ai_call_key(token: str, request: Request, session: SessionDep) -> list[dict]:
    """The key pressed during a call. The address holds a secret of that one call; the answer is the next thing said."""
    raw = await request.body()
    if len(raw) > 20_000:
        raise InvalidRequest("Too large", code="invalid_json")
    try:
        body = json.loads(raw or b"{}")
    except ValueError as exc:
        raise InvalidRequest("Body is not JSON", code="invalid_json") from exc
    return ai_calls.key_pressed(session, token, body if isinstance(body, dict) else {})


# ---------------------------------------------------------------- accounting


class TextIn(_In):
    text: str = Field(max_length=500)


class ConfirmIn(_In):
    payment_ids: list[str] = Field(min_length=1, max_length=500)


async def _file(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > ai_accounting.MAX_FILE:
        raise InvalidRequest("The file is larger than 5 MB", code="file_too_large")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > ai_accounting.MAX_FILE:
            raise InvalidRequest("The file is larger than 5 MB", code="file_too_large")
    return bytes(data)


@router.get("/ai/accounting/review")
def review(session: SessionDep, ctx: ContextDep, month: str | None = Query(default=None, max_length=7)) -> dict:
    """What in the month's books needs a look, worst first."""
    return ai_accounting.review(session, ctx, month)


@router.post("/ai/accounting/category")
def category(body: TextIn, session: SessionDep, ctx: ContextDep) -> dict:
    return ai_accounting.suggest_category(session, ctx, body.text)


@router.post("/ai/accounting/einvoice")
async def einvoice(request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    """A supplier's e-invoice (XML as the request body) into the fields of an expense. Not kept, nothing recorded."""
    return ai_accounting.read_einvoice(session, ctx, await _file(request))


@router.post("/ai/accounting/statement")
async def statement(request: Request, session: SessionDep, ctx: ContextDep, x_file_name: str = Header(default="", max_length=200)) -> dict:
    """A bank statement (CSV or XLSX as the request body) matched with the transfers waiting. Not kept, nothing confirmed."""
    return ai_accounting.match_statement(session, ctx, await _file(request), x_file_name)


@router.post("/ai/accounting/statement/confirm")
def confirm_statement(body: ConfirmIn, session: SessionDep, ctx: ContextDep) -> dict:
    return ai_accounting.confirm_matches(session, ctx, body.payment_ids)


# ---------------------------------------------------------------- the owner's brief


class TaskIn(_In):
    title: str = Field(max_length=300)
    detail: str | None = Field(default=None, max_length=1000)
    link: str | None = Field(default=None, max_length=200)
    assigned_user_id: str
    due_on: date


class DoneIn(_In):
    note: str | None = Field(default=None, max_length=1000)


@router.get("/ai/brief")
def brief(session: SessionDep, ctx: ContextDep) -> dict:
    return ai_owner.brief(session, ctx)


@router.get("/ai/tasks")
def tasks(session: SessionDep, ctx: ContextDep) -> dict:
    """Work given to me from the brief, and what I gave to others."""
    return ai_owner.tasks(session, ctx)


@router.get("/ai/tasks/people")
def task_people(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return ai_owner.people(session, ctx)


@router.post("/ai/tasks", status_code=201)
def assign(body: TaskIn, session: SessionDep, ctx: ContextDep) -> dict:
    return ai_owner.assign(session, ctx, **body.model_dump())


@router.post("/ai/tasks/{task_id}/done")
def finish(task_id: str, body: DoneIn, session: SessionDep, ctx: ContextDep) -> dict:
    return ai_owner.finish(session, ctx, task_id, body.note)
