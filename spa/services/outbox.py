"""Delivers queued outbound messages to Messenger, Zalo OA and ZNS, with retries and backoff."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.models import Booking, ChannelAccount, Conversation, Message, OutboundMessage
from spa.services.reminders import reminder_is_current

logger = logging.getLogger(__name__)


class PermanentSendError(RuntimeError):
    """The channel rejected the message for good (bad recipient, window closed, template error)."""


class TransientSendError(RuntimeError):
    """Worth retrying later (network, 5xx, rate limit)."""


class Sender(Protocol):
    def send(self, account: ChannelAccount, outbound: OutboundMessage) -> str | None:
        """Deliver one message; return the channel's message id."""


def _raise_for(response: httpx.Response) -> dict:
    if response.status_code == 429 or response.status_code >= 500:
        raise TransientSendError(f"HTTP {response.status_code}")
    try:
        body = response.json()
    except ValueError as exc:
        raise TransientSendError("non-JSON response") from exc
    if response.status_code >= 400:
        raise PermanentSendError(f"HTTP {response.status_code}: {str(body)[:300]}")
    return body


@dataclass
class MessengerSender:
    client: httpx.Client

    def send(self, account: ChannelAccount, outbound: OutboundMessage) -> str | None:
        payload = json.loads(outbound.payload_json)
        response = self.client.post(
            f"{settings.META_GRAPH_URL}/me/messages",
            params={"access_token": account.access_token or ""},
            json={
                "recipient": {"id": outbound.recipient},
                "messaging_type": "RESPONSE",
                "message": {"text": payload["text"]},
            },
        )
        body = _raise_for(response)
        return body.get("message_id")


@dataclass
class ZaloOASender:
    client: httpx.Client

    def send(self, account: ChannelAccount, outbound: OutboundMessage) -> str | None:
        payload = json.loads(outbound.payload_json)
        response = self.client.post(
            settings.ZALO_OA_API_URL,
            headers={"access_token": account.access_token or ""},
            json={"recipient": {"user_id": outbound.recipient}, "message": {"text": payload["text"]}},
        )
        body = _raise_for(response)
        # Zalo answers HTTP 200 with a non-zero "error" on failure.
        if body.get("error", 0) != 0:
            raise PermanentSendError(f"Zalo error {body.get('error')}: {body.get('message')}")
        return (body.get("data") or {}).get("message_id")


@dataclass
class ZNSSender:
    client: httpx.Client

    def send(self, account: ChannelAccount, outbound: OutboundMessage) -> str | None:
        payload = json.loads(outbound.payload_json)
        response = self.client.post(
            settings.ZALO_ZNS_API_URL,
            headers={"access_token": account.access_token or ""},
            json={
                "phone": outbound.recipient,
                "template_id": payload["template_id"],
                "template_data": payload["template_data"],
                "tracking_id": outbound.id,
            },
        )
        body = _raise_for(response)
        if body.get("error", 0) != 0:
            raise PermanentSendError(f"ZNS error {body.get('error')}: {body.get('message')}")
        return (body.get("data") or {}).get("msg_id")


def default_senders(client: httpx.Client | None = None) -> dict[str, Sender]:
    client = client or httpx.Client(timeout=15)
    return {"messenger": MessengerSender(client), "zalo_oa": ZaloOASender(client), "zns": ZNSSender(client)}


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(3600, 30 * 2 ** (attempts - 1)))


def dispatch_due(session: Session, senders: dict[str, Sender], *, limit: int = 100) -> dict[str, int]:
    """Send pending outbound messages whose time has come. Safe to run from several workers
    only on PostgreSQL with row locks; on SQLite run one worker."""
    now = timeutil.now()
    query = (
        select(OutboundMessage)
        .where(OutboundMessage.status == "pending", OutboundMessage.next_attempt_at <= now)
        .order_by(OutboundMessage.next_attempt_at)
        .limit(limit)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    counts = {"sent": 0, "failed": 0, "retry": 0}
    for outbound in session.execute(query).scalars().all():
        account = session.get(ChannelAccount, outbound.channel_account_id)
        message = session.get(Message, outbound.message_id) if outbound.message_id else None
        outbound.attempts += 1
        sender = senders.get(outbound.channel)
        if outbound.kind.startswith("reminder_") and not reminder_is_current(
                session.get(Booking, outbound.booking_id) if outbound.booking_id else None, outbound.idempotency_key):
            # Cancelled or moved since it was queued: a reminder with the old time would mislead the customer.
            outbound.status = "skipped"
            outbound.last_error = "booking_changed"
            counts["skipped"] = counts.get("skipped", 0) + 1
            session.commit()
            continue
        try:
            if account is None or not account.is_active:
                raise PermanentSendError("channel account is inactive")
            if sender is None:
                raise PermanentSendError(f"no sender for channel {outbound.channel}")
            outbound.external_id = sender.send(account, outbound)
            outbound.status = "sent"
            outbound.sent_at = timeutil.now()
            outbound.last_error = None
            if message is not None:
                message.delivery_status = "sent"
                message.external_id = message.external_id or outbound.external_id
            counts["sent"] += 1
        except PermanentSendError as exc:
            outbound.status = "failed"
            outbound.last_error = str(exc)[:500]
            if message is not None:
                message.delivery_status = "failed"
            counts["failed"] += 1
        except (TransientSendError, httpx.HTTPError) as exc:
            outbound.last_error = str(exc)[:500] or exc.__class__.__name__
            if outbound.attempts >= settings.OUTBOX_MAX_ATTEMPTS:
                outbound.status = "failed"
                if message is not None:
                    message.delivery_status = "failed"
                counts["failed"] += 1
            else:
                outbound.next_attempt_at = now + _backoff(outbound.attempts)
                counts["retry"] += 1
        if outbound.status == "failed" and message is not None:
            # The customer never got this reply: put the conversation in front of a person.
            conversation = session.get(Conversation, message.conversation_id)
            if conversation is not None:
                conversation.needs_human = True
                conversation.handoff_reason = "delivery_failed"
        session.commit()
        if outbound.status == "failed":
            logger.warning("outbound message failed", extra={"outbound_id": outbound.id, "channel": outbound.channel})
    return counts
