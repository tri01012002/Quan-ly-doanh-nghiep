"""Channel accounts (admin) and the Messenger / Zalo OA webhooks."""

from __future__ import annotations

import json

from fastapi import APIRouter, BackgroundTasks, Query, Request, status
from fastapi.responses import PlainTextResponse

from spa.ai import runner
from spa.api.deps import ContextDep, SessionDep
from spa.config import settings
from spa.errors import Forbidden, InvalidRequest
from spa.models import ChannelAccount
from spa.schemas.chat import ChannelAccountIn, ChannelAccountOut, ChannelAccountUpdate
from spa.services import channels, daily_report, marketing

router = APIRouter(tags=["channels"])


def _out(account: ChannelAccount) -> ChannelAccountOut:
    return ChannelAccountOut.model_validate(account).model_copy(update={"has_access_token": bool(account.access_token)})


@router.post("/channel-accounts", response_model=ChannelAccountOut, status_code=status.HTTP_201_CREATED)
def create_account(body: ChannelAccountIn, session: SessionDep, ctx: ContextDep):
    """Connect a Facebook Page, Zalo OA, ZNS sender or web chat widget (web chat gets a public widget key)."""
    return _out(channels.create_account(session, ctx, **body.model_dump()))


@router.get("/channel-accounts", response_model=list[ChannelAccountOut])
def list_accounts(session: SessionDep, ctx: ContextDep):
    return [_out(a) for a in channels.list_accounts(session, ctx)]


@router.patch("/channel-accounts/{account_id}", response_model=ChannelAccountOut)
def update_account(account_id: str, body: ChannelAccountUpdate, session: SessionDep, ctx: ContextDep):
    return _out(channels.update_account(session, ctx, account_id, **body.model_dump(exclude_unset=True)))


def _load_json(raw: bytes) -> dict:
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise InvalidRequest("Body is not JSON") from exc
    if not isinstance(body, dict):
        raise InvalidRequest("Body is not a JSON object")
    return body


# --------------------------------------------------------------------------- Messenger


@router.get("/webhooks/messenger", response_class=PlainTextResponse, include_in_schema=False)
def messenger_verify(
    mode: str = Query(alias="hub.mode", default=""),
    token: str = Query(alias="hub.verify_token", default=""),
    challenge: str = Query(alias="hub.challenge", default=""),
):
    """Meta calls this once when the webhook is set up."""
    if mode == "subscribe" and settings.META_VERIFY_TOKEN and token == settings.META_VERIFY_TOKEN:
        return challenge
    raise Forbidden("Webhook verification failed", code="webhook_verification_failed")


@router.post("/webhooks/messenger", include_in_schema=False)
async def messenger_events(request: Request, session: SessionDep, background: BackgroundTasks) -> dict:
    raw = await request.body()
    if not channels.verify_meta_signature(raw, request.headers.get("X-Hub-Signature-256")):
        raise Forbidden("Invalid signature", code="invalid_signature")
    body = _load_json(raw)
    if body.get("object") != "page":
        return {"status": "ignored"}
    for entry in body.get("entry") or []:
        account = channels.account_by_external(session, "messenger", str(entry.get("id", "")))
        if account is None:
            continue
        for change in entry.get("changes") or []:  # comments on the page's posts
            value = change.get("value")
            if change.get("field") != "feed" or not isinstance(value, dict):
                continue
            # Followed in Marketing > Bình luận until answered; a new one also goes to the inbox, where staff answer it.
            marketing.receive_comment(session, account, value)
            if value.get("item") == "comment" and value.get("verb") == "add" and value.get("comment_id") and \
                    str((value.get("from") or {}).get("id")) != str(entry.get("id")):
                channels.receive_comment(session, account, value)
        for event in entry.get("messaging") or []:
            message = event.get("message")
            if not isinstance(message, dict):
                continue  # delivery / read receipts
            text = message.get("text") or ("(khách gửi tệp đính kèm)" if message.get("attachments") else "")
            if message.get("is_echo"):
                channels.record_page_echo(session, account, external_user_id=str(event["recipient"]["id"]),
                                          text=text, external_message_id=message.get("mid"))
                continue
            intake = channels.receive_customer_message(
                session, account, external_user_id=str(event["sender"]["id"]), text=text,
                external_message_id=message.get("mid"),
            )
            if intake.should_process:
                background.add_task(runner.process_in_background, intake.conversation.id)
    return {"status": "ok"}


# --------------------------------------------------------------------------- Zalo OA


@router.post("/webhooks/zalo", include_in_schema=False)
async def zalo_events(request: Request, session: SessionDep, background: BackgroundTasks) -> dict:
    raw = await request.body()
    body = _load_json(raw)
    if not channels.verify_zalo_signature(raw, request.headers.get("X-ZEvent-Signature"),
                                          str(body.get("timestamp", "")) or None):
        raise Forbidden("Invalid signature", code="invalid_signature")
    event_name = str(body.get("event_name", ""))
    message = body.get("message") or {}
    if event_name.startswith("user_send_"):
        account = channels.account_by_external(session, "zalo_oa", str((body.get("recipient") or {}).get("id", "")))
        if account is None:
            return {"status": "ignored"}
        # "BC 123456" / "HỦY BC" from staff linking their Zalo for the daily report: not a customer message.
        if daily_report.handle_zalo_command(session, account, str(body["sender"]["id"]), message.get("text") or "",
                                            message.get("msg_id")):
            return {"status": "ok"}
        intake = channels.receive_customer_message(
            session, account, external_user_id=str(body["sender"]["id"]),
            text=message.get("text") or "(khách gửi tệp đính kèm)", external_message_id=message.get("msg_id"),
        )
        if intake.should_process:
            background.add_task(runner.process_in_background, intake.conversation.id)
    elif event_name.startswith("oa_send_"):
        account = channels.account_by_external(session, "zalo_oa", str((body.get("sender") or {}).get("id", "")))
        if account is not None:
            channels.record_page_echo(session, account, external_user_id=str(body["recipient"]["id"]),
                                      text=message.get("text") or "", external_message_id=message.get("msg_id"))
    return {"status": "ok"}
