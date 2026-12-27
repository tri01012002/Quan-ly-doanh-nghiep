"""Which AI helpers are on, with whose key, and how much they may be used (Cấu hình > Trợ lý AI).

Every helper works without a language model: lists, checks and figures are worked out by code from the spa's own data.
The model only words things or reads free text, and each use is switched on by the owner separately, because each sends
something outside. The key is stored encrypted and never sent back to the browser. No row in ``ai_settings``: the
server's .env decides, as before.
"""

from __future__ import annotations

import logging
import re

from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import InvalidRequest, TooManyRequests
from spa.models import AiSettings, CallAccount
from spa.services import permissions
from spa.tenancy import TenantContext

logger = logging.getLogger("spa.ai")

# use -> (name, what leaves the spa when it is on)
USES: dict[str, tuple[str, str]] = {
    "assistant": ("Hỏi đáp nội bộ", "Câu hỏi đã bỏ số điện thoại, email; số liệu tổng hợp"),
    "sales": ("Lời thoại cho telesale", "Nhu cầu, nguồn khách, tên dịch vụ, kịch bản đã duyệt. Không gửi tên, số điện thoại"),
    "accounting": ("Nhận xét sổ sách, phân loại chi phí", "Loại việc cần kiểm tra và tổng tiền; nội dung phiếu chi đã bỏ số tài khoản"),
    "owner": ("Nhận xét bản tin điều hành", "Số liệu tổng hợp. Không gửi tên khách, tên nhân viên"),
    "report": ("Nhận xét báo cáo hằng ngày", "Số liệu tổng hợp trong ngày"),
    "calls": ("Chấm cuộc gọi", "Bản chữ của cuộc gọi, tiêu chí chấm, bảng giá"),
    "chat": ("Trả lời khách trong Hộp thư", "Hội thoại với khách (có thể có tên, số điện thoại khách tự nhắn), bảng giá, kho kiến thức"),
}
ENV_USES = ("report", "calls", "chat")  # on by themselves when .env names a provider
MODELS = {"claude-opus-5-6": "Claude Opus 5.6 (trả lời tốt nhất)", "claude-sonnet-5-6": "Claude Sonnet 5.6 (rẻ hơn khoảng một nửa)"}
# Stringee's Vietnamese voices (developer.stringee.com, SCCO talk).
VOICES = {"female": "Nữ (mặc định)", "male": "Nam (mặc định)", "banmai": "Ban Mai, nữ miền Bắc", "lannhi": "Lan Nhi, nữ miền Nam",
          "myan": "Mỹ An, nữ miền Trung", "leminh": "Lê Minh"}

_clients: dict[tuple, object] = {}


def _client(row: AiSettings):
    key = (row.api_key, row.model)
    if key not in _clients:
        from spa.core.llm.anthropic_provider import AnthropicProvider  # noqa: PLC0415

        if len(_clients) > 20:
            _clients.clear()
        _clients[key] = AnthropicProvider(model=row.model, effort=settings.ANTHROPIC_EFFORT, max_tokens=settings.ANTHROPIC_MAX_TOKENS,
                                          api_key=row.api_key, timeout_seconds=settings.ANTHROPIC_TIMEOUT_SECONDS)
    return _clients[key]


def is_on(session: Session, organization_id: str, use: str) -> bool:
    row = session.get(AiSettings, organization_id)
    if row is None:
        # A key typed on the screen never starts sending anything by itself: only a provider named in .env does.
        from spa.ai import runner  # noqa: PLC0415

        return (use in ENV_USES and (settings.LLM_PROVIDER in ("anthropic", "openai") or runner.overridden())) \
            or (use == "assistant" and settings.ASSISTANT_USE_AI)
    return use in row.uses.split(",")


def ready(session: Session, organization_id: str, use: str) -> bool:
    """Whether a model would be asked for this use (counts nothing)."""
    from spa.ai import runner  # noqa: PLC0415

    row = session.get(AiSettings, organization_id)
    return is_on(session, organization_id, use) and (bool(row and row.api_key) or runner.get_llm() is not None)


def llm_for(session: Session, organization_id: str, use: str):
    """The model for one use, or None: switched off, not configured, or today's limit is reached. Counts one use and
    commits, so call it before starting to change anything."""
    from spa.ai import runner  # noqa: PLC0415  (the chat runner imports services)

    assert use in USES, use
    if not is_on(session, organization_id, use):
        return None
    row = session.get(AiSettings, organization_id)
    llm = runner.get_llm() if row is None or not row.api_key or runner.overridden() else _client(row)
    if llm is None or row is None:
        return llm
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    if row.used_on != today:
        row.used_on, row.used_count = today, 0
    if row.used_count >= row.daily_limit:
        logger.warning("AI limit of the day reached (%s)", row.daily_limit)
        return None
    row.used_count += 1
    session.commit()
    return llm


# --------------------------------------------------------------------------- numbers and words of a model

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def scrub(text: str) -> str:
    """Without e-mail addresses, phone or account numbers, before it goes to an outside model."""
    return re.sub(r"\+?\d[\d .\-]{7,}\d", "[số]", re.sub(r"\S+@\S+", "[email]", text or ""))


