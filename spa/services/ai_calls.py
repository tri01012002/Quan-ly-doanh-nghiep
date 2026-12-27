"""Calls the system makes by itself: a Vietnamese voice says a short approved text, the customer answers with a key.

What it is for: confirming tomorrow's appointments, asking after a visit, recalls, and people who left their details.
A key can bring a member of staff on the line, and every answer ends as something a person sees: a note on the
customer and, where needed, a care task due at once.

Why keys and not free speech: the call centre's documented call actions (Stringee SCCO: talk, input, connect) read a
text aloud and report a pressed key; they describe no way to hear a sentence and answer it live.

Rules kept here in code, whatever the campaign says (Decree 91/2020 on advertising calls):
- it always says first that it is an automatic assistant, and of whom; pressing 9 stops all marketing contact;
- advertising (recall, new_lead) only with recorded marketing consent, 08:00-17:00, once in 24 hours per person;
- service calls (confirm_booking, after_visit) never to someone who asked not to be contacted, 08:00-20:00;
- the text never names the treatment: someone else may pick up.

Nothing is dialled until a manager starts the round and the call centre, the number shown and a public https address
are there (``readiness``). ``rehearse`` plays the same dialogue on screen without calling anybody.
"""

from __future__ import annotations

import logging
import re
import secrets
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from spa import timeutil
from spa.ai import guardrails
from spa.config import settings
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (AiCall, AiCampaign, AiSettings, Booking, Branch, Call, CallAccount, Customer, Organization, User)
from spa.models.ai import CAMPAIGN_PURPOSES
from spa.services import ai_config, calls, care, customers, notifications, permissions, recalls
from spa.tenancy import TenantContext, load_branch

logger = logging.getLogger("spa.ai")
CALLOUT_URL = "https://api.stringee.com/v1/call2/callout"
MARKETING = ("recall", "new_lead")
HOURS = {True: (8, 17), False: (8, 20)}  # marketing: Decree 91/2020; service calls: the hours of our other messages
RETRY = timedelta(hours=3)
LOST_AFTER = timedelta(minutes=15)  # no word from the call centre: counts as not answered
PER_PASS = 5
MAX_PEOPLE = 500

PURPOSES = {
    "confirm_booking": "Xác nhận lịch hẹn ngày mai", "after_visit": "Hỏi thăm sau dịch vụ",
    "recall": "Nhắc khách tới kỳ quay lại", "new_lead": "Gọi khách mới để lại thông tin",
}
DEFAULT_MESSAGE = {
    "confirm_booking": "Anh chị có lịch hẹn lúc {gio}, ngày {ngay}. Xác nhận sẽ đến, bấm phím 1. Muốn đổi giờ, bấm phím 2.",
    "after_visit": "Cảm ơn anh chị đã ghé {co_so}. Nếu anh chị hài lòng, bấm phím 1. Nếu có điều chưa ổn, bấm phím 2.",
    "recall": "Đã đến lúc anh chị ghé {co_so} để được chăm sóc lại. Muốn chúng tôi gọi lại sắp lịch, bấm phím 1. Chưa cần lúc này, bấm phím 2.",
    "new_lead": "Anh chị vừa để lại thông tin cho {co_so}. Muốn chuyên viên gọi tư vấn ngay, bấm phím 1. Để lúc khác, bấm phím 2.",
}
KEYS = {
    "confirm_booking": {"1": "confirmed", "2": "reschedule"}, "after_visit": {"1": "satisfied", "2": "problem"},
    "recall": {"1": "interested", "2": "not_now"}, "new_lead": {"1": "interested", "2": "not_now"},
}
RESULTS = {
    "confirmed": "Xác nhận sẽ đến", "reschedule": "Muốn đổi giờ", "satisfied": "Hài lòng", "problem": "Có điều chưa ổn",
    "interested": "Muốn được gọi lại", "not_now": "Chưa cần lúc này", "staff": "Gặp nhân viên", "stop": "Yêu cầu không gọi nữa",
    "no_key": "Nghe máy, không bấm phím",
}
GOODBYE = {
    "confirmed": "Cảm ơn anh chị. Hẹn gặp anh chị đúng giờ.", "reschedule": "Nhân viên sẽ gọi lại sớm để đổi giờ. Cảm ơn anh chị.",
    "satisfied": "Cảm ơn anh chị. Chúc anh chị một ngày tốt lành.", "problem": "Chúng tôi xin lỗi anh chị. Nhân viên sẽ gọi lại ngay.",
    "interested": "Cảm ơn anh chị. Nhân viên sẽ gọi lại sớm.", "not_now": "Cảm ơn anh chị. Hẹn anh chị dịp khác.",
    "staff": "Xin anh chị giữ máy, chúng tôi nối máy cho nhân viên.",
    "staff_later": "Nhân viên sẽ gọi lại cho anh chị ngay. Cảm ơn anh chị.",
    "stop": "Chúng tôi sẽ không gọi cho anh chị nữa. Xin lỗi đã làm phiền.", "no_key": "Cảm ơn anh chị đã nghe máy. Xin chào.",
}
# result -> (kind of care task, title, minutes until due); the others need nobody.
FOLLOW = {
    "reschedule": ("confirm_booking", "Khách muốn đổi giờ hẹn", 30), "problem": ("after_visit", "Khách báo có điều chưa ổn sau dịch vụ", 15),
    "interested": ("call_back", "Khách muốn được gọi tư vấn", 15), "staff": ("call_back", "Khách muốn gặp nhân viên", 10),
}


