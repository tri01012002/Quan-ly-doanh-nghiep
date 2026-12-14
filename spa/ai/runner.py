"""Answers conversations that have unprocessed customer messages.

One worker at a time per conversation (a lease row update), several customer
messages sent in a burst are answered together, and no database transaction
stays open while the model is thinking.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from spa import timeutil
from spa.ai import guardrails
from spa.ai.agent import run_turn
from spa.config import settings
from spa.core.llm.provider import LLMProvider, OpenAIProvider, OpenAISettings
from spa.models import ChannelAccount, Conversation, Message
from spa.services.conversations import add_outbound

logger = logging.getLogger(__name__)
MAX_ROUNDS = 3

_llm_override: LLMProvider | None = None
_llm_override_set = False


def set_llm(llm: LLMProvider | None) -> None:
    """Replace the configured model (tests, or a custom provider). ``None`` turns the assistant off."""
    global _llm_override, _llm_override_set
    _llm_override, _llm_override_set = llm, True


def reset_llm() -> None:
    global _llm_override, _llm_override_set
    _llm_override, _llm_override_set = None, False


_anthropic_cache: dict[tuple, LLMProvider] = {}


def _anthropic() -> LLMProvider | None:
    """One Claude client per configuration (it keeps a connection pool)."""
    key = (settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_MODEL, settings.ANTHROPIC_EFFORT,
           settings.ANTHROPIC_MAX_TOKENS, settings.ANTHROPIC_TIMEOUT_SECONDS)
    if key not in _anthropic_cache:
        from spa.core.llm.anthropic_provider import AnthropicProvider

        try:
            _anthropic_cache[key] = AnthropicProvider(
                model=settings.ANTHROPIC_MODEL, effort=settings.ANTHROPIC_EFFORT,
                max_tokens=settings.ANTHROPIC_MAX_TOKENS, api_key=settings.ANTHROPIC_API_KEY,
                timeout_seconds=settings.ANTHROPIC_TIMEOUT_SECONDS, max_retries=max(settings.LLM_MAX_RETRIES, 2),
            )
        except Exception as exc:  # no credentials, bad effort value...: staff answer instead
            logger.error("Claude is not configured: %s", exc)
            return None
    return _anthropic_cache[key]


def get_llm() -> LLMProvider | None:
    if _llm_override_set:
        return _llm_override
    if settings.LLM_PROVIDER == "anthropic":
        return _anthropic()
    if settings.LLM_PROVIDER == "openai" and settings.OPENAI_API_KEY and settings.OPENAI_MODEL:
        return OpenAIProvider(OpenAISettings(
            api_key=settings.OPENAI_API_KEY, model=settings.OPENAI_MODEL, base_url=settings.OPENAI_BASE_URL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS, max_tokens=settings.OPENAI_MAX_TOKENS,
            temperature=settings.OPENAI_TEMPERATURE, max_retries=settings.LLM_MAX_RETRIES,
            prompt_version="spa-chat-v1",
        ))
    return None


def _claim(session: Session, conversation_id: str) -> str | None:
    now = timeutil.now()
    token = str(uuid.uuid4())
    changed = session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id,
               or_(Conversation.lease_until.is_(None), Conversation.lease_until < now))
        .values(lease_until=now + timedelta(seconds=settings.AI_LEASE_SECONDS), lease_token=token)
    )
    session.commit()
    return token if changed.rowcount == 1 else None


def _release(session: Session, conversation_id: str, token: str) -> None:
    session.execute(
        update(Conversation).where(Conversation.id == conversation_id, Conversation.lease_token == token)
        .values(lease_until=None, lease_token=None)
    )
    session.commit()


def _pending(session: Session, conversation_id: str) -> list[Message]:
    rows = session.execute(
        select(Message).where(Message.conversation_id == conversation_id, Message.direction == "in",
                              Message.processed_at.is_(None))
        .order_by(Message.seq)
    ).scalars().all()
    session.commit()  # end the read transaction before calling the model
    return list(rows)


def _hand_off(conversation: Conversation, reason: str) -> None:
    conversation.mode = "human"
    conversation.needs_human = True
    conversation.handoff_reason = reason


def _answer(session: Session, conversation: Conversation, pending: list[Message], llm: LLMProvider | None) -> None:
    account = session.get(ChannelAccount, conversation.channel_account_id)
    text = "\n".join(m.text for m in pending)
    reason = guardrails.inbound_handoff_reason(text)
    meta: dict = {}
    if reason is not None:
        reply = guardrails.HANDOFF_REPLIES[reason]
        meta = {"handoff": reason, "source": "inbound_rule"}
    elif llm is None or account is None or not account.ai_enabled:
        reason = "ai_unavailable"
        reply = "Dạ spa đã nhận được tin nhắn, nhân viên sẽ trả lời anh/chị trong ít phút ạ."
        meta = {"handoff": reason}
    else:
        result = run_turn(session, conversation, llm)
        session.refresh(conversation)
        conversation.state_json = json.dumps(result.state, ensure_ascii=False)
        reply, reason = result.reply, result.handoff_reason
        meta = {"trace": result.trace, "handoff": reason, "model": getattr(llm, "model", None)}
    if reason is not None:
        _hand_off(conversation, reason)
    add_outbound(session, conversation, text=reply, sender_type="ai", meta=meta)
    now = timeutil.now()
    for message in pending:
        session.merge(message).processed_at = now
    session.commit()


def process_conversation(session: Session, conversation_id: str, llm: LLMProvider | None = None,
                         *, use_configured_llm: bool = True) -> bool:
    """Answer pending messages of one conversation. Returns False if another worker holds it."""
    token = _claim(session, conversation_id)
    if token is None:
        return False
    if llm is None and use_configured_llm:
        llm = get_llm()
    try:
        for _ in range(MAX_ROUNDS):
            pending = _pending(session, conversation_id)
            if not pending:
                break
            conversation = session.get(Conversation, conversation_id)
            session.refresh(conversation)
            if conversation.mode == "human":
                # A person is handling it: flag it for them, the assistant stays quiet.
                now = timeutil.now()
                for message in pending:
                    session.merge(message).processed_at = now
                conversation.needs_human = True
                session.commit()
                continue
            try:
                _answer(session, conversation, pending, llm)
            except Exception:
                session.rollback()
                logger.exception("assistant failed", extra={"conversation_id": conversation_id})
                conversation = session.get(Conversation, conversation_id)
                _hand_off(conversation, "ai_error")
                add_outbound(session, conversation, text=guardrails.HANDOFF_REPLIES["default"], sender_type="ai",
                             meta={"handoff": "ai_error"})
                now = timeutil.now()
                for message in pending:
                    session.merge(message).processed_at = now
                session.commit()
    finally:
        _release(session, conversation_id, token)
    return True


def process_pending(session: Session, llm: LLMProvider | None = None, *, limit: int = 50) -> int:
    """Job fallback: answer any conversation left with unprocessed messages (e.g. after a crash)."""
    ids = session.execute(
        select(Message.conversation_id).where(Message.direction == "in", Message.processed_at.is_(None))
        .distinct().limit(limit)
    ).scalars().all()
    session.commit()
    return sum(1 for conversation_id in ids if process_conversation(session, conversation_id, llm))


def process_in_background(conversation_id: str) -> None:
    """FastAPI BackgroundTasks entry point: its own session, never raises."""
    from spa.db import SessionLocal

    try:
        with SessionLocal() as session:
            process_conversation(session, conversation_id)
    except Exception:  # pragma: no cover - logged for operators
        logger.exception("background processing failed", extra={"conversation_id": conversation_id})
