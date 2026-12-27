"""Telesale call centre: accounts and agent ids, the call script, calls, statistics, webhooks."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import FileResponse

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.errors import Forbidden, InvalidRequest, NotFound
from spa.schemas.api import CallAccountIn, CallAccountUpdate, CallAgentIn, CallScriptIn
from spa.schemas.operations import CallSummaryIn, CallTranscriptIn
from spa.services import calls, guard, security

router = APIRouter(tags=["call centre"])

_MEDIA = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}


@router.get("/call-accounts")
def list_accounts(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return [calls.account_out(a) for a in calls.list_accounts(session, ctx)]


@router.post("/call-accounts", status_code=status.HTTP_201_CREATED)
def create_account(body: CallAccountIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Connect a call centre. The response gives the webhook path to enter in the call centre's settings."""
    return calls.account_out(calls.create_account(session, ctx, **body.model_dump()))


@router.patch("/call-accounts/{account_id}")
def update_account(account_id: str, body: CallAccountUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.account_out(calls.update_account(session, ctx, account_id, **body.model_dump(exclude_unset=True)))


@router.get("/call-accounts/{account_id}/agents")
def list_agents(account_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """Agent ids linked to employees, and agent ids seen on calls that nobody is linked to yet."""
    return calls.list_agents(session, ctx, account_id)


@router.put("/call-accounts/{account_id}/agents")
def set_agent(account_id: str, body: CallAgentIn, session: SessionDep, ctx: ContextDep) -> dict:
    calls.set_agent(session, ctx, account_id, agent_ref=body.agent_ref, employee_id=body.employee_id)
    return calls.list_agents(session, ctx, account_id)


@router.delete("/call-agents/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: str, session: SessionDep, ctx: ContextDep):
    calls.delete_agent(session, ctx, agent_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/call-script")
def get_script(session: SessionDep, ctx: ContextDep) -> dict:
    return calls.get_script(session, ctx)


@router.put("/call-script")
def update_script(body: CallScriptIn, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.update_script(session, ctx, criteria=body.criteria, min_talk_seconds=body.min_talk_seconds)


@router.get("/calls/setup-status")
def setup_status(session: SessionDep, ctx: ContextDep) -> dict:
    """Whether speech-to-text and the AI are configured (without them calls are counted but not scored)."""
    return calls.setup_status(session, ctx)


@router.get("/calls/summary")
def summary(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.summary(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day)


@router.get("/calls")
def list_calls(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep,
               employee_id: str | None = None, outcome: str | None = None) -> list[dict]:
    """Managers see every call of the branch; other staff only their own."""
    return guard.hide(session, ctx, calls.list_calls(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day,
                            employee_id=employee_id, outcome=outcome), strangers=True)


@router.get("/calls/{call_id}")
def get_call(call_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    out = calls.get_call(session, ctx, call_id)
    # The list hides every number, unknown callers' too; opening a call shows it.
    security.record(session, ctx, "customer", out.get("customer_id") or call_id, label="Từ cuộc gọi", ip=client_ip(request))
    return out


@router.get("/calls/{call_id}/recording")
def recording(call_id: str, session: SessionDep, ctx: ContextDep):
    path = calls.recording_path(session, ctx, call_id)
    return FileResponse(path, media_type=_MEDIA.get(path.suffix, "application/octet-stream"),
                        headers={"Cache-Control": "no-store"})


@router.put("/calls/{call_id}/summary")
def save_summary(call_id: str, body: CallSummaryIn, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.save_summary(session, ctx, call_id, body.summary)


@router.put("/calls/{call_id}/transcript")
def set_transcript(call_id: str, body: CallTranscriptIn, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.set_transcript(session, ctx, call_id, body.transcript)


@router.post("/calls/{call_id}/rescore")
def rescore(call_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return calls.rescore(session, ctx, call_id)


# --------------------------------------------------------------------------- webhooks


def _body(raw: bytes) -> dict:
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise InvalidRequest("Body is not JSON", code="invalid_json") from exc
    if not isinstance(body, dict):
        raise InvalidRequest("Body must be a JSON object", code="invalid_json")
    return body


@router.post("/webhooks/calls/stringee/{key}", include_in_schema=False)
async def stringee_events(key: str, request: Request, session: SessionDep) -> dict:
    """Stringee event URL: end-of-call events and recording callbacks, signed X-STRINGEE-SIGNATURE."""
    account = calls.account_by_key(session, "stringee", key)
    if account is None:
        raise NotFound("Unknown call centre")
    raw = await request.body()
    if not calls.verify_stringee(account, raw, request.headers.get("X-STRINGEE-SIGNATURE")):
        raise Forbidden("Invalid signature", code="invalid_signature")
    return {"status": calls.handle_stringee(session, account, _body(raw))}


@router.post("/webhooks/calls/generic/{key}", include_in_schema=False)
async def generic_events(key: str, request: Request, session: SessionDep) -> dict:
    """Generic call record (see README), signed X-Signature: sha256=<hex HMAC-SHA256 of the body>."""
    account = calls.account_by_key(session, "generic", key)
    if account is None:
        raise NotFound("Unknown call centre")
    raw = await request.body()
    if not calls.verify_generic(account, raw, request.headers.get("X-Signature")):
        raise Forbidden("Invalid signature", code="invalid_signature")
    call = calls.record_call(session, account, calls.parse_generic(_body(raw)))
    return {"status": "ok", "call_id": call.id}
