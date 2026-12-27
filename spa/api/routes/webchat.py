"""Public web chat for the spa's website widget. No staff login: each conversation has a secret token.

The website adds ``<script src=".../public/webchat/widget.js" data-widget="wc_...">``; that loader
opens ``/{widget_key}/frame`` (served here) in an iframe, which calls the endpoints below.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Header, Request, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select

from spa import timeutil
from spa.ai import runner
from spa.api.deps import SessionDep
from spa.config import settings
from spa.errors import NotFound, TooManyRequests, Unauthorized
from spa.models import ChannelAccount, Conversation, Message
from spa.schemas.chat import WebChatMessageIn, WebChatMessageOut, WebChatStartIn, WebChatStartOut
from spa.services import channels, conversations, webchat

ASSETS = Path(__file__).resolve().parents[2] / "static" / "webchat"

router = APIRouter(prefix="/public/webchat", tags=["web chat (public)"])
TokenHeader = Annotated[str | None, Header(alias="X-Chat-Token")]


@router.post("/{widget_key}/conversations", response_model=WebChatStartOut, status_code=status.HTTP_201_CREATED)
def start(widget_key: str, body: WebChatStartIn, session: SessionDep, request: Request):
    account = _widget(session, widget_key)
    webchat.check_start_rate(request.client.host if request.client else "unknown")
    conversation = channels.get_or_create_conversation(session, account, "web_" + secrets.token_hex(12),
                                                       body.display_name)
    token, token_hash = channels.new_webchat_token()
    conversation.web_token_hash = token_hash
    session.commit()
    return WebChatStartOut(conversation_id=conversation.id, token=token)


def _widget(session, widget_key: str) -> ChannelAccount:
    account = channels.account_by_external(session, "webchat", widget_key)
    if account is None:
        raise NotFound("Unknown widget")
    return account


@router.get("/{widget_key}/config")
def widget_config(widget_key: str, session: SessionDep, lang: Literal["vi", "en"] = "vi"):
    """Title, greeting and colour for the widget; the header always says when an AI replies."""
    return webchat.public_config(session, _widget(session, widget_key), lang)


def _asset(name: str, media_type: str) -> Response:
    return Response((ASSETS / name).read_bytes(), media_type=media_type,
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.get("/widget.js", include_in_schema=False)
def loader_script():
    return _asset("loader.js", "text/javascript; charset=utf-8")


@router.get("/assets/frame.js", include_in_schema=False)
def frame_script():
    return _asset("frame.js", "text/javascript; charset=utf-8")


@router.get("/assets/frame.css", include_in_schema=False)
def frame_style():
    return _asset("frame.css", "text/css; charset=utf-8")


@router.get("/{widget_key}/frame", response_class=HTMLResponse, include_in_schema=False)
def frame(widget_key: str, session: SessionDep):
    """The chat page shown inside the iframe. Only the websites listed in the widget settings may embed it."""
    account = channels.account_by_external(session, "webchat", widget_key)
    if account is None:
        return HTMLResponse("<!doctype html><meta charset=utf-8><p>Khung chat chưa được bật.</p>", status_code=404)
    csp = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
           f"base-uri 'none'; form-action 'none'; frame-ancestors {webchat.frame_ancestors(account)}")
    return HTMLResponse((ASSETS / "frame.html").read_text(encoding="utf-8"), headers={
        "Content-Security-Policy": csp, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    })


def _conversation(session, conversation_id: str, token: str | None) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None or conversation.channel != "webchat" or not channels.check_webchat_token(conversation, token):
        raise Unauthorized("Unknown conversation or wrong token")
    return conversation


@router.post("/conversations/{conversation_id}/messages", response_model=WebChatMessageOut,
             status_code=status.HTTP_201_CREATED)
def send(conversation_id: str, body: WebChatMessageIn, session: SessionDep, background: BackgroundTasks,
         x_chat_token: TokenHeader = None):
    conversation = _conversation(session, conversation_id, x_chat_token)
    recent = session.execute(
        select(func.count()).select_from(Message).where(
            Message.conversation_id == conversation.id, Message.direction == "in",
            Message.created_at >= timeutil.now() - timedelta(minutes=10),
        )
    ).scalar_one()
    if recent >= settings.WEBCHAT_MAX_MESSAGES_PER_10_MIN:
        raise TooManyRequests("Too many messages, please wait a moment")
    account = session.get(ChannelAccount, conversation.channel_account_id)
    intake = channels.receive_customer_message(
        session, account, external_user_id=conversation.external_user_id, text=body.text,
        external_message_id=body.client_message_id,
    )
    if intake.should_process:
        background.add_task(runner.process_in_background, conversation.id)
    return intake.message or session.execute(
        select(Message).where(Message.conversation_id == conversation.id,
                              Message.external_id == body.client_message_id)
    ).scalar_one()


@router.get("/conversations/{conversation_id}/messages", response_model=list[WebChatMessageOut])
def poll(conversation_id: str, session: SessionDep, after: str | None = None, x_chat_token: TokenHeader = None):
    """Messages after ``after`` (a message id); poll every few seconds."""
    conversation = _conversation(session, conversation_id, x_chat_token)
    return conversations.list_messages(session, conversation.id, after_id=after)
