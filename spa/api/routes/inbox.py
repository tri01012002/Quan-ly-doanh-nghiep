"""Shared inbox for staff: conversations from every channel, AI handoffs on top."""

from __future__ import annotations

from fastapi import APIRouter, Query

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.chat import ConversationDetailOut, ConversationOut, LinkCustomerIn, ReplyIn, StaffMessageOut
from spa.services import conversations

router = APIRouter(prefix="/conversations", tags=["inbox"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(session: SessionDep, ctx: ContextDep, status: str | None = "open",
                       needs_human: bool | None = None, mode: str | None = None, channel: str | None = None,
                       limit: int = Query(default=100, ge=1, le=500)):
    items = conversations.list_conversations(session, ctx, status=status, needs_human=needs_human, mode=mode,
                                             channel=channel, limit=limit)
    return conversations.summaries(session, items)


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(conversation_id: str, session: SessionDep, ctx: ContextDep):
    conversation = conversations.get_conversation(session, ctx, conversation_id)
    messages = conversations.list_messages(session, conversation.id, limit=500)
    out = conversations.summaries(session, [conversation])[0]
    return ConversationDetailOut(**out, messages=[StaffMessageOut.model_validate(m) for m in messages],
                                 bookings=conversations.linked_bookings(session, conversation.id))


@router.post("/{conversation_id}/reply", response_model=StaffMessageOut, status_code=201)
def reply(conversation_id: str, body: ReplyIn, session: SessionDep, ctx: ContextDep):
    """Send a staff reply; the assistant stays silent in this conversation until handed back."""
    return conversations.staff_reply(session, ctx, conversation_id, body.text)


@router.post("/{conversation_id}/take-over", response_model=ConversationOut)
def take_over(conversation_id: str, session: SessionDep, ctx: ContextDep):
    return conversations.take_over(session, ctx, conversation_id)


@router.post("/{conversation_id}/hand-back", response_model=ConversationOut)
def hand_back(conversation_id: str, session: SessionDep, ctx: ContextDep):
    """Let the assistant answer again (from the customer's next message)."""
    return conversations.hand_back_to_ai(session, ctx, conversation_id)


@router.post("/{conversation_id}/close", response_model=ConversationOut)
def close(conversation_id: str, session: SessionDep, ctx: ContextDep):
    return conversations.close(session, ctx, conversation_id)


@router.post("/{conversation_id}/link-customer", response_model=ConversationOut)
def link_customer(conversation_id: str, body: LinkCustomerIn, session: SessionDep, ctx: ContextDep):
    return conversations.link_customer(session, ctx, conversation_id, body.customer_id)