def grounded(text: str | None, facts: str, limit: int = 900) -> str | None:
    """The model's text, or None when it holds a number that is not in what it was given."""
    text = (text or "").strip()
    known = set(_NUMBER.findall(facts))
    if not text or any(n not in known for n in _NUMBER.findall(text)):
        return None
    return text[:limit]


# --------------------------------------------------------------------------- settings screen


def out(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "ai.settings")
    row = session.get(AiSettings, ctx.organization_id)
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    on = [u for u in USES if is_on(session, ctx.organization_id, u)]
    env = settings.LLM_PROVIDER in ("anthropic", "openai")
    row = row or AiSettings(model="claude-opus-5-6", uses="", daily_limit=300, used_count=0, voice="female")
    accounts = session.query(CallAccount).filter_by(organization_id=ctx.organization_id, provider="stringee", is_active=True).all()
    return {
        "has_key": bool(row.api_key), "server_key": env, "ready": bool(row.api_key) or env,
        "model": row.model, "models": [{"key": k, "label": v} for k, v in MODELS.items()],
        "uses": [{"key": k, "label": v[0], "sends": v[1], "on": k in on} for k, v in USES.items()],
        "daily_limit": row.daily_limit, "used_today": row.used_count if row.used_on == today else 0,
        "call_account_id": row.call_account_id, "caller_number": row.caller_number, "staff_number": row.staff_number,
        "voice": row.voice, "voices": [{"key": k, "label": v} for k, v in VOICES.items()],
        "call_accounts": [{"id": a.id, "name": a.display_name} for a in accounts],
    }


def update(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "ai.settings")
    row = session.get(AiSettings, ctx.organization_id)
    if row is None:
        row = AiSettings(organization_id=ctx.organization_id, model="claude-opus-5-6", daily_limit=300, used_count=0, voice="female",
                         uses=",".join(u for u in USES if is_on(session, ctx.organization_id, u)))
        session.add(row)
    if "api_key" in fields:  # absent: keep the stored one; empty: take it away
        key = (fields["api_key"] or "").strip()
        if key and not re.fullmatch(r"sk-ant-[A-Za-z0-9_\-]{20,300}", key):
            raise InvalidRequest("This is not a Claude API key", code="ai_key_format")
        row.api_key = key or None
    if "model" in fields:
        if fields["model"] not in MODELS:
            raise InvalidRequest("Unknown model", code="ai_model")
        row.model = fields["model"]
    if "uses" in fields:
        if set(fields["uses"]) - set(USES):
            raise InvalidRequest("Unknown use", code="ai_use")
        row.uses = ",".join(u for u in USES if u in fields["uses"])
    if "daily_limit" in fields:
        row.daily_limit = fields["daily_limit"]
    if "voice" in fields:
        if fields["voice"] not in VOICES:
            raise InvalidRequest("Unknown voice", code="ai_voice")
        row.voice = fields["voice"]
    if "call_account_id" in fields:
        account = session.get(CallAccount, fields["call_account_id"]) if fields["call_account_id"] else None
        if fields["call_account_id"] and (account is None or account.organization_id != ctx.organization_id or account.provider != "stringee"):
            raise InvalidRequest("Pick one of the spa's Stringee accounts", code="ai_call_account")
        row.call_account_id = account.id if account else None
    for name in ("caller_number", "staff_number"):
        if name in fields:
            digits = re.sub(r"[ .\-()]", "", fields[name] or "")
            if digits and not re.fullmatch(r"\+?\d{8,15}", digits):
                raise InvalidRequest("Not a phone number", code="invalid_phone")
            setattr(row, name, digits or None)
    row.updated_at = timeutil.now()
    session.commit()
    return out(session, ctx)


def test(session: Session, ctx: TenantContext) -> dict:
    """One short request, to see that the key works. Nothing of the spa is sent."""
    permissions.require(session, ctx, "ai.settings")
    from spa.ai import runner  # noqa: PLC0415
    from spa.core.llm.provider import LLMConfigurationError, LLMProviderError, LLMRateLimitError  # noqa: PLC0415

    row = session.get(AiSettings, ctx.organization_id)
    llm = _client(row) if row is not None and row.api_key and not runner.overridden() else runner.get_llm()
    if llm is None:
        raise InvalidRequest("No AI key yet", code="ai_no_key")
    if row is not None and row.used_on == timeutil.local_today("Asia/Ho_Chi_Minh") and row.used_count >= row.daily_limit:
        raise TooManyRequests("The limit of today is reached", code="ai_limit")
    try:
        llm.generate("Trả lời đúng một từ.", "Viết: được")
    except LLMConfigurationError:
        return {"ok": False, "problem": "key"}
    except LLMRateLimitError:
        return {"ok": False, "problem": "limit"}
    except LLMProviderError as exc:
        logger.warning("AI test failed: %s", exc)
        return {"ok": False, "problem": "network"}
    return {"ok": True, "problem": None}
