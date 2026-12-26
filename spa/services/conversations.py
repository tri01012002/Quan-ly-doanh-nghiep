"""Shared inbox: take over from the assistant, reply, hand back, close. The owner and managers see every conversation
(of their branch); other staff see their own customers' and those nobody has taken yet, so new people get an answer."""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import and_, case, or_, select, update
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Booking, ChannelAccount, Conversation, Customer, Message, OutboundMessage, Service
from spa.services import customers as customer_records, permissions
from spa.tenancy import TenantContext



def _own_or_free(session: Session, ctx: TenantContext):
    nobodys = select(Customer.id).where(Customer.organization_id == ctx.organization_id, Customer.assigned_user_id.is_(None))
    return or_(
        Conversation.assigned_user_id == ctx.user_id,
        Conversation.customer_id.in_(select(Customer.id).where(customer_records.visible_condition(session, ctx))),
        and_(Conversation.assigned_user_id.is_(None),
             or_(Conversation.customer_id.is_(None), Conversation.customer_id.in_(nobodys))))


def get_conversation(session: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    ctx = permissions.require(session, ctx, "inbox.view")
    conversation = session.get(Conversation, conversation_id)
    if conversation is None or conversation.organization_id != ctx.organization_id:
        raise NotFound("Conversation not found")
    ctx.check_branch(conversation.branch_id)
    if customer_records.own_only(session, ctx) and session.execute(select(Conversation.id).where(
            Conversation.id == conversation.id, _own_or_free(session, ctx))).first() is None:
        raise NotFound("Conversation not found")  # a colleague's customer: same answer as a missing one
    return conversation


def list_conversations(
    session: Session,
    ctx: TenantContext,
    *,
    status: str | None = "open",
    needs_human: bool | None = None,
    mode: str | None = None,
    channel: str | None = None,
    limit: int = 100,
) -> list[Conversation]:
    """Newest activity first, with conversations waiting for a person on top."""
    ctx = permissions.require(session, ctx, "inbox.view")
    query = select(Conversation).where(Conversation.organization_id == ctx.organization_id)
    query = query.where(ctx.only(Conversation.branch_id))
    if customer_records.own_only(session, ctx):
        query = query.where(_own_or_free(session, ctx))
    if status:
        query = query.where(Conversation.status == status)
    if needs_human is not None:
        query = query.where(Conversation.needs_human.is_(needs_human))
    if mode:
        query = query.where(Conversation.mode == mode)
    if channel:
        query = query.where(Conversation.channel == channel)
    query = query.order_by(
        case((Conversation.needs_human.is_(True), 0), else_=1), Conversation.last_message_at.desc()
    ).limit(min(limit, 500))
    return list(session.execute(query).scalars())


def next_seq(session: Session, conversation_id: str) -> int:
    """Take the next message number for a conversation (row update, so concurrent writers serialize)."""
    session.execute(
        update(Conversation).where(Conversation.id == conversation_id)
        .values(message_seq=Conversation.message_seq + 1)
        .execution_options(synchronize_session=False)
    )
    return session.execute(select(Conversation.message_seq).where(Conversation.id == conversation_id)).scalar_one()


def summaries(session: Session, items: list[Conversation]) -> list[dict]:
    """Inbox rows: conversation fields plus customer name and the last message."""
    if not items:
        return []
    ids = [c.id for c in items]
    last = {m.conversation_id: m for m in session.execute(
        select(Message).join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.conversation_id.in_(ids), Message.seq == Conversation.message_seq)
    ).scalars()}
    names = dict(session.execute(
        select(Customer.id, Customer.full_name).where(Customer.id.in_({c.customer_id for c in items if c.customer_id}))
    ).all())
    rows = []
    for c in items:
        message = last.get(c.id)
        rows.append({
            **{col.name: getattr(c, col.name) for col in Conversation.__table__.columns},
            "customer_name": names.get(c.customer_id),
            "last_message_text": message.text[:160] if message else None,
            "last_message_sender": message.sender_type if message else None,
        })
    return rows


def linked_bookings(session: Session, conversation_id: str) -> list[dict]:
    from spa.services.bookings import effective_status

    rows = session.execute(
        select(Booking, Service.name).join(Service, Service.id == Booking.service_id)
        .where(Booking.conversation_id == conversation_id).order_by(Booking.created_at)
    ).all()
    return [{"id": b.id, "service_name": name, "start_at": b.start_at, "status": effective_status(b),
             "price_vnd": b.price_vnd} for b, name in rows]


def list_messages(session: Session, conversation_id: str, *, after_id: str | None = None,
                  limit: int = 200) -> list[Message]:
    query = select(Message).where(Message.conversation_id == conversation_id)
    if after_id:
        anchor = session.get(Message, after_id)
        if anchor is not None and anchor.conversation_id == conversation_id:
            query = query.where(Message.seq > anchor.seq)
    query = query.order_by(Message.seq).limit(limit)
    return list(session.execute(query).scalars())