# --------------------------------------------------------------------------- can it call at all


def readiness(session: Session, organization_id: str) -> list[dict]:
    """What is needed before a real call, and which parts are there."""
    row = session.get(AiSettings, organization_id)
    account = session.get(CallAccount, row.call_account_id) if row and row.call_account_id else None
    return [
        {"key": "account", "label": "Tổng đài Stringee có khóa API", "ok": bool(account and account.is_active and account.api_key_sid and account.api_key_secret)},
        {"key": "number", "label": "Số tổng đài hiện cho khách", "ok": bool(row and row.caller_number)},
        {"key": "address", "label": "CRM có tên miền HTTPS (tổng đài báo phím bấm về đây)", "ok": settings.PUBLIC_BASE_URL.startswith("https://")},
    ]


def _ready(session: Session, organization_id: str) -> bool:
    return all(p["ok"] for p in readiness(session, organization_id))


# --------------------------------------------------------------------------- what is said


def _spoken(text: str) -> str:
    return " ".join(text.split())


def text_for(session: Session, campaign: AiCampaign, customer: Customer, booking: Booking | None) -> str:
    """The whole text of one call: who is calling (fixed), the campaign's message, the keys that always work (fixed)."""
    org = session.get(Organization, campaign.organization_id)
    branch = session.get(Branch, campaign.branch_id)
    at = booking.start_at.astimezone(timeutil.zone(branch.timezone)) if booking else None
    values = {"ten": customer.full_name, "co_so": branch.name, "gio": f"{at.hour} giờ" + (f" {at.minute}" if at.minute else "") if at else "",
              "ngay": f"{at.day} tháng {at.month}" if at else ""}
    body = re.sub(r"\{(\w+)\}", lambda m: values[m[1]], campaign.message)
    stop = "Không muốn nhận cuộc gọi như thế này, bấm phím 9."
    return _spoken(f"Xin chào {customer.full_name}. Đây là trợ lý tự động của {org.name}. {body} Gặp nhân viên, bấm phím 0. {stop}")


def _check_message(purpose: str, message: str) -> str:
    message = _spoken(message or "")
    if not 20 <= len(message) <= 500:
        raise InvalidRequest("The message needs 20 to 500 characters", code="ai_call_message")
    allowed = {"ten", "co_so"} | ({"gio", "ngay"} if purpose == "confirm_booking" else set())
    if set(re.findall(r"\{(\w*)\}", message)) - allowed or re.search(r"[{}]", re.sub(r"\{\w+\}", "", message)):
        raise InvalidRequest("Unknown field in the message", code="ai_call_field", details={"allowed": sorted(allowed)})
    if any(f"phím {k}" not in message for k in ("1", "2")):
        raise InvalidRequest("Say what keys 1 and 2 do", code="ai_call_keys")
    if guardrails.reply_problems(message, set(), set()):
        raise InvalidRequest("No prices, percentages or promises of results in an automatic call", code="ai_call_claims")
    return message


# --------------------------------------------------------------------------- whom to call


