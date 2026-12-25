"""Inbound chat: channel accounts, conversations, messages, knowledge base and the outbound outbox."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

# messenger: Facebook Page; zalo_oa: Zalo Official Account chat; zns: Zalo notification
# templates (outbound only, by phone number); webchat: the spa's own website widget.
CHANNELS = ("messenger", "zalo_oa", "zns", "webchat")
CHAT_CHANNELS = ("messenger", "zalo_oa", "webchat")
CONVERSATION_MODES = ("ai", "human")
CONVERSATION_STATUSES = ("open", "closed")
SENDER_TYPES = ("customer", "ai", "staff", "system")
DELIVERY_STATUSES = ("pending", "sent", "failed", "not_required")
OUTBOX_STATUSES = ("pending", "sent", "failed", "skipped")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class ChannelAccount(Base):
    """A connected Facebook Page, Zalo OA, ZNS sender or website widget.

    ``external_id`` routes webhooks: the Page id, the OA id, or for web chat a
    random public widget key. ``access_token`` is write-only through the API.
    """

    __tablename__ = "channel_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    # Bookings made from this channel go to this branch.
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    access_token: Mapped[str | None] = mapped_column(EncryptedText)
    # Channel-specific settings, e.g. ZNS template ids and parameter mapping.
    config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("channel", "external_id", name="uq_channel_accounts_external"),
        CheckConstraint(_in("channel", CHANNELS), name="ck_channel_accounts_channel"),
    )


class Conversation(Base):
    """One chat thread with one person on one channel account."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    channel_account_id: Mapped[str] = mapped_column(ForeignKey("channel_accounts.id"), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    # Messenger PSID, Zalo user id, or a generated id for web chat.
    external_user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(200))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    # ai: the assistant answers; human: staff took over and the assistant stays silent.
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="ai")
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    needs_human: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handoff_reason: Mapped[str | None] = mapped_column(String(64))
    assigned_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    # Assistant working memory: contact details, current hold, prices quoted.
    state_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    # Processing lease: only one worker answers a conversation at a time.
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    lease_token: Mapped[str | None] = mapped_column(String(36))
    # sha256 of the web chat visitor's secret token.
    web_token_hash: Mapped[str | None] = mapped_column(String(64))
    # Counter that orders messages; timestamps can tie.
    message_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_inbound_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_message_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("channel_account_id", "external_user_id", name="uq_conversations_thread"),
        CheckConstraint(_in("mode", CONVERSATION_MODES), name="ck_conversations_mode"),
        CheckConstraint(_in("status", CONVERSATION_STATUSES), name="ck_conversations_status"),
        Index("ix_conversations_inbox", "organization_id", "status", "needs_human", "last_message_at"),
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    direction: Mapped[str] = mapped_column(String(4), nullable=False)
    sender_type: Mapped[str] = mapped_column(String(8), nullable=False)
    sender_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Channel message id (Messenger mid, Zalo msg_id, web chat client id): makes webhook retries idempotent.
    external_id: Mapped[str | None] = mapped_column(String(128))
    # Inbound: when the assistant (or the human-mode skip) handled it.
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    delivery_status: Mapped[str] = mapped_column(String(16), nullable=False, default="not_required")
    # Assistant trace: tools called, guardrail results. Never shown to the customer.
    meta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("conversation_id", "external_id", name="uq_messages_external"),
        CheckConstraint("direction IN ('in', 'out')", name="ck_messages_direction"),
        CheckConstraint(_in("sender_type", SENDER_TYPES), name="ck_messages_sender"),
        CheckConstraint(_in("delivery_status", DELIVERY_STATUSES), name="ck_messages_delivery"),
        Index("ix_messages_conversation", "conversation_id", "seq"),
        Index("ix_messages_unprocessed", "conversation_id", "direction", "processed_at"),
    )


class KnowledgeArticle(Base):
    """FAQ, policies and service descriptions the assistant may quote. Prices never live here."""

    __tablename__ = "knowledge_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # In force from / to (inclusive); outside those days neither the chat nor the internal assistant uses it.
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    # "public": the chat may quote it to customers. "internal": staff only; ``roles`` then limits it further
    # (comma-separated role names, empty: every member of staff).
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="public", server_default="public")
    roles: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_knowledge_articles_org", "organization_id", "is_active"),)


class OutboundMessage(Base):
    """Durable outbox: everything sent to a channel goes through here and is retried on failure."""

    __tablename__ = "outbound_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    channel_account_id: Mapped[str] = mapped_column(ForeignKey("channel_accounts.id"), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    # PSID, Zalo user id, or phone number for ZNS.
    recipient: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    message_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id", ondelete="SET NULL"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id", ondelete="SET NULL"))
    # Deduplicates logical sends, e.g. "reminder:<booking>:day_before".
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    last_error: Mapped[str | None] = mapped_column(String(500))
    external_id: Mapped[str | None] = mapped_column(String(128))
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_outbound_idempotency"),
        CheckConstraint(_in("status", OUTBOX_STATUSES), name="ck_outbound_status"),
        Index("ix_outbound_due", "status", "next_attempt_at"),
    )
