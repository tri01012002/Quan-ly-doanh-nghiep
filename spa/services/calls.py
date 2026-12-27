"""Telesale call centre: call records in, matched to staff and customers, recordings scored.

Flow for each call:

1. The call centre posts its end-of-call record (Stringee event callback, or our generic JSON)
   to ``/webhooks/calls/<provider>/<key>``. The signature is checked with the account's secret.
   The call is stored, matched to the employee (agent id → employee, set in Cấu hình → Tổng đài)
   and to the customer (by phone number). An outbound call to a customer without marketing
   consent, or who asked not to be contacted, gets a warning (Nghị định 91/2020).
2. The background job downloads the recording (only from the account's allowed URL prefix),
   sends it to speech-to-text, runs code checks on the transcript (recording notice said, prices
   not in the price list, promises of results), then asks the AI to score it against the call
   script. Every criterion the AI marks as met must quote the transcript; quotes that are not
   in the transcript don't count, and if most of them are missing the score is discarded.
3. Audio is deleted after the account's retention period; transcript and score are kept.

Without a speech-to-text provider or AI key, calls still count in the statistics; scoring waits
and runs once they are configured.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import httpx
import jwt
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.ai import guardrails
from spa.config import settings
from spa.errors import Forbidden, InvalidRequest, NotFound
from spa.models import Booking, Call, CallAccount, CallAgent, CallScript, Customer, Employee, Service, User
from spa.models.calls import CALL_PROVIDERS
from spa.services import ai_config, call_notes, permissions
from spa.services.customers import normalize_phone
from spa.services.textsearch import fold
from spa.tenancy import TenantContext, load_branch

logger = logging.getLogger(__name__)

SHOWED_UP = ("checked_in", "completed")
# A booking for the called customer made during the call or within this long after counts for the call.
BOOKING_WINDOW = timedelta(hours=24)
MAX_RECORDING_ATTEMPTS = 5
MAX_TRANSCRIPT_ATTEMPTS = 3
MAX_TRANSCRIPT_CHARS = 30_000
STRINGEE_URL_PREFIX = "https://api.stringee.com/"

DEFAULT_CRITERIA = [
    {"key": "greeting", "label": "Chào và giới thiệu",
     "description": "Chào khách, nói tên mình và tên spa ngay đầu cuộc gọi.", "weight": 1},
    {"key": "recording_notice", "label": "Báo cuộc gọi được ghi âm",
     "description": "Báo khách cuộc gọi được ghi âm (nếu tổng đài chưa phát lời báo tự động).", "weight": 1},
    {"key": "needs", "label": "Hỏi nhu cầu",
     "description": "Hỏi vấn đề, mong muốn của khách trước khi giới thiệu dịch vụ.", "weight": 2},
    {"key": "advice", "label": "Tư vấn đúng dịch vụ và giá",
     "description": "Giới thiệu dịch vụ phù hợp nhu cầu, báo giá đúng bảng giá, nói rõ thời gian làm.", "weight": 2},
    {"key": "objection", "label": "Xử lý băn khoăn",
     "description": "Trả lời băn khoăn (giá, đau, hiệu quả, thời gian) bình tĩnh, không ép khách.", "weight": 1},
    {"key": "close", "label": "Chốt lịch hoặc hẹn gọi lại",
     "description": "Đề nghị một khung giờ cụ thể để đặt lịch, hoặc hẹn thời điểm gọi lại khách đồng ý.", "weight": 2},
    {"key": "no_overpromise", "label": "Không hứa quá mức",
     "description": "Không cam kết kết quả điều trị (hết hẳn, vĩnh viễn, 100%), không nói sai về an toàn.", "weight": 2},
    {"key": "closing", "label": "Kết thúc lịch sự",
     "description": "Tóm lại lịch đã đặt / việc tiếp theo, cảm ơn khách.", "weight": 1},
]


def _require_all_branches(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "calls.configure")
    if ctx.branch_ids is not None:
        raise Forbidden("The call script is shared by every branch", code="call_script_all_branches_only")


def _phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"[^\d]", "", str(raw))
    if digits.startswith("84") and len(digits) == 12:  # landline 84 28 xxxx xxxx
        digits = "0" + digits[2:]
    try:
        return normalize_phone(digits or str(raw))
    except InvalidRequest:
        return digits[:32] or None


# --------------------------------------------------------------------------- accounts


def webhook_path(account: CallAccount) -> str:
    return f"{settings.API_PREFIX}/webhooks/calls/{account.provider}/{account.webhook_key}"


def account_out(account: CallAccount) -> dict:
    return {
        "id": account.id, "branch_id": account.branch_id, "provider": account.provider,
        "display_name": account.display_name, "webhook_path": webhook_path(account),
        "has_signing_secret": bool(account.signing_secret), "api_key_sid": account.api_key_sid,
        "has_api_key_secret": bool(account.api_key_secret), "recording_url_prefix": account.recording_url_prefix,
        "recording_retention_days": account.recording_retention_days, "scoring_enabled": account.scoring_enabled,
        "is_active": account.is_active, "created_at": account.created_at,
    }


def _check_prefix(prefix: str | None) -> str | None:
    if prefix in (None, ""):
        return None
    if not re.fullmatch(r"https://[^\s/]+\.[^\s/]+/\S*", prefix):
        raise InvalidRequest("The recording URL prefix must be https://host/...", code="invalid_recording_prefix")
    return prefix


def create_account(session: Session, ctx: TenantContext, *, branch_id: str, provider: str, display_name: str,
                   signing_secret: str | None = None, api_key_sid: str | None = None,
                   api_key_secret: str | None = None, recording_url_prefix: str | None = None,
                   recording_retention_days: int = 90, scoring_enabled: bool = True) -> CallAccount:
    ctx = permissions.require(session, ctx, "calls.configure")
    if provider not in CALL_PROVIDERS:
        raise InvalidRequest(f"provider must be one of {CALL_PROVIDERS}", code="invalid_provider")
    load_branch(session, ctx, branch_id)
    if provider == "stringee" and not recording_url_prefix:
        recording_url_prefix = STRINGEE_URL_PREFIX
    account = CallAccount(
        organization_id=ctx.organization_id, branch_id=branch_id, provider=provider, display_name=display_name,
        webhook_key=secrets.token_urlsafe(24), signing_secret=signing_secret or None, api_key_sid=api_key_sid or None,
        api_key_secret=api_key_secret or None, recording_url_prefix=_check_prefix(recording_url_prefix),
        recording_retention_days=recording_retention_days, scoring_enabled=scoring_enabled,
    )
    session.add(account)
    session.commit()
    return account


def get_account(session: Session, ctx: TenantContext, account_id: str) -> CallAccount:
    account = session.get(CallAccount, account_id)
    if account is None or account.organization_id != ctx.organization_id:
        raise NotFound("Call centre account not found")
    ctx.check_branch(account.branch_id)
    return account


def list_accounts(session: Session, ctx: TenantContext) -> list[CallAccount]:
    ctx = permissions.require(session, ctx, "calls.settings_view")
    query = select(CallAccount).where(CallAccount.organization_id == ctx.organization_id)
    query = query.where(ctx.only(CallAccount.branch_id))
    return list(session.execute(query.order_by(CallAccount.created_at)).scalars())


def update_account(session: Session, ctx: TenantContext, account_id: str, **fields) -> CallAccount:
    ctx = permissions.require(session, ctx, "calls.configure")
    account = get_account(session, ctx, account_id)
    if "recording_url_prefix" in fields:
        fields["recording_url_prefix"] = _check_prefix(fields["recording_url_prefix"])
    for secret in ("signing_secret", "api_key_secret"):
        if secret in fields and not fields[secret]:
            fields.pop(secret)  # blank: keep the stored secret (they are never sent back)
    for name, value in fields.items():
        setattr(account, name, value)
    session.commit()
    return account


def list_agents(session: Session, ctx: TenantContext, account_id: str) -> dict:
    account = get_account(session, ctx, account_id)
    ctx = permissions.require(session, ctx, "calls.settings_view")
    rows = session.execute(
        select(CallAgent, Employee).join(Employee, Employee.id == CallAgent.employee_id)
        .where(CallAgent.account_id == account.id).order_by(CallAgent.agent_ref)
    ).all()
    mapped = [{"id": a.id, "agent_ref": a.agent_ref, "employee_id": e.id, "employee_name": e.full_name} for a, e in rows]
    # Agent ids seen on calls but not yet linked to anyone: what the manager needs to map.
    known = {a["agent_ref"] for a in mapped}
    unmapped = defaultdict(int)
    for ref in session.execute(select(Call.agent_ref).where(Call.account_id == account.id, Call.employee_id.is_(None),
                                                            Call.agent_ref.is_not(None))).scalars():
        if ref not in known:
            unmapped[ref] += 1
    return {"agents": mapped, "unmapped": [{"agent_ref": r, "calls": n} for r, n in sorted(unmapped.items())]}


def set_agent(session: Session, ctx: TenantContext, account_id: str, *, agent_ref: str, employee_id: str) -> CallAgent:
    ctx = permissions.require(session, ctx, "calls.configure")
    account = get_account(session, ctx, account_id)
    agent_ref = agent_ref.strip()
    if not agent_ref:
        raise InvalidRequest("Agent id is required", code="invalid_agent_ref")
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    ctx.check_branch(employee.branch_id)
    agent = session.execute(
        select(CallAgent).where(CallAgent.account_id == account.id, CallAgent.agent_ref == agent_ref)
    ).scalar_one_or_none()
    if agent is None:
        agent = CallAgent(organization_id=ctx.organization_id, account_id=account.id, agent_ref=agent_ref,
                          employee_id=employee_id)
        session.add(agent)
    else:
        agent.employee_id = employee_id
    # Earlier calls from this agent id are credited to the employee too.
    for call in session.execute(select(Call).where(Call.account_id == account.id, Call.agent_ref == agent_ref)).scalars():
        call.employee_id = employee_id
    session.commit()
    return agent


def delete_agent(session: Session, ctx: TenantContext, agent_id: str) -> None:
    ctx = permissions.require(session, ctx, "calls.configure")
    agent = session.get(CallAgent, agent_id)
    if agent is None or agent.organization_id != ctx.organization_id:
        raise NotFound("Agent not found")
    get_account(session, ctx, agent.account_id)
    session.delete(agent)
    session.commit()


# --------------------------------------------------------------------------- script


class Criterion(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    label: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=400)
    weight: int = Field(ge=1, le=5)


def get_script(session: Session, ctx: TenantContext) -> dict:
    script = session.execute(select(CallScript).where(CallScript.organization_id == ctx.organization_id)).scalar_one_or_none()
    if script is None:
        return {"criteria": DEFAULT_CRITERIA, "min_talk_seconds": 30, "is_default": True}
    return {"criteria": json.loads(script.criteria_json), "min_talk_seconds": script.min_talk_seconds,
            "is_default": False}


def update_script(session: Session, ctx: TenantContext, *, criteria: list[dict], min_talk_seconds: int) -> dict:
    _require_all_branches(session, ctx)
    ctx = permissions.require(session, ctx, "calls.configure")
    try:
        items = [Criterion.model_validate(c).model_dump() for c in criteria]
    except ValidationError as exc:
        raise InvalidRequest("Each criterion needs a key (a-z, 0-9, _), a label, a description and a weight 1-5",
                             code="invalid_call_script") from exc
    if not 1 <= len(items) <= 15 or len({c["key"] for c in items}) != len(items):
        raise InvalidRequest("1 to 15 criteria with different keys", code="invalid_call_script")
    if not 0 <= min_talk_seconds <= 600:
        raise InvalidRequest("Minimum talk time must be 0-600 seconds", code="invalid_call_script")
    script = session.execute(select(CallScript).where(CallScript.organization_id == ctx.organization_id)).scalar_one_or_none()
    if script is None:
        script = CallScript(organization_id=ctx.organization_id, criteria_json="[]")
        session.add(script)
    script.criteria_json = json.dumps(items, ensure_ascii=False)
    script.min_talk_seconds = min_talk_seconds
    session.commit()
    return get_script(session, ctx)


def _script_for(session: Session, organization_id: str) -> tuple[list[dict], int]:
    script = session.execute(select(CallScript).where(CallScript.organization_id == organization_id)).scalar_one_or_none()
    if script is None:
        return DEFAULT_CRITERIA, 30
    return json.loads(script.criteria_json), script.min_talk_seconds


# --------------------------------------------------------------------------- webhooks


def account_by_key(session: Session, provider: str, key: str) -> CallAccount | None:
    account = session.execute(
        select(CallAccount).where(CallAccount.webhook_key == key, CallAccount.provider == provider)
    ).scalar_one_or_none()
    return account if account is not None and account.is_active else None


def verify_stringee(account: CallAccount, raw_body: bytes, header: str | None) -> bool:
    """X-STRINGEE-SIGNATURE: base64(HMAC-SHA1(project signing secret, raw POST body))."""
    if not account.signing_secret or not header:
        return False
    expected = base64.b64encode(hmac.new(account.signing_secret.encode(), raw_body, hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, header.strip())


def verify_generic(account: CallAccount, raw_body: bytes, header: str | None) -> bool:
    """X-Signature: 'sha256=' + hex HMAC-SHA256(shared secret, raw body)."""
    if not account.signing_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(account.signing_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


@dataclass
class CallRecord:
    provider_call_id: str
    direction: str
    customer_number: str | None
    hotline: str | None
    agent_refs: list[str]
    started_at: datetime
    answered_at: datetime | None
    ended_at: datetime
    outcome: str
    end_cause: str | None
    recording_url: str | None = None


class GenericCallIn(BaseModel):
    """Our documented format, for call centres other than Stringee."""

    call_id: str = Field(min_length=1, max_length=128)
    direction: Literal["inbound", "outbound"]
    customer_number: str = Field(min_length=3, max_length=32)
    hotline: str | None = Field(default=None, max_length=32)
    agent: str | None = Field(default=None, max_length=128)
    started_at: datetime
    answered_at: datetime | None = None
    ended_at: datetime
    outcome: Literal["answered", "no_answer", "busy", "failed"] | None = None
    end_cause: str | None = Field(default=None, max_length=200)
    recording_url: str | None = Field(default=None, max_length=500)


def _ms(value) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def stringee_outcome(answer_seconds: int, cause: str) -> str:
    if answer_seconds > 0:
        return "answered"
    folded = cause.lower()
    if "486" in folded or "busy" in folded:
        return "busy"
    if "can_not_make_call" in folded or re.match(r"^(403|404|5\d\d)\b", folded):
        return "failed"
    return "no_answer"


def parse_stringee(body: dict) -> CallRecord | None:
    """Stringee 'ended' call event → CallRecord; None for other events and staff-to-staff calls.

    The event gives the end time (timestamp_ms), total duration and answered duration in seconds;
    start and answer times are worked out from them. Direction: EXTERNAL_CALL_IN is a customer
    calling the hotline, anything else is a call out.
    """
    if body.get("call_status") != "ended":
        return None
    sides = {k: body.get(k) or {} for k in ("from", "to")}
    if all(s.get("type") == "internal" for s in sides.values()):
        return None  # app-to-app: staff calling staff
    inbound = body.get("callCreatedReason") == "EXTERNAL_CALL_IN" or (
        sides["from"].get("type") == "external" and sides["to"].get("type") != "external")
    customer, ours = (sides["from"], sides["to"]) if inbound else (sides["to"], sides["from"])
    ended = _ms(body["timestamp_ms"])
    duration, talk = int(body.get("duration") or 0), int(body.get("answerDuration") or 0)
    refs = [str(v) for v in (body.get("request_from_user_id"), ours.get("alias"), ours.get("number")) if v]
    return CallRecord(
        provider_call_id=str(body["call_id"]), direction="inbound" if inbound else "outbound",
        customer_number=customer.get("number"), hotline=ours.get("number"),
        agent_refs=list(dict.fromkeys(refs)), started_at=ended - timedelta(seconds=duration),
        answered_at=ended - timedelta(seconds=talk) if talk else None, ended_at=ended,
        outcome=stringee_outcome(talk, str(body.get("endCallCause") or "")),
        end_cause=str(body.get("endCallCause") or "")[:200] or None,
    )


def parse_generic(body: dict) -> CallRecord:
    try:
        data = GenericCallIn.model_validate(body)
    except ValidationError as exc:
        raise InvalidRequest("Call record does not match the documented format", code="invalid_call_record",
                             details={"errors": exc.errors(include_url=False, include_context=False)}) from exc
    for field_name in ("started_at", "ended_at", "answered_at"):
        value = getattr(data, field_name)
        if value is not None and value.tzinfo is None:
            raise InvalidRequest(f"{field_name} needs a timezone (e.g. +07:00)", code="invalid_call_record")
    if data.ended_at < data.started_at:
        raise InvalidRequest("ended_at is before started_at", code="invalid_call_record")
    outcome = data.outcome or ("answered" if data.answered_at else "no_answer")
    return CallRecord(
        provider_call_id=data.call_id, direction=data.direction, customer_number=data.customer_number,
        hotline=data.hotline, agent_refs=[data.agent] if data.agent else [], started_at=data.started_at,
        answered_at=data.answered_at if outcome == "answered" else None, ended_at=data.ended_at, outcome=outcome,
        end_cause=data.end_cause, recording_url=data.recording_url,
    )


def _find_or_new(session: Session, account: CallAccount, provider_call_id: str) -> Call:
    call = session.execute(
        select(Call).where(Call.account_id == account.id, Call.provider_call_id == provider_call_id)
    ).scalar_one_or_none()
    if call is None:
        call = Call(organization_id=account.organization_id, branch_id=account.branch_id, account_id=account.id,
                    provider_call_id=provider_call_id, recording_status="none", transcript_status="none",
                    score_status="none", talk_seconds=0, recording_attempts=0, transcript_attempts=0)
        session.add(call)
    return call


def _set_recording(account: CallAccount, call: Call, url: str | None) -> None:
    if not url or call.recording_status in ("stored", "deleted"):
        return
    call.recording_url = url[:500]
    if account.recording_url_prefix and url.startswith(account.recording_url_prefix):
        call.recording_status = "pending"
    else:
        call.recording_status = "failed"
        call.processing_note = "recording_url_not_allowed"


def record_call(session: Session, account: CallAccount, record: CallRecord) -> Call:
    """Store (or complete) the call from its end-of-call record. Repeated deliveries change nothing."""
    call = _find_or_new(session, account, record.provider_call_id)
    call.direction = record.direction
    call.customer_phone = _phone(record.customer_number)
    call.hotline = _phone(record.hotline)
    call.started_at, call.answered_at, call.ended_at = record.started_at, record.answered_at, record.ended_at
    call.talk_seconds = max(0, int((record.ended_at - record.answered_at).total_seconds())) if record.answered_at else 0
    call.outcome, call.end_cause = record.outcome, record.end_cause

    agents = dict(session.execute(
        select(CallAgent.agent_ref, CallAgent.employee_id).where(CallAgent.account_id == account.id)
    ).all())
    match = next((ref for ref in record.agent_refs if ref in agents), None)
    call.agent_ref = match or (record.agent_refs[0] if record.agent_refs else None)
    call.employee_id = agents.get(match) if match else None

    customer = None
    if call.customer_phone:
        customer = session.execute(
            select(Customer).where(Customer.organization_id == account.organization_id,
                                   Customer.phone == call.customer_phone)
        ).scalar_one_or_none()
    call.customer_id = customer.id if customer else None
    call.consent_warning = None
    if call.direction == "outbound" and customer is not None:
        if customer.do_not_contact:
            call.consent_warning = "do_not_contact"
        elif not customer.marketing_consent:
            call.consent_warning = "no_consent"
    _set_recording(account, call, record.recording_url)
    try:
        session.commit()
    except IntegrityError:  # the same call delivered twice at once: the other request stored it
        session.rollback()
        return _find_or_new(session, account, record.provider_call_id)
    return call


def record_recording(session: Session, account: CallAccount, provider_call_id: str, url: str | None) -> Call:
    """Stringee sends the recording in its own callback, sometimes before the call record."""
    call = _find_or_new(session, account, provider_call_id)
    _set_recording(account, call, url)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        call = _find_or_new(session, account, provider_call_id)
        _set_recording(account, call, url)
        session.commit()
    return call


def handle_stringee(session: Session, account: CallAccount, body: dict) -> str:
    if body.get("type") == "recording" and body.get("call_id"):
        record_recording(session, account, str(body["call_id"]), body.get("recording_url"))
        return "recording"
    record = parse_stringee(body)
    if record is None:
        return "ignored"
    call = record_call(session, account, record)
    from spa.services import ai_calls  # noqa: PLC0415  (it dials through this module)

    ai_calls.call_ended(session, call)
    return "call"


# --------------------------------------------------------------------------- recordings


def stringee_token(account: CallAccount, now: datetime | None = None) -> str:
    """REST API token: HS256 JWT signed with the API key secret, header cty 'stringee-api;v=1'."""
    issued = int((now or timeutil.now()).timestamp())
    payload = {"jti": f"{account.api_key_sid}-{issued}", "iss": account.api_key_sid, "exp": issued + 600,
               "rest_api": True}
    return jwt.encode(payload, account.api_key_secret, algorithm="HS256", headers={"cty": "stringee-api;v=1"})


def download_recording(account: CallAccount, url: str, client: httpx.Client | None = None) -> bytes:
    if not account.recording_url_prefix or not url.startswith(account.recording_url_prefix):
        raise PermissionError("recording URL outside the allowed prefix")
    headers = {}
    if account.provider == "stringee":
        if not account.api_key_sid or not account.api_key_secret:
            raise PermissionError("Stringee API key missing")
        headers["X-STRINGEE-AUTH"] = stringee_token(account)
    own = client is None
    client = client or httpx.Client(timeout=60, follow_redirects=False)
    try:
        with client.stream("GET", url, headers=headers) as response:
            if response.status_code >= 400:
                raise RuntimeError(f"http {response.status_code}")
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > settings.CALL_RECORDING_MAX_BYTES:
                    raise RuntimeError("recording too large")
            return bytes(data)
    finally:
        if own:
            client.close()


def _audio_suffix(data: bytes, url: str) -> str:
    if data[:4] == b"RIFF":
        return ".wav"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ".mp3"
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix in (".mp3", ".wav", ".m4a", ".ogg") else ".mp3"


def recordings_dir() -> Path:
    return Path(settings.CALL_RECORDINGS_DIR)


# --------------------------------------------------------------------------- transcript checks


def transcript_flags(text: str, prices: set[int]) -> dict:
    """Checks made by code, no AI: did anyone say the call is recorded, prices outside the price
    list, promises of results. Speech-to-text writes some amounts in words, which are not caught."""
    folded = fold(text)
    return {
        "recording_notice": "ghi am" in folded,
        "unlisted_prices": sorted({a for a in guardrails.money_amounts(text) if a >= 10_000 and a not in prices}),
        "promises": [p for p in guardrails.PROMISE_PHRASES if p in folded],
    }


def _prices(session: Session, organization_id: str) -> dict[str, int]:
    return dict(session.execute(
        select(Service.name, Service.price_vnd).where(Service.organization_id == organization_id,
                                                      Service.is_active.is_(True))
    ).all())


# --------------------------------------------------------------------------- AI scoring


class CriterionResult(BaseModel):
    key: str
    result: Literal["met", "partly", "missed", "not_applicable"]
    evidence: str | None = Field(description="Câu trích nguyên văn từ bản ghi, bắt buộc khi met/partly")
    comment: str


class CallReview(BaseModel):
    criteria: list[CriterionResult]
    customer_need: str
    call_result: Literal["booked", "callback", "not_interested", "no_decision", "other"]
    summary: str
    strengths: list[str]
    improvements: list[str]


REVIEW_SYSTEM = """Bạn là người kiểm tra chất lượng cuộc gọi telesale của một spa/thẩm mỹ viện ở Việt Nam.
Bạn nhận bản ghi lời nói của một cuộc gọi giữa nhân viên spa và khách, do máy chuyển giọng nói thành chữ:
có thể sai chính tả, sai từ, và KHÔNG ghi ai nói câu nào; hãy suy ra từ nội dung.

