"""Request models for automations, website forms, marketing, content, tickets and the internal assistant."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from spa.schemas.api import _In


class RuleIn(_In):
    enabled: bool | None = None
    reason: str | None = Field(default=None, max_length=300)
    config: dict | None = None


class LeadFormIn(BaseModel):
    """From the public website: lengths are capped here, everything else is answered per field by the service."""

    model_config = ConfigDict(extra="ignore")

    submission_key: str = Field(min_length=8, max_length=80)
    full_name: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=300)
    country: str | None = Field(default=None, max_length=2)
    language: str | None = Field(default=None, max_length=5)
    interest: str | None = Field(default=None, max_length=300)
    branch_id: str | None = Field(default=None, max_length=36)
    message: str | None = Field(default=None, max_length=5000)
    website: str | None = Field(default=None, max_length=300)  # hidden field: only bots fill it in
    elapsed_seconds: int | None = Field(default=None, ge=0)
    consent: bool = False
    marketing_consent: bool = False
    utm_source: str | None = Field(default=None, max_length=100)
    utm_campaign: str | None = Field(default=None, max_length=200)
    page: str | None = Field(default=None, max_length=300)


class MetricIn(_In):
    month: str = Field(max_length=7)
    source: str = Field(max_length=32)
    reach: int = Field(default=0, ge=0, le=2_000_000_000)
    visits: int = Field(default=0, ge=0, le=2_000_000_000)
    cost_vnd: int = Field(default=0, ge=0, le=100_000_000_000)


class ContentIn(_In):
    title: str = Field(min_length=1, max_length=300)
    kind: str = "article"
    channel: str | None = Field(default=None, max_length=32)
    brief: str | None = Field(default=None, max_length=5000)
    kpi: str | None = Field(default=None, max_length=500)
    body: str | None = Field(default=None, max_length=50_000)
    owner_user_id: str | None = None
    deadline: date | None = None
    is_medical: bool = False
    uses_ai: bool = False
    license_note: str | None = Field(default=None, max_length=5000)
    file_id: str | None = None
    show_on_site: bool = False


class ContentUpdate(_In):
    expected_version: int | None = None
    title: str | None = Field(default=None, max_length=300)
    kind: str | None = None
    channel: str | None = Field(default=None, max_length=32)
    brief: str | None = Field(default=None, max_length=5000)
    kpi: str | None = Field(default=None, max_length=500)
    body: str = Field(default="", max_length=50_000)
    owner_user_id: str | None = None
    deadline: date | None = None
    is_medical: bool = False
    uses_ai: bool = False
    license_note: str | None = Field(default=None, max_length=5000)
    file_id: str | None = None
    show_on_site: bool = False


class ContentActionIn(_In):
    action: str = Field(max_length=32)
    note: str | None = Field(default=None, max_length=500)


class TranslateIn(_In):
    language: str = Field(max_length=5)


class TicketIn(_In):
    kind: str = Field(max_length=16)
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    module: str | None = Field(default=None, max_length=100)
    clause: str | None = Field(default=None, max_length=32)
    severity: str | None = Field(default=None, max_length=16)
    owner_user_id: str | None = None
    deadline: date | None = None
    details: dict | None = None


class TicketUpdate(_In):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str = Field(default="", max_length=5000)
    module: str | None = Field(default=None, max_length=100)
    clause: str | None = Field(default=None, max_length=32)
    severity: str | None = Field(default=None, max_length=16)
    owner_user_id: str | None = None
    deadline: date | None = None
    details: dict | None = None


class TicketMoveIn(_In):
    status: str = Field(max_length=16)
    note: str | None = Field(default=None, max_length=1000)


class AskIn(_In):
    question: str = Field(min_length=1, max_length=1000)


class CallSummaryIn(_In):
    summary: str = Field(max_length=5000)


class CallTranscriptIn(_In):
    transcript: str = Field(min_length=1, max_length=50_000)
