"""Channel accounts, webhook signature checks and inbound message intake.

Intake only stores messages (idempotently, by the channel's message id) and
returns quickly; answering happens in ``spa.ai.runner`` so a webhook never
waits on the LLM and a crash never loses a message.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import InvalidRequest, NotFound
from spa.models import ChannelAccount, Conversation, Message, OutboundMessage
from spa.models.conversation import CHANNELS
from spa.services.conversations import next_seq
from spa.services import permissions
from spa.tenancy import TenantContext, load_branch

MAX_TEXT_LENGTH = 4000


# --------------------------------------------------------------------------- accounts


def create_account(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str,
    channel: str,
    display_name: str,
    external_id: str | None = None,
    access_token: str | None = None,
    config: dict | None = None,
    ai_enabled: bool = True,
) -> ChannelAccount:
    ctx = permissions.require(session, ctx, "channels.configure")
    if channel not in CHANNELS:
        raise InvalidRequest(f"channel must be one of {CHANNELS}")
    load_branch(session, ctx, branch_id)
    if channel == "webchat":
        # The widget key is public (embedded in the website); it only routes messages.
        external_id = "wc_" + secrets.token_urlsafe(18)
        config = _with_widget(config)
    elif not external_id:
        raise InvalidRequest("external_id (Page id / OA id) is required for this channel")
    account = ChannelAccount(
        organization_id=ctx.organization_id, branch_id=branch_id, channel=channel, external_id=external_id,
        display_name=display_name, access_token=access_token, config_json=json.dumps(config or {}),
        ai_enabled=ai_enabled,
    )
    session.add(account)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise InvalidRequest("This channel account is already connected", code="channel_account_exists") from exc
    return account


def get_account(session: Session, ctx: TenantContext, account_id: str) -> ChannelAccount:
    account = session.get(ChannelAccount, account_id)
    if account is None or account.organization_id != ctx.organization_id:
        raise NotFound("Channel account not found")
    ctx.check_branch(account.branch_id)
    return account


def update_account(session: Session, ctx: TenantContext, account_id: str, **fields) -> ChannelAccount:
    ctx = permissions.require(session, ctx, "channels.configure")
    account = get_account(session, ctx, account_id)
    if "config" in fields:
        config = fields.pop("config") or {}
        if account.channel == "webchat":
            config = _with_widget(config)
        account.config_json = json.dumps(config)
    for name, value in fields.items():
        setattr(account, name, value)
    if fields.get("access_token"):  # connected again: what was waiting goes out now
        session.execute(update(OutboundMessage).where(OutboundMessage.channel_account_id == account.id,
                                                      OutboundMessage.status == "pending").values(next_attempt_at=timeutil.now()))
    session.commit()
    return account


def _with_widget(config: dict | None) -> dict:
    from spa.services.webchat import normalize_widget_config

    config = dict(config or {})
    widget = normalize_widget_config(config.get("widget"))
    if widget:
        config["widget"] = widget
    else:
        config.pop("widget", None)
    return config


def list_accounts(session: Session, ctx: TenantContext) -> list[ChannelAccount]:
    ctx = permissions.require(session, ctx, "channels.view")
    query = select(ChannelAccount).where(ChannelAccount.organization_id == ctx.organization_id)
    query = query.where(ctx.only(ChannelAccount.branch_id))
    return list(session.execute(query.order_by(ChannelAccount.created_at)).scalars())


def account_by_external(session: Session, channel: str, external_id: str) -> ChannelAccount | None:
    return session.execute(
        select(ChannelAccount).where(
            ChannelAccount.channel == channel,
            ChannelAccount.external_id == external_id,
            ChannelAccount.is_active.is_(True),
        )
    ).scalar_one_or_none()


def account_config(account: ChannelAccount) -> dict:
    return json.loads(account.config_json or "{}")


# --------------------------------------------------------------------------- signatures


def verify_meta_signature(raw_body: bytes, header: str | None) -> bool:
    """X-Hub-Signature-256: 'sha256=' + HMAC-SHA256(app secret, raw body)."""
    if not settings.META_APP_SECRET or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(settings.META_APP_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def verify_zalo_signature(raw_body: bytes, header: str | None, timestamp: str | None) -> bool:
    """X-ZEvent-Signature: 'mac=' + sha256(app_id + raw body + timestamp + OA secret key).

    Check this formula against Zalo's current webhook documentation when the OA is connected.
    """
    if not settings.ZALO_OA_SECRET_KEY or not header or not timestamp:
        return False
    payload = settings.ZALO_APP_ID + raw_body.decode("utf-8") + timestamp + settings.ZALO_OA_SECRET_KEY
    expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("mac="))


# --------------------------------------------------------------------------- intake


@dataclass
class Intake:
    conversation: Conversation
    message: Message | None  # None when this was a duplicate delivery
    should_process: bool


def get_or_create_conversation(
    session: Session, account: ChannelAccount, external_user_id: str, display_name: str | None = None
) -> Conversation:
    conversation = session.execute(
        select(Conversation).where(
            Conversation.channel_account_id == account.id, Conversation.external_user_id == external_user_id
        )
    ).scalar_one_or_none()
    if conversation is not None:
        return conversation
    conversation = Conversation(
        organization_id=account.organization_id, branch_id=account.branch_id, channel_account_id=account.id,
        channel=account.channel, external_user_id=external_user_id, display_name=display_name,
        mode="ai" if account.ai_enabled else "human",
    )
    session.add(conversation)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return session.execute(
            select(Conversation).where(
                Conversation.channel_account_id == account.id, Conversation.external_user_id == external_user_id
            )
        ).scalar_one()
    return conversation


def receive_customer_message(
    session: Session,
    account: ChannelAccount,
    *,
    external_user_id: str,
    text: str,
    external_message_id: str | None,
    display_name: str | None = None,
    received_at: datetime | None = None,
) -> Intake:
    """Store an inbound customer message once. Webhook retries with the same id are ignored."""
    text = text.strip()[:MAX_TEXT_LENGTH]
    now = received_at or timeutil.now()
    conversation = get_or_create_conversation(session, account, external_user_id, display_name)
    if external_message_id:
        duplicate = session.execute(
            select(Message.id).where(
                Message.conversation_id == conversation.id, Message.external_id == external_message_id
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            session.commit()
            return Intake(conversation, None, False)
    message = Message(
        organization_id=account.organization_id, conversation_id=conversation.id,
        seq=next_seq(session, conversation.id), direction="in",
        sender_type="customer", text=text or "(tin nhắn không có chữ)", external_id=external_message_id,
        created_at=now,
    )
    session.add(message)
    if conversation.status == "closed":
        conversation.status = "open"
    conversation.last_inbound_at = now
    conversation.last_message_at = now
    if display_name and not conversation.display_name:
        conversation.display_name = display_name
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # concurrent duplicate delivery
        return Intake(conversation, None, False)
    return Intake(conversation, message, True)


def receive_comment(session: Session, account: ChannelAccount, value: dict) -> None:
    """A comment under a Page post: into the inbox for a person. The assistant never answers in public."""
    sender = value.get("from") or {}
    intake = receive_customer_message(
        session, account, external_user_id=f"comment:{sender.get('id') or value['comment_id']}"[:128],
        text=f"[Bình luận bài viết] {value.get('message') or '(không có chữ)'}",
        external_message_id=str(value["comment_id"])[:128], display_name=sender.get("name"))
    if intake.should_process:
        intake.message.processed_at = timeutil.now()
        intake.conversation.mode, intake.conversation.needs_human = "human", True
        intake.conversation.handoff_reason = "comment"
        session.commit()


def record_page_echo(session: Session, account: ChannelAccount, *, external_user_id: str, text: str,
                     external_message_id: str | None) -> None:
    """A message the Page sent from outside this system (e.g. staff in Meta Business Suite).

    Our own sends echo back too; those are recognised by their message id and ignored.
    Otherwise a person answered directly, so the assistant steps back.
    """
    from spa.models import OutboundMessage

    if external_message_id and session.execute(
        select(OutboundMessage.id).where(OutboundMessage.external_id == external_message_id)
    ).first():
        return
    conversation = get_or_create_conversation(session, account, external_user_id)
    if external_message_id and session.execute(
        select(Message.id).where(Message.conversation_id == conversation.id, Message.external_id == external_message_id)
    ).first():
        return
    now = timeutil.now()
    session.add(Message(
        organization_id=account.organization_id, conversation_id=conversation.id,
        seq=next_seq(session, conversation.id), direction="out",
        sender_type="staff", text=text.strip()[:MAX_TEXT_LENGTH] or "(tin nhắn không có chữ)",
        external_id=external_message_id, delivery_status="sent", created_at=now,
    ))
    conversation.mode = "human"
    conversation.needs_human = False
    conversation.last_message_at = now
    try:
        session.commit()
    except IntegrityError:
        session.rollback()


def new_webchat_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(24)
    return token, hashlib.sha256(token.encode()).hexdigest()


def check_webchat_token(conversation: Conversation, token: str | None) -> bool:
    if not token or not conversation.web_token_hash:
        return False
    return hmac.compare_digest(conversation.web_token_hash, hashlib.sha256(token.encode()).hexdigest())