def _why_not(session: Session, campaign: AiCampaign, c: Customer) -> str | None:
    if c.deleted_at is not None:
        return "Hồ sơ đã xóa"
    if c.do_not_contact:
        return "Khách yêu cầu không liên hệ"
    if campaign.purpose in MARKETING and not c.marketing_consent:
        return "Chưa đồng ý nhận cuộc gọi quảng cáo"
    if not re.fullmatch(r"0\d{9,10}", c.phone or ""):
        return "Không phải số Việt Nam"
    if campaign.purpose in MARKETING and session.execute(select(AiCall.id).join(AiCampaign, AiCampaign.id == AiCall.campaign_id).where(
            AiCall.customer_id == c.id, AiCampaign.purpose.in_(MARKETING), AiCall.dialed_at > timeutil.now() - timedelta(hours=24))
            .limit(1)).first():
        return "Đã gọi trong 24 giờ qua"
    return None


def _candidates(session: Session, campaign: AiCampaign) -> list[tuple[Customer, Booking | None, str]]:
    """(customer, booking, key that keeps them from being called twice for the same thing)."""
    branch = session.get(Branch, campaign.branch_id)
    today = timeutil.local_today(branch.timezone)

    def booked(day: date, statuses: tuple[str, ...]):
        start, end = timeutil.day_bounds(day, branch.timezone)
        return session.execute(select(Customer, Booking).join(Booking, Booking.customer_id == Customer.id).where(
            Booking.branch_id == branch.id, Booking.status.in_(statuses), Booking.start_at >= start, Booking.start_at < end)
            .order_by(Booking.start_at).limit(MAX_PEOPLE)).all()

    if campaign.purpose == "confirm_booking":
        return [(c, b, f"{b.id}:{b.start_at:%Y%m%d%H%M}") for c, b in booked(today + timedelta(days=1), ("confirmed",))]
    if campaign.purpose == "after_visit":
        rows, seen = [], set()
        for c, b in booked(today - timedelta(days=1), ("completed",)):
            if c.id not in seen:  # one question for one visit, whatever was done
                seen.add(c.id)
                rows.append((c, b, f"{c.id}:{today - timedelta(days=1)}"))
        return rows
    if campaign.purpose == "recall":
        due = recalls.due_list(session, campaign.organization_id, branch_id=branch.id, horizon=0)
        rows = {d.customer_id: (d.customer, None, f"{d.customer_id}:{d.due_day}") for d in due if d.state == "due"}
        return list(rows.values())[:MAX_PEOPLE]
    fresh = session.execute(select(Customer).where(
        Customer.organization_id == campaign.organization_id, Customer.branch_id == branch.id, Customer.lead_status == "new",
        Customer.deleted_at.is_(None), Customer.last_contacted_at.is_(None), Customer.created_at > timeutil.now() - timedelta(days=7))
        .order_by(Customer.created_at.desc()).limit(MAX_PEOPLE)).scalars()
    return [(c, None, c.id) for c in fresh]


def _fill(session: Session, campaign: AiCampaign) -> int:
    known = set(session.execute(select(AiCall.dedupe_key).where(AiCall.campaign_id == campaign.id)).scalars())
    added = 0
    for customer, booking, key in _candidates(session, campaign):
        if key in known:
            continue
        known.add(key)
        reason = _why_not(session, campaign, customer)
        session.add(AiCall(organization_id=campaign.organization_id, campaign_id=campaign.id, customer_id=customer.id,
                           booking_id=booking.id if booking else None, dedupe_key=key, token=secrets.token_urlsafe(24),
                           status="skipped" if reason else "queued", reason=reason, attempts=0))
        added += reason is None
    session.flush()
    return added


# --------------------------------------------------------------------------- rounds, as the screen shows them


def _load(session: Session, ctx: TenantContext, campaign_id: str) -> AiCampaign:
    campaign = session.get(AiCampaign, campaign_id)
    if campaign is None or campaign.organization_id != ctx.organization_id:
        raise NotFound("Not found", code="ai_campaign_not_found")
    ctx.check_branch(campaign.branch_id)
    return campaign


