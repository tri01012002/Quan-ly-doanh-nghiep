"""Request and response models for channels, inbox, knowledge base and public web chat."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from spa.schemas.api import _In, _Out


class ChannelAccountIn(_In):
    branch_id: str
    channel: Literal["messenger", "zalo_oa", "zns", "webchat"]
    display_name: str = Field(min_length=1, max_length=200)
    # Page id / OA id; generated for web chat.
    external_id: str | None = Field(default=None, max_length=128)
    access_token: str | None = Field(default=None, max_length=4000)
    config: dict[str, Any] | None = None
    ai_enabled: bool = True


class ChannelAccountUpdate(_In):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    access_token: str | None = Field(default=None, max_length=4000)
    config: dict[str, Any] | None = None
    ai_enabled: bool | None = None
    is_active: bool | None = None


class ChannelAccountOut(_Out):
    id: str
    branch_id: str
    channel: str
    external_id: str
    display_name: str
    config: dict[str, Any] = Field(validation_alias="config_json")
    ai_enabled: bool
    is_active: bool
    # The token itself is never returned.
    has_access_token: bool = False

    @field_validator("config", mode="before")
    @classmethod
    def _parse(cls, value):
        return json.loads(value) if isinstance(value, str) else value


class ConversationOut(_Out):
    id: str
    branch_id: str
    channel: str
    display_name: str | None
    customer_id: str | None
    mode: str
    status: str
    needs_human: bool
    handoff_reason: str | None
    assigned_user_id: str | None
    last_inbound_at: datetime | None
    last_message_at: datetime | None
    created_at: datetime
    # Filled in by the inbox list.
    customer_name: str | None = None
    last_message_text: str | None = None
    last_message_sender: str | None = None


class LinkedBookingOut(BaseModel):
    id: str
    service_name: str
    start_at: datetime
    status: str
    price_vnd: int


class MessageOut(_Out):
    id: str
    direction: str
    sender_type: str
    sender_user_id: str | None
    text: str
    delivery_status: str
    created_at: datetime


class StaffMessageOut(MessageOut):
    # Assistant trace (tools, guardrails) for staff review.
    meta: dict[str, Any] = Field(validation_alias="meta_json")

    @field_validator("meta", mode="before")
    @classmethod
    def _parse(cls, value):
        return json.loads(value) if isinstance(value, str) else value


class ConversationDetailOut(ConversationOut):
    messages: list[StaffMessageOut]
    # Bookings the assistant made in this conversation.
    bookings: list[LinkedBookingOut] = []


class ReplyIn(_In):
    text: str = Field(min_length=1, max_length=2000)


class LinkCustomerIn(_In):
    customer_id: str


class ArticleIn(_In):
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=20000)
    tags: str = Field(default="", max_length=500)
    effective_from: date | None = None
    effective_to: date | None = None
    audience: str = "public"
    roles: str = Field(default="", max_length=200)


class ArticleUpdate(_In):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=20000)
    tags: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    audience: str | None = None
    roles: str | None = Field(default=None, max_length=200)


class ArticleOut(_Out):
    id: str
    title: str
    body: str
    tags: str
    is_active: bool
    effective_from: date | None = None
    effective_to: date | None = None
    version: int = 1
    audience: str = "public"
    roles: str = ""
    updated_at: datetime


# ---- public web chat (no staff login; a per-conversation secret token instead)
class WebChatStartIn(_In):
    display_name: str | None = Field(default=None, max_length=100)


class WebChatStartOut(BaseModel):
    conversation_id: str
    token: str


class WebChatMessageIn(_In):
    text: str = Field(min_length=1, max_length=2000)
    # Client-generated id so a resend after a network error is not stored twice.
    client_message_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")


class WebChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    direction: str
    sender_type: str
    text: str
    created_at: datetime
