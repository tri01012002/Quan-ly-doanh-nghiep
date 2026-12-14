"""Helpers for chat tests: a scripted model and a quick way to send a customer message."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import select

from spa.ai import runner
from spa.core.llm.provider import LLMProviderError
from spa.models import Message
from spa.services import channels


class ScriptedLLM:
    """Returns prepared steps in order. A step may be a dict, a callable(prompt) -> dict, or an exception."""

    provider_name = "scripted"
    model = "scripted"
    prompt_version = "test"

    def __init__(self, steps: list[Any] | None = None) -> None:
        self.steps = list(steps or [])
        self.prompts: list[str] = []

    def add(self, *steps: Any) -> "ScriptedLLM":
        self.steps.extend(steps)
        return self

    def generate(self, system_instruction: str, user_content: str) -> str:  # pragma: no cover - unused
        raise NotImplementedError

    def generate_structured(self, system_instruction: str, user_content: str, schema):
        self.prompts.append(user_content)
        if not self.steps:
            raise AssertionError("the model was called but no step was scripted")
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, Callable):
            step = step(user_content)
        return schema.model_validate(step)


def reply(text: str) -> dict:
    return {"action": "reply", "message": text}


def act(action: str, **arguments) -> dict:
    return {"action": action, "arguments": arguments}


def say(session, account, text: str, llm, *, user: str = "PSID-1", mid: str | None = None):
    """Customer sends ``text``; the assistant answers. Returns (conversation, assistant/staff replies)."""
    intake = channels.receive_customer_message(session, account, external_user_id=user, text=text,
                                               external_message_id=mid)
    runner.process_conversation(session, intake.conversation.id, llm, use_configured_llm=False)
    session.expire_all()
    replies = session.execute(
        select(Message).where(Message.conversation_id == intake.conversation.id, Message.direction == "out")
        .order_by(Message.seq)
    ).scalars().all()
    return intake.conversation, replies


__all__ = ["LLMProviderError", "ScriptedLLM", "act", "reply", "say"]