def _out(session: Session, rows: list[AiCampaign]) -> list[dict]:
    counts: dict[str, dict[str, int]] = {}
    for cid, status, result, n in session.execute(select(AiCall.campaign_id, AiCall.status, AiCall.result, func.count()).where(
            AiCall.campaign_id.in_([r.id for r in rows])).group_by(AiCall.campaign_id, AiCall.status, AiCall.result)).all():
        c = counts.setdefault(cid, {})
        c[status] = c.get(status, 0) + n
        if result:
            c[f"r:{result}"] = c.get(f"r:{result}", 0) + n
    branches = dict(session.execute(select(Branch.id, Branch.name)).all()) if rows else {}
    return [{
        "id": r.id, "name": r.name, "purpose": r.purpose, "purpose_label": PURPOSES[r.purpose], "message": r.message, "daily": r.daily,
        "marketing": r.purpose in MARKETING, "start_hour": r.start_hour, "end_hour": r.end_hour, "max_attempts": r.max_attempts,
        "status": r.status, "branch_id": r.branch_id, "branch_name": branches.get(r.branch_id), "created_at": r.created_at, "started_at": r.started_at,
        "counts": {k: v for k, v in counts.get(r.id, {}).items() if not k.startswith("r:")},
        "results": [{"key": k, "label": v, "count": counts[r.id][f"r:{k}"]} for k, v in RESULTS.items() if f"r:{k}" in counts.get(r.id, {})],
    } for r in rows]


def overview(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "ai.calls_view")
    rows = list(session.execute(select(AiCampaign).where(AiCampaign.organization_id == ctx.organization_id, ctx.only(AiCampaign.branch_id))
                                .order_by(AiCampaign.created_at.desc()).limit(50)).scalars())
    parts = readiness(session, ctx.organization_id)
    return {"campaigns": _out(session, rows), "ready": all(p["ok"] for p in parts), "parts": parts,
            "purposes": [{"key": k, "label": v, "message": DEFAULT_MESSAGE[k], "marketing": k in MARKETING, "hours": HOURS[k in MARKETING]}
                         for k, v in PURPOSES.items()],
            "can_manage": permissions.has(session, ctx, "ai.calls_manage")}


def detail(session: Session, ctx: TenantContext, campaign_id: str) -> dict:
    """The round and its people. Someone who only sees their own customers sees only those."""
    ctx = permissions.require(session, ctx, "ai.calls_view")
    campaign = _load(session, ctx, campaign_id)
    rows = session.execute(select(AiCall, Customer).join(Customer, Customer.id == AiCall.customer_id).where(
        AiCall.campaign_id == campaign.id, customers.visible_condition(session, ctx))
        .order_by(AiCall.finished_at.desc().nulls_last(), AiCall.created_at).limit(MAX_PEOPLE)).all()
    contact = permissions.has(session, ctx, "customers.contact")
    return {**_out(session, [campaign])[0], "calls": [{
        "id": a.id, "customer_id": c.id, "customer_name": c.full_name, "customer_phone": c.phone if contact else customers.mask_phone(c.phone),
        "status": a.status, "reason": a.reason, "attempts": a.attempts, "result": a.result, "result_label": RESULTS.get(a.result),
        "dialed_at": a.dialed_at, "next_try_at": a.next_try_at, "finished_at": a.finished_at,
    } for a, c in rows]}


def save(session: Session, ctx: TenantContext, campaign_id: str | None, *, branch_id: str, name: str, purpose: str, message: str,
         daily: bool = False, start_hour: int = 9, end_hour: int = 17, max_attempts: int = 2) -> dict:
    ctx = permissions.require(session, ctx, "ai.calls_manage")
    if purpose not in CAMPAIGN_PURPOSES:
        raise InvalidRequest("Unknown purpose", code="ai_call_purpose")
    load_branch(session, ctx, branch_id)
    low, high = HOURS[purpose in MARKETING]
    if not low <= start_hour < end_hour <= high:
        raise InvalidRequest("Outside the hours allowed for this kind of call", code="ai_call_hours", details={"from": low, "to": high})
    name = _spoken(name or "")
    if not 3 <= len(name) <= 200:
        raise InvalidRequest("Give the round a name", code="ai_call_name")
    if campaign_id is None:
        campaign = AiCampaign(organization_id=ctx.organization_id, created_by_user_id=ctx.user_id, status="draft")
        session.add(campaign)
    else:
        campaign = _load(session, ctx, campaign_id)
        if campaign.status == "running":
            raise Conflict("Pause it before changing it", code="ai_campaign_running")
        if campaign.purpose != purpose and campaign.started_at is not None:
            raise Conflict("This round has already called for its purpose", code="ai_campaign_started")
    campaign.branch_id, campaign.name, campaign.purpose, campaign.daily = branch_id, name, purpose, daily
    campaign.message = _check_message(purpose, message)
    campaign.start_hour, campaign.end_hour, campaign.max_attempts = start_hour, end_hour, max_attempts
    session.commit()
    return _out(session, [campaign])[0]