Chấm từng tiêu chí trong kịch bản:
- met: nhân viên làm đủ; partly: làm một phần; missed: tình huống có xảy ra mà nhân viên không làm;
  not_applicable: tình huống không xảy ra (vd khách không có băn khoăn nào).
- evidence: với met và partly, chép NGUYÊN VĂN một đoạn ngắn (dưới 25 từ) có trong bản ghi làm bằng chứng.
  Không sửa chính tả, không tóm tắt, không ghép câu. Không có đoạn nào để chép thì không được chấm met/partly.
- comment: một câu, cụ thể.
Chỉ dựa vào bản ghi. Không đoán điều không có trong bản ghi. Không nhận xét về khách.
Viết tiếng Việt, ngắn gọn. summary 1-2 câu; strengths và improvements mỗi mục tối đa 3 ý, mỗi ý một câu,
improvements là việc cụ thể nhân viên có thể làm khác ở cuộc gọi sau."""


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", fold(text)).strip()


def evidence_found(evidence: str | None, transcript_norm: str) -> bool:
    if not evidence:
        return False
    parts = [_norm(p) for p in re.split(r"\.\.\.|…", evidence)]
    parts = [p for p in parts if p]
    return bool(parts) and all(len(p) >= 4 and p in transcript_norm for p in parts)


RESULT_VALUE = {"met": 1.0, "partly": 0.5, "missed": 0.0}


def check_review(review: CallReview, criteria: list[dict], transcript: str) -> tuple[list[dict], int | None, int]:
    """Results per criterion in script order, the score in %, and how many criteria had no valid quote."""
    by_key = {c.key: c for c in review.criteria}
    norm = _norm(transcript)
    rows, unverified, total, weights = [], 0, 0.0, 0
    for criterion in criteria:
        got = by_key.get(criterion["key"])
        row = {"key": criterion["key"], "label": criterion["label"], "weight": criterion["weight"],
               "result": got.result if got else "unverified", "evidence": got.evidence if got else None,
               "comment": got.comment if got else "AI không chấm tiêu chí này."}
        if got and got.result in ("met", "partly") and not evidence_found(got.evidence, norm):
            row["result"], row["comment"] = "unverified", "Trích dẫn không có trong bản ghi, không tính điểm."
        if row["result"] == "unverified":
            unverified += 1
        elif row["result"] in RESULT_VALUE:
            total += RESULT_VALUE[row["result"]] * criterion["weight"]
            weights += criterion["weight"]
        rows.append(row)
    return rows, (round(100 * total / weights) if weights else None), unverified


def review_prompt(call: Call, transcript: str, criteria: list[dict], prices: dict[str, int], flags: dict,
                  employee: str | None) -> str:
    price_list = "\n".join(f"- {name}: {guardrails.format_vnd(p)}" for name, p in sorted(prices.items()))
    script = "\n".join(f"- {c['key']} ({c['label']}, trọng số {c['weight']}): {c['description']}" for c in criteria)
    direction = "spa gọi cho khách" if call.direction == "outbound" else "khách gọi tới hotline"
    return (
        f"Cuộc gọi: {direction}, nói chuyện {call.talk_seconds} giây, nhân viên: {employee or 'chưa rõ'}.\n\n"
        f"KỊCH BẢN (chấm đúng các key này):\n{script}\n\n"
        f"BẢNG GIÁ HIỆN HÀNH:\n{price_list or '(trống)'}\n\n"
        f"KIỂM TRA TỰ ĐỘNG (do code, để tham khảo): có nhắc 'ghi âm': {'có' if flags['recording_notice'] else 'không'}; "
        f"số tiền không có trong bảng giá: {', '.join(guardrails.format_vnd(a) for a in flags['unlisted_prices']) or 'không'}.\n\n"
        f"BẢN GHI:\n{transcript[:MAX_TRANSCRIPT_CHARS]}"
    )


def score_call(session: Session, call: Call, llm) -> None:
    criteria, _ = _script_for(session, call.organization_id)
    prices = _prices(session, call.organization_id)
    flags = json.loads(call.flags_json or "{}") or transcript_flags(call.transcript or "", set(prices.values()))
    employee = session.get(Employee, call.employee_id) if call.employee_id else None
    try:
        review = llm.generate_structured(REVIEW_SYSTEM, review_prompt(call, call.transcript or "", criteria, prices,
                                                                      flags, employee.full_name if employee else None),
                                         CallReview)
    except Exception as exc:  # provider down, invalid output: the manager can retry
        logger.warning("call scoring failed for %s: %s", call.id, exc)
        call.score_status, call.processing_note = "failed", f"ai_error: {type(exc).__name__}"
        return
    rows, pct, unverified = check_review(review, criteria, call.transcript or "")
    if unverified * 2 > len(criteria):
        call.score_status, call.processing_note = "failed", f"ungrounded: {unverified}/{len(criteria)} without a quote"
        return
    call.score_json = json.dumps({
        "criteria": rows, "customer_need": review.customer_need, "call_result": review.call_result,
        "summary": review.summary, "strengths": review.strengths[:3], "improvements": review.improvements[:3],
    }, ensure_ascii=False)
    call.score_pct, call.score_status, call.scored_at = pct, "done", timeutil.now()
    call.score_model = str(getattr(llm, "model", None) or getattr(llm, "provider_name", "ai"))[:64]
    call.processing_note = None


# --------------------------------------------------------------------------- background job


def _eligible(call: Call, account: CallAccount, min_talk: int) -> str | None:
    """Why this call is not transcribed and scored, or None when it should be."""
    if not account.scoring_enabled:
        return "scoring_off"
    if call.outcome != "answered":
        return "not_answered"
    if call.talk_seconds < min_talk:
        return "too_short"
    return None


def process_due(session: Session, *, llm=None, transcriber=None, fetch=None, now: datetime | None = None,
                limit: int = 5) -> dict:
    """One pass: fetch recordings, transcribe, check and score, delete expired audio."""
    from spa.core import stt

    now = now or timeutil.now()
    transcriber = transcriber if transcriber is not None else stt.get_transcriber()
    fetch = fetch or download_recording
    counts = {"recordings": 0, "transcripts": 0, "scored": 0, "deleted": 0}

    for call in session.execute(
        select(Call).where(Call.recording_status == "pending").order_by(Call.created_at).limit(limit)
    ).scalars().all():
        account = session.get(CallAccount, call.account_id)
        call.recording_attempts += 1
        try:
            data = fetch(account, call.recording_url)
            if not data:
                raise RuntimeError("empty recording")
            folder = recordings_dir() / call.organization_id
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{call.id}{_audio_suffix(data, call.recording_url)}"
            path.write_bytes(data)
            call.recording_path, call.recording_status = str(path), "stored"
            if call.transcript_status == "none":
                call.transcript_status = "pending"
            counts["recordings"] += 1
        except Exception as exc:
            logger.warning("recording download failed for %s: %s", call.id, exc)
            call.processing_note = f"recording_error: {exc}"[:300]
            if call.recording_attempts >= MAX_RECORDING_ATTEMPTS or isinstance(exc, PermissionError):
                call.recording_status = "failed"
        session.commit()

    pending = session.execute(
        select(Call).where(Call.transcript_status == "pending", Call.ended_at.is_not(None))
        .order_by(Call.created_at).limit(limit * 4)
    ).scalars().all()
    for call in pending:
        account = session.get(CallAccount, call.account_id)
        _, min_talk = _script_for(session, call.organization_id)
        skip = _eligible(call, account, min_talk)
        if skip:
            call.transcript_status, call.score_status, call.processing_note = "off", "off", skip
        elif call.recording_status != "stored":
            call.transcript_status, call.processing_note = "off", "no_recording"
        elif transcriber is None:
            call.processing_note = "no_stt_configured"  # stays pending until a provider is set
        elif counts["transcripts"] < max(1, limit // 2):
            call.transcript_attempts += 1
            try:
                text = transcriber.transcribe(Path(call.recording_path))
            except Exception as exc:
                logger.warning("transcription failed for %s: %s", call.id, exc)
                call.processing_note = f"stt_error: {exc}"[:300]
                if call.transcript_attempts >= MAX_TRANSCRIPT_ATTEMPTS:
                    call.transcript_status = "failed"
            else:
                counts["transcripts"] += 1
                if not text.strip():
                    call.transcript_status, call.score_status, call.processing_note = "failed", "off", "no_speech"
                else:
                    call.transcript = text[:MAX_TRANSCRIPT_CHARS * 2]
                    call.transcript_status, call.score_status, call.processing_note = "done", "pending", None
                    call.flags_json = json.dumps(transcript_flags(text, set(_prices(session, call.organization_id).values())))
        session.commit()

    for call in session.execute(
        select(Call).where(Call.score_status == "pending", Call.transcript_status == "done")
        .order_by(Call.created_at).limit(limit)
    ).scalars().all():
        scorer = llm if llm is not None else ai_config.llm_for(session, call.organization_id, "calls")
        if scorer is None:
            call.processing_note = "no_ai_configured"  # stays pending until the AI is configured
        else:
            score_call(session, call, scorer)
            counts["scored"] += call.score_status == "done"
        session.commit()

    for call, days in session.execute(
        select(Call, CallAccount.recording_retention_days).join(CallAccount, CallAccount.id == Call.account_id)
        .where(Call.recording_status == "stored")
    ).all():
        if (call.started_at or call.created_at) < now - timedelta(days=days):
            if call.recording_path:
                Path(call.recording_path).unlink(missing_ok=True)
            call.recording_status, call.recording_path = "deleted", None
            if call.transcript_status == "pending":
                call.transcript_status, call.score_status, call.processing_note = "off", "off", "recording_deleted"
            counts["deleted"] += 1
    session.commit()
    return counts


# --------------------------------------------------------------------------- reading calls


def _visible(session: Session, query, ctx: TenantContext):
    """Managers see every call of their branches; other staff only their own calls (or their team's)."""
    return query.where(permissions.people(session, ctx, "calls").where(Call.employee_id))


def _bookings_from_calls(session: Session, calls: list[Call]) -> dict[str, Booking]:
    """call id → the booking it led to: same customer, made during the call or within 24 hours,
    credited to nobody else. A booking goes to the latest call before it."""
    answered = [c for c in calls if c.outcome == "answered" and c.customer_id and c.ended_at]
    if not answered:
        return {}
    by_customer: dict[str, list[Call]] = defaultdict(list)
    for c in answered:
        by_customer[c.customer_id].append(c)
    earliest = min(c.started_at for c in answered)
    latest = max(c.ended_at for c in answered) + BOOKING_WINDOW
    found: dict[str, Booking] = {}
    for booking in session.execute(
        select(Booking).where(Booking.customer_id.in_(by_customer), Booking.created_at >= earliest,
                              Booking.created_at <= latest).order_by(Booking.created_at)
    ).scalars():
        made = booking.created_at
        candidates = [c for c in by_customer[booking.customer_id]
                      if c.started_at <= made <= c.ended_at + BOOKING_WINDOW
                      and booking.sales_employee_id in (None, c.employee_id) and c.id not in found]
        if candidates:
            found[max(candidates, key=lambda c: c.started_at).id] = booking
    return found


def _range(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date):
    branch = load_branch(session, ctx, branch_id)
    if (end_day - start_day).days > 92 or end_day < start_day:
        raise InvalidRequest("Choose up to 3 months", code="invalid_range")
    return timeutil.range_bounds(start_day, end_day, branch.timezone)


def _calls_in(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date) -> list[Call]:
    ctx = permissions.require(session, ctx, "calls.view")
    start, end = _range(session, ctx, branch_id, start_day, end_day)
    query = select(Call).where(Call.branch_id == branch_id, Call.ended_at.is_not(None), Call.started_at >= start,
                               Call.started_at < end)
    return list(session.execute(_visible(session, query, ctx).order_by(Call.started_at.desc())).scalars())


def _names(session: Session, model, ids) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(session.execute(select(model.id, model.full_name).where(model.id.in_(ids))).all())


STATUS_NOTE = {
    "no_stt_configured": "Chờ cấu hình chuyển giọng nói",
    "no_ai_configured": "Chờ cấu hình AI",
    "too_short": "Quá ngắn để chấm",
    "not_answered": "Không nghe máy",
    "scoring_off": "Tắt chấm điểm",
    "no_recording": "Không có ghi âm",
    "no_speech": "Không nhận ra lời nói",
    "recording_deleted": "Ghi âm đã xóa theo hạn lưu",
    "recording_url_not_allowed": "Link ghi âm ngoài địa chỉ cho phép",
}


def _row(call: Call, employees: dict, customers: dict, booking: Booking | None) -> dict:
    note = call.processing_note or ""
    return {
        "id": call.id, "direction": call.direction, "started_at": call.started_at, "talk_seconds": call.talk_seconds,
        "outcome": call.outcome, "customer_phone": call.customer_phone, "customer_id": call.customer_id,
        "customer_name": customers.get(call.customer_id), "employee_id": call.employee_id,
        "employee_name": employees.get(call.employee_id), "agent_ref": call.agent_ref,
        "consent_warning": call.consent_warning, "has_recording": call.recording_status == "stored",
        "recording_status": call.recording_status, "transcript_status": call.transcript_status,
        "score_status": call.score_status, "score_pct": call.score_pct,
        "status_note": STATUS_NOTE.get(note.split(":")[0], note) or None,
        "booking": {"id": booking.id, "status": booking.status, "start_at": booking.start_at} if booking else None,
    }


def list_calls(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date,
               employee_id: str | None = None, outcome: str | None = None) -> list[dict]:
    calls = _calls_in(session, ctx, branch_id, start_day, end_day)
    bookings = _bookings_from_calls(session, calls)
    if employee_id:
        calls = [c for c in calls if c.employee_id == employee_id]
    if outcome:
        calls = [c for c in calls if c.outcome == outcome]
    employees = _names(session, Employee, (c.employee_id for c in calls))
    customers = _names(session, Customer, (c.customer_id for c in calls))
    return [_row(c, employees, customers, bookings.get(c.id)) for c in calls[:500]]


def _load_call(session: Session, ctx: TenantContext, call_id: str) -> Call:
    ctx = permissions.require(session, ctx, "calls.view")
    call = session.get(Call, call_id)
    if call is None or call.organization_id != ctx.organization_id:
        raise NotFound("Call not found")
    ctx.check_branch(call.branch_id)
    if not permissions.people(session, ctx, "calls").covers(call.employee_id, call.branch_id):
        raise NotFound("Call not found")
    return call


def get_call(session: Session, ctx: TenantContext, call_id: str) -> dict:
    call = _load_call(session, ctx, call_id)
    nearby = []
    if call.customer_id:
        nearby = list(session.execute(select(Call).where(Call.customer_id == call.customer_id,
                                                         Call.ended_at.is_not(None))).scalars())
    booking = _bookings_from_calls(session, nearby or [call]).get(call.id)
    row = _row(call, _names(session, Employee, [call.employee_id]), _names(session, Customer, [call.customer_id]),
               booking)
    row.update({
        "hotline": call.hotline, "end_cause": call.end_cause, "answered_at": call.answered_at,
        "ended_at": call.ended_at, "transcript": call.transcript,
        "flags": json.loads(call.flags_json) if call.flags_json else None,
        "review": json.loads(call.score_json) if call.score_json else None, "score_model": call.score_model,
        "scored_at": call.scored_at, "processing_note": call.processing_note,
    })
    writer = session.get(User, call.summary_by_user_id) if call.summary_by_user_id else None
    row["summary"] = call.summary or (row["review"] or {}).get("summary")
    row["summary_source"] = call.summary_source or ("ai" if row["summary"] else None)
    if not row["summary"] and call.transcript:  # no model: the customer's and staff's own sentences
        row["summary"] = call_notes.summarize(call.transcript, set(_prices(session, call.organization_id).values())) or None
        row["summary_source"] = "quotes" if row["summary"] else None
    row["summary_by"] = writer.full_name if writer else None
    return row


def recording_path(session: Session, ctx: TenantContext, call_id: str) -> Path:
    call = _load_call(session, ctx, call_id)
    if call.recording_status != "stored" or not call.recording_path or not Path(call.recording_path).is_file():
        raise NotFound("No recording for this call", code="no_recording")
    return Path(call.recording_path)


def save_summary(session: Session, ctx: TenantContext, call_id: str, text: str) -> dict:
    """Correct the AI's summary, or write one for a call without a recording. Who wrote it stays visible."""
    call = _load_call(session, ctx, call_id)
    text = (text or "").strip()
    had_ai = bool(call.score_json)
    call.summary = text[:5000] or None
    call.summary_source = ("edited" if had_ai else "manual") if text else None
    call.summary_by_user_id = ctx.user_id if text else None
    session.commit()
    return get_call(session, ctx, call_id)


def set_transcript(session: Session, ctx: TenantContext, call_id: str, text: str) -> dict:
    """The words of a call typed or pasted in (no speech-to-text service, or one that failed). The checks made by code run
    on it at once, scoring follows if an AI model is configured."""
    ctx = permissions.require(session, ctx, "calls.score")
    call = _load_call(session, ctx, call_id)
    text = (text or "").strip()
    if len(text) < 20:
        raise InvalidRequest("Too short to be a transcript", code="transcript_too_short")
    call.transcript, call.transcript_status = text[:50_000], "done"
    call.flags_json = json.dumps(transcript_flags(call.transcript, set(_prices(session, call.organization_id).values())))
    call.score_json = call.score_pct = None
    call.score_status = "pending"
    call.summary = call.summary_source = call.summary_by_user_id = None
    session.commit()
    return get_call(session, ctx, call_id)


def rescore(session: Session, ctx: TenantContext, call_id: str) -> dict:
    """Run speech-to-text and scoring again (after changing the script, or when they failed)."""
    ctx = permissions.require(session, ctx, "calls.score")
    call = _load_call(session, ctx, call_id)
    if call.recording_status == "stored":
        call.transcript_status, call.score_status, call.transcript_attempts = "pending", "none", 0
    elif call.transcript_status == "done":
        call.score_status = "pending"
    else:
        raise InvalidRequest("This call has no recording or transcript to score", code="nothing_to_score")
    call.processing_note = None
    session.commit()
    return get_call(session, ctx, call_id)


def summary(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """Per employee: calls out and in, how many were picked up, talk time, bookings that came from
    calls and how many of those customers came, average score."""
    calls = _calls_in(session, ctx, branch_id, start_day, end_day)
    bookings = _bookings_from_calls(session, calls)
    rows: dict[str | None, dict] = defaultdict(lambda: {
        "outbound": 0, "outbound_answered": 0, "inbound": 0, "inbound_answered": 0, "talk_seconds": 0,
        "bookings": 0, "showed_up": 0, "scored": 0, "score_total": 0, "consent_warnings": 0})
    for call in calls:
        row = rows[call.employee_id]
        answered = call.outcome == "answered"
        row[call.direction] += 1
        row[f"{call.direction}_answered"] += answered
        row["talk_seconds"] += call.talk_seconds
        row["consent_warnings"] += bool(call.consent_warning)
        if call.score_status == "done" and call.score_pct is not None:
            row["scored"] += 1
            row["score_total"] += call.score_pct
        booking = bookings.get(call.id)
        if booking:
            row["bookings"] += 1
            row["showed_up"] += booking.status in SHOWED_UP
    names = _names(session, Employee, rows)
    out = []
    for employee_id, row in rows.items():
        answered = row["outbound_answered"] + row["inbound_answered"]
        out.append({
            "employee_id": employee_id, "employee_name": names.get(employee_id),
            **{k: v for k, v in row.items() if k != "score_total"},
            "answer_rate_pct": round(100 * row["outbound_answered"] / row["outbound"]) if row["outbound"] else None,
            "avg_talk_seconds": round(row["talk_seconds"] / answered) if answered else None,
            "avg_score_pct": round(row["score_total"] / row["scored"]) if row["scored"] else None,
        })
    out.sort(key=lambda r: (r["employee_id"] is None, -(r["outbound"] + r["inbound"])))
    return {"branch_id": branch_id, "start_day": start_day, "end_day": end_day, "employees": out}


def day_facts(session: Session, branch_id: str, start: datetime, end: datetime) -> dict | None:
    """For the daily report: the branch's calls that day, or None when it has no call centre."""
    if session.execute(select(CallAccount.id).where(CallAccount.branch_id == branch_id).limit(1)).first() is None:
        return None
    calls = list(session.execute(select(Call).where(Call.branch_id == branch_id, Call.ended_at.is_not(None),
                                                    Call.started_at >= start, Call.started_at < end)).scalars())
    out = [c for c in calls if c.direction == "outbound"]
    return {
        "calls_out": len(out),
        "calls_out_answered": sum(c.outcome == "answered" for c in out),
        "calls_in": len(calls) - len(out),
        "calls_in_missed": sum(c.direction == "inbound" and c.outcome != "answered" for c in calls),
        "bookings_from_calls": len(_bookings_from_calls(session, calls)),
        "consent_warnings": sum(bool(c.consent_warning) for c in calls),
    }


def setup_status(session: Session, ctx: TenantContext) -> dict:
    from spa.core import stt

    transcriber = stt.get_transcriber()
    return {"stt_provider": transcriber.name if transcriber else None, "ai_configured": ai_config.ready(session, ctx.organization_id, "calls")}
