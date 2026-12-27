"""Web chat widget: per-widget settings and a small abuse limit on new conversations.

The widget is embedded on the spa's website by a loader script that opens our own
page in an iframe, so the conversation token never reaches the host page and the
host page's CSS cannot break the chat. ``allowed_origins`` restricts which websites
may embed the iframe (Content-Security-Policy ``frame-ancestors``).
"""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque

from spa.config import settings
from spa.errors import InvalidRequest, TooManyRequests
from spa.models import Branch, ChannelAccount, Organization
from spa.services.channels import account_config

DEFAULT_COLOR = "#4f46e5"
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
# Scheme, host and optional port only: the values go into a response header.
_ORIGIN = re.compile(r"^https?://(localhost|[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+)(:\d{1,5})?$")
_URL = re.compile(r"^https?://[^\s<>\"']+$")
MAX_ORIGINS = 20


def _invalid(message: str) -> InvalidRequest:
    return InvalidRequest(message, code="widget_config_invalid")


def normalize_widget_config(raw: dict | None) -> dict:
    """Validate the ``widget`` part of a web chat account's config (raises widget_config_invalid)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise _invalid("widget must be an object")
    out: dict = {}
    for key, limit in (("title", 60), ("greeting", 500)):
        value = raw.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise _invalid(f"{key} must be text of at most {limit} characters")
        if value.strip():
            out[key] = value.strip()
    color = raw.get("color")
    if color:
        if not isinstance(color, str) or not _COLOR.match(color):
            raise _invalid("color must look like #1a2b3c")
        out["color"] = color.lower()
    privacy_url = raw.get("privacy_url")
    if privacy_url:
        if not isinstance(privacy_url, str) or len(privacy_url) > 300 or not _URL.match(privacy_url.strip()):
            raise _invalid("privacy_url must be an http(s) link")
        out["privacy_url"] = privacy_url.strip()
    origins = raw.get("allowed_origins") or []
    if not isinstance(origins, list) or len(origins) > MAX_ORIGINS:
        raise _invalid(f"allowed_origins must be a list of at most {MAX_ORIGINS} websites")
    cleaned: list[str] = []
    for origin in origins:
        value = origin.strip().lower().rstrip("/") if isinstance(origin, str) else ""
        if not _ORIGIN.match(value):
            raise _invalid(f"Not a website address: {origin!r} (use e.g. https://spa.vn)", )
        if value not in cleaned:
            cleaned.append(value)
    if cleaned:
        out["allowed_origins"] = cleaned
    return out


def widget_settings(account: ChannelAccount) -> dict:
    return normalize_widget_config(account_config(account).get("widget"))


def public_config(session, account: ChannelAccount, lang: str = "vi") -> dict:
    """What the widget shows. The header always says when the replies come from an AI."""
    widget = widget_settings(account)
    branch = session.get(Branch, account.branch_id)
    organization = session.get(Organization, account.organization_id)
    business = organization.name if organization else ""
    if lang == "en" and account.ai_enabled:
        greeting = (f"Hello! I am the AI assistant of {business}. Write your question here and our staff will reply when a "
                    "person is needed.")
    elif lang == "en":
        greeting = f"Hello! Leave a message and the staff of {business} will reply as soon as possible."
    elif account.ai_enabled:
        greeting = (f"Xin chào! Em là trợ lý ảo (AI) của {business}. Em có thể tư vấn dịch vụ, báo giá và đặt lịch "
                    "giúp anh/chị. Cần gặp nhân viên, anh/chị cứ nhắn nhé.")
    else:
        greeting = f"Xin chào! Anh/chị để lại tin nhắn, nhân viên {business} sẽ trả lời sớm nhất."
    return {
        "title": widget.get("title") or business,
        "branch_name": branch.name if branch else "",
        "greeting": (widget.get("greeting") if lang == "vi" else None) or greeting,
        "color": widget.get("color") or DEFAULT_COLOR,
        "privacy_url": widget.get("privacy_url"),
        "ai_enabled": account.ai_enabled,
    }


def frame_ancestors(account: ChannelAccount) -> str:
    origins = widget_settings(account).get("allowed_origins")
    return " ".join(origins) if origins else "*"


# --------------------------------------------------------------------------- abuse limit

_starts: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()
_WINDOW_SECONDS = 600


def check_start_rate(client_key: str) -> None:
    """At most WEBCHAT_MAX_STARTS_PER_10_MIN new conversations per client address.

    Kept in this process's memory: enough against a script opening thousands of
    empty conversations from one machine; use a shared store when running several
    API processes.
    """
    now = time.monotonic()
    with _lock:
        history = _starts[client_key]
        while history and now - history[0] > _WINDOW_SECONDS:
            history.popleft()
        if len(history) >= settings.WEBCHAT_MAX_STARTS_PER_10_MIN:
            raise TooManyRequests("Too many new conversations, please wait a moment")
        history.append(now)
        if len(_starts) > 10_000:
            for key in [k for k, v in _starts.items() if not v or now - v[-1] > _WINDOW_SECONDS]:
                del _starts[key]


def reset_start_limits() -> None:
    with _lock:
        _starts.clear()