def preview(session: Session, ctx: TenantContext, campaign_id: str) -> dict:
    """Whom a round would call today and whom not, and the text of the first call. Nothing is stored."""
    ctx = permissions.require(session, ctx, "ai.calls_manage")
    campaign = _load(session, ctx, campaign_id)
    people, skipped, text = 0, {}, None
    done = set(session.execute(select(AiCall.dedupe_key).where(AiCall.campaign_id == campaign.id, AiCall.status != "queued")).scalars())
    for customer, booking, key in _candidates(session, campaign):
        if key in done:
            continue
        reason = _why_not(session, campaign, customer)
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
        else:
            people += 1
            text = text or text_for(session, campaign, customer, booking)
    return {"people": people, "skipped": [{"reason": k, "count": v} for k, v in skipped.items()], "text": text or _sample(session, campaign),
            "keys": _keys(campaign)}


def _keys(campaign: AiCampaign) -> list[dict]:
    pairs = {**KEYS[campaign.purpose], "0": "staff", "9": "stop"}
    return [{"key": k, "label": RESULTS[v], "answer": GOODBYE[v]} for k, v in pairs.items()]


def _sample(session: Session, campaign: AiCampaign) -> str:
    tomorrow = timeutil.now() + timedelta(days=1)
    return text_for(session, campaign, Customer(full_name="Nguyễn Văn A"), Booking(start_at=tomorrow.replace(hour=2, minute=0)))


def set_status(session: Session, ctx: TenantContext, campaign_id: str, status: str) -> dict:
    """Start, pause or end a round. Starting needs a manager and a call centre that can really call."""
    ctx = permissions.require(session, ctx, "ai.calls_manage")
    campaign = _load(session, ctx, campaign_id)
    allowed = {"running": ("draft", "paused"), "paused": ("running",), "done": ("draft", "running", "paused")}
    if status not in allowed or campaign.status not in allowed[status]:
        raise Conflict("The round is not in a state for this", code="ai_campaign_state")
    if status == "running":
        if not _ready(session, ctx.organization_id):
            raise Conflict("The call centre is not set up yet", code="ai_calls_not_ready",
                           details={"missing": [p["label"] for p in readiness(session, ctx.organization_id) if not p["ok"]]})
        _fill(session, campaign)
        campaign.started_at, campaign.started_by_user_id = campaign.started_at or timeutil.now(), ctx.user_id
    if status == "done":
        session.execute(update(AiCall).where(AiCall.campaign_id == campaign.id, AiCall.status == "queued")
                        .values(status="skipped", reason="Đã kết thúc đợt gọi"))
    campaign.status = status
    session.commit()
    return _out(session, [campaign])[0]


# --------------------------------------------------------------------------- dialling


def _actions(text: str, voice: str, answer_url: str) -> list[dict]:
    """Reads the text; the next action must be ``input`` for a key to interrupt it (Stringee SCCO)."""
    return [{"action": "talk", "text": text, "voice": voice, "speed": 0, "bargeIn": True, "loop": 1},
            {"action": "input", "eventUrl": answer_url, "timeOut": 8, "submitOnHash": False, "maxDigits": 1}]


def _intl(phone: str) -> str:
    return "84" + phone[1:] if phone.startswith("0") else phone.lstrip("+")