def add_outbound(
    session: Session,
    conversation: Conversation,
    *,
    text: str,
    sender_type: str,
    sender_user_id: str | None = None,
    meta: dict | None = None,
) -> Message:
    """Store a reply and, for external channels, queue it for delivery. Caller commits."""
    now = timeutil.now()
    external = conversation.channel != "webchat"
    message = Message(
        organization_id=conversation.organization_id, conversation_id=conversation.id,
        seq=next_seq(session, conversation.id), direction="out",
        sender_type=sender_type, sender_user_id=sender_user_id, text=text,
        delivery_status="pending" if external else "not_required",
        meta_json=json.dumps(meta or {}, ensure_ascii=False, default=str), created_at=now,
    )
    session.add(message)
    session.flush()
    payload = {"text": text}
    if conversation.external_user_id.startswith("comment:"):
        # A Page comment is answered under the comment itself: the last one this person wrote.
        payload["comment_id"] = session.execute(
            select(Message.external_id).where(Message.conversation_id == conversation.id, Message.direction == "in",
                                              Message.external_id.is_not(None)).order_by(Message.seq.desc())).scalars().first()
    if external:
        session.add(OutboundMessage(
            organization_id=conversation.organization_id, channel_account_id=conversation.channel_account_id,
            channel=conversation.channel, recipient=conversation.external_user_id, kind="chat_reply",
            payload_json=json.dumps(payload, ensure_ascii=False), message_id=message.id,
            idempotency_key=f"msg:{message.id}", next_attempt_at=now,
        ))
    conversation.last_message_at = now
    return message


def _check_reply_window(conversation: Conversation) -> None:
    if conversation.channel != "messenger" or conversation.last_inbound_at is None or \
            conversation.external_user_id.startswith("comment:"):  # the 24 hours are for Messenger, not for comments
        return
    window = timedelta(hours=settings.MESSENGER_REPLY_WINDOW_HOURS)
    if timeutil.now() - conversation.last_inbound_at > window:
        raise Conflict(
            "Messenger only allows replies within 24 hours of the customer's last message; call the customer instead",
            code="messaging_window_closed",
        )


def staff_reply(session: Session, ctx: TenantContext, conversation_id: str, text: str) -> Message:
    permissions.require(session, ctx, "inbox.reply")
    conversation = get_conversation(session, ctx, conversation_id)
    text = text.strip()
    if not text:
        raise InvalidRequest("text is empty")
    _check_reply_window(conversation)
    # Replying means a person is handling it now; the assistant stays quiet.
    conversation.mode = "human"
    conversation.needs_human = False
    conversation.assigned_user_id = conversation.assigned_user_id or ctx.user_id
    message = add_outbound(session, conversation, text=text, sender_type="staff", sender_user_id=ctx.user_id)
    session.commit()
    return message


def take_over(session: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    permissions.require(session, ctx, "inbox.reply")
    conversation = get_conversation(session, ctx, conversation_id)
    conversation.mode = "human"
    conversation.needs_human = False
    conversation.assigned_user_id = ctx.user_id
    session.commit()
    return conversation


def hand_back_to_ai(session: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    permissions.require(session, ctx, "inbox.reply")
    conversation = get_conversation(session, ctx, conversation_id)
    account = session.get(ChannelAccount, conversation.channel_account_id)
    if account is None or not account.ai_enabled:
        raise Conflict("The assistant is turned off for this channel", code="ai_disabled")
    conversation.mode = "ai"
    conversation.needs_human = False
    conversation.handoff_reason = None
    conversation.assigned_user_id = None
    # Messages staff already saw must not be answered again by the assistant.
    now = timeutil.now()
    for message in session.execute(
        select(Message).where(Message.conversation_id == conversation.id, Message.direction == "in",
                              Message.processed_at.is_(None))
    ).scalars():
        message.processed_at = now
    session.commit()
    return conversation


def close(session: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    permissions.require(session, ctx, "inbox.reply")
    conversation = get_conversation(session, ctx, conversation_id)
    conversation.status = "closed"
    conversation.needs_human = False
    session.commit()
    return conversation


def link_customer(session: Session, ctx: TenantContext, conversation_id: str, customer_id: str) -> Conversation:
    permissions.require(session, ctx, "inbox.reply")
    conversation = get_conversation(session, ctx, conversation_id)
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or customer.deleted_at is not None:
        raise NotFound("Customer not found")
    if customer.assigned_user_id is not None and customer_records.own_only(session, ctx) and \
            not customer_records.can_see(session, ctx, customer):
        raise NotFound("Customer not found")  # linking a colleague's customer would open their record
    conversation.customer_id = customer.id
    session.commit()
    return conversation