def dial(session: Session, call: AiCall, campaign: AiCampaign, client: httpx.Client | None = None) -> bool:
    row = session.get(AiSettings, call.organization_id)
    account = session.get(CallAccount, row.call_account_id)
    customer = session.get(Customer, call.customer_id)
    booking = session.get(Booking, call.booking_id) if call.booking_id else None
    text = text_for(session, campaign, customer, booking)
    url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}{settings.API_PREFIX}/webhooks/ai-calls/{call.token}"
    number = _intl(row.caller_number)
    body = {"from": {"type": "external", "number": number, "alias": number},
            "to": [{"type": "external", "number": _intl(customer.phone), "alias": _intl(customer.phone)}],
            "actions": _actions(text, row.voice, url)}
    call.status, call.dialed_at, call.attempts, call.next_try_at = "dialing", timeutil.now(), call.attempts + 1, None
    session.commit()  # before the request: a crash must not dial the same person again and again
    try:
        response = (client or httpx.Client(timeout=15)).post(CALLOUT_URL, json=body, headers={"X-STRINGEE-AUTH": calls.stringee_token(account)})
        answer = response.json() if response.status_code == 200 else {}
        code = answer.get("r", f"http {response.status_code}")
    except (httpx.HTTPError, ValueError) as exc:
        code, answer = type(exc).__name__, {}
    if code != 0:
        logger.warning("AI call not placed: %s", code)
        _not_reached(call, campaign, "failed", f"Tổng đài không nhận cuộc gọi ({code})"[:300])
        session.commit()
        return False
    call.provider_call_id = str(answer["call_id"])[:128] if answer.get("call_id") else None
    session.commit()
    return True


def _not_reached(call: AiCall, campaign: AiCampaign, status: str, reason: str) -> None:
    """Try again later, or give up. Advertising is never tried twice within a day."""
    if call.attempts < campaign.max_attempts:
        call.status, call.reason = "queued", reason
        call.next_try_at = timeutil.now() + (timedelta(hours=24) if campaign.purpose in MARKETING else RETRY)
    else:
        call.status, call.reason, call.finished_at = status, reason, timeutil.now()


def run_due(session: Session, client: httpx.Client | None = None) -> int:
    """One pass of the worker: new people for the daily rounds, lost calls, then up to PER_PASS calls per spa."""
    now, placed = timeutil.now(), 0
    for call, campaign in session.execute(select(AiCall, AiCampaign).join(AiCampaign, AiCampaign.id == AiCall.campaign_id).where(
            AiCall.status == "dialing", AiCall.dialed_at < now - LOST_AFTER)).all():
        _not_reached(call, campaign, "no_answer", "Không nghe máy")
    session.commit()
    by_org: dict[str, int] = {}
    for campaign in session.execute(select(AiCampaign).where(AiCampaign.status == "running").order_by(AiCampaign.started_at)).scalars().all():
        branch = session.get(Branch, campaign.branch_id)
        low, high = HOURS[campaign.purpose in MARKETING]
        hour = now.astimezone(timeutil.zone(branch.timezone)).hour
        if not max(low, campaign.start_hour) <= hour < min(high, campaign.end_hour) or not _ready(session, campaign.organization_id):
            continue
        if campaign.daily:
            _fill(session, campaign)
            session.commit()
        waiting = session.execute(select(AiCall).where(AiCall.campaign_id == campaign.id, AiCall.status == "queued",
                                                       (AiCall.next_try_at.is_(None)) | (AiCall.next_try_at <= now))
                                  .order_by(AiCall.created_at).limit(PER_PASS)).scalars().all()
        for call in waiting:
            if by_org.get(campaign.organization_id, 0) >= PER_PASS:
                break
            customer = session.get(Customer, call.customer_id)
            booking = session.get(Booking, call.booking_id) if call.booking_id else None
            reason = _why_not(session, campaign, customer)  # asked again: things change between the list and the call
            if campaign.purpose == "confirm_booking" and (booking is None or booking.status != "confirmed" or booking.start_at <= now):
                reason = "Lịch hẹn đã đổi hoặc đã hủy"
            if reason:
                call.status, call.reason, call.finished_at = "skipped", reason, now
                session.commit()
                continue
            by_org[campaign.organization_id] = by_org.get(campaign.organization_id, 0) + 1
            placed += dial(session, call, campaign, client)
        if not campaign.daily and session.execute(select(AiCall.id).where(
                AiCall.campaign_id == campaign.id, AiCall.status.in_(("queued", "dialing"))).limit(1)).first() is None:
            campaign.status = "done"
            session.commit()
    return placed


# --------------------------------------------------------------------------- what the customer answered


def _finish(session: Session, call: AiCall, campaign: AiCampaign, result: str) -> None:
    now = timeutil.now()
    customer = session.get(Customer, call.customer_id)
    call.status, call.result, call.finished_at, call.reason = "answered", result, now, None
    system = TenantContext(user_id="system", organization_id=call.organization_id, role="manager")
    customers.add_activity(session, system, customer, "call", f"Trợ lý tự động gọi ({PURPOSES[campaign.purpose].lower()}): {RESULTS[result]}")
    if result == "stop":
        customer.do_not_contact, customer.marketing_consent, customer.consent_updated_at = True, False, now
        customers.add_activity(session, system, customer, "note", "Khách bấm phím 9: ngừng mọi liên hệ tiếp thị")
    elif result in FOLLOW:
        kind, title, minutes = FOLLOW[result]
        if campaign.purpose not in MARKETING:
            kind = campaign.purpose  # they asked: allowed without marketing consent
        task = care._add(session, customer, kind, f"{title}: {customer.full_name}", now + timedelta(minutes=minutes), key=f"aicall:{call.id}",
                         booking_id=call.booking_id, branch_id=campaign.branch_id)
        who = {task.assigned_user_id} if task is not None and task.assigned_user_id else {campaign.started_by_user_id}
        notifications.send(session, call.organization_id, who, "care_due", title, customer.full_name, link="care")


def key_pressed(session: Session, token: str, body: dict) -> list[dict]:
    """The call centre's report of a key (or that none came): stores the answer and says what is spoken next."""
    call = session.execute(select(AiCall).where(AiCall.token == token)).scalar_one_or_none()
    if call is None:
        raise NotFound("Unknown call")
    campaign = session.get(AiCampaign, call.campaign_id)
    row = session.get(AiSettings, call.organization_id)
    voice = row.voice if row else "female"

    def say(what: str) -> list[dict]:
        return [{"action": "talk", "text": GOODBYE[what], "voice": voice, "bargeIn": False, "loop": 1}]

    if call.result is not None:  # the same report again
        return say(call.result if call.result != "staff" else "staff_later")
    if call.status not in ("dialing", "no_answer", "queued") or call.dialed_at is None:
        raise NotFound("Unknown call")
    digit = str(body.get("dtmf") or "").strip()[:1]
    result = {**KEYS[campaign.purpose], "0": "staff", "9": "stop"}.get(digit, "no_key")
    call.key_pressed = digit or None
    if body.get("call_id"):
        call.provider_call_id = str(body["call_id"])[:128]
    _finish(session, call, campaign, result)
    session.commit()
    if result == "staff" and row and row.staff_number:
        number, staff = _intl(row.caller_number), _intl(row.staff_number)
        return [*say("staff"), {"action": "connect", "from": {"type": "external", "number": number, "alias": number},
                                "to": {"type": "external", "number": staff, "alias": staff}, "timeout": 45, "peerToPeerCall": False}]
    return say("staff_later" if result == "staff" else result)


def call_ended(session: Session, ended: Call) -> None:
    """The call centre's end-of-call record: tells apart nobody picked up from picked up without pressing a key."""
    if ended.direction != "outbound" or ended.outcome is None:
        return
    query = select(AiCall, AiCampaign).join(AiCampaign, AiCampaign.id == AiCall.campaign_id).where(
        AiCall.organization_id == ended.organization_id, AiCall.status == "dialing")
    found = session.execute(query.where(AiCall.provider_call_id == ended.provider_call_id)).first()
    if found is None and ended.customer_id:
        found = session.execute(query.where(AiCall.customer_id == ended.customer_id, AiCall.provider_call_id.is_(None),
                                            AiCall.dialed_at > timeutil.now() - LOST_AFTER)).first()
    if found is None:
        return
    call, campaign = found
    call.provider_call_id = ended.provider_call_id
    if ended.outcome == "answered":
        _finish(session, call, campaign, "no_key")
    else:
        _not_reached(call, campaign, "no_answer", {"busy": "Máy bận", "failed": "Không gọi được"}.get(ended.outcome, "Không nghe máy"))
    session.commit()


def rehearse(session: Session, ctx: TenantContext, *, purpose: str, message: str, branch_id: str) -> dict:
    """The dialogue of a round that is still being written, for the screen to read aloud. Calls nobody."""
    ctx = permissions.require(session, ctx, "ai.calls_manage")
    if purpose not in CAMPAIGN_PURPOSES:
        raise InvalidRequest("Unknown purpose", code="ai_call_purpose")
    load_branch(session, ctx, branch_id)
    campaign = AiCampaign(organization_id=ctx.organization_id, branch_id=branch_id, purpose=purpose, message=_check_message(purpose, message))
    return {"text": _sample(session, campaign), "keys": _keys(campaign), "no_key": GOODBYE["no_key"]}
