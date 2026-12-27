"""Security headers on every response, and log redaction (phone numbers, tokens never reach the logs)."""

from __future__ import annotations

import asyncio
import logging
import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from spa.config import settings
from spa.db import MAX_REQUESTS

# JSON from the API is never a page: nothing may load or frame it.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# Interactive docs (development only) load Swagger UI from a CDN: no CSP there.
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")
# The built web app when this server also serves it (development / demo only; Caddy does it in production).
SERVER_PATHS = (settings.API_PREFIX, "/iclock", "/health")
WEB_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
           "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
# Built files have their version in the name. The pages naming them are asked for again each time: a phone keeping an old
# page would show the old screens after an update, or nothing once the old files are gone.
ASSET_CACHE = "public, max-age=31536000, immutable"
HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeaders:
    """Adds the headers a response did not set itself (pages such as /f/ and the web-chat frame set their own
    Content-Security-Policy; that one is kept, and X-Frame-Options is then left out so frame-ancestors rules)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope.get("path", "")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}

                def add(name: str, value: str) -> None:
                    if name.encode() not in present:
                        headers.append((name.encode(), value.encode()))
                        present.add(name.encode())

                add("x-content-type-options", "nosniff")
                add("referrer-policy", "strict-origin-when-cross-origin")
                add("permissions-policy", "camera=(), microphone=(), geolocation=(), payment=()")
                if not path.startswith(DOCS_PATHS):
                    if b"content-security-policy" not in present:
                        add("x-frame-options", "DENY")
                    web = settings.ENVIRONMENT != "production" and not path.startswith(SERVER_PATHS)
                    add("content-security-policy", WEB_CSP if web else API_CSP)
                if not path.startswith(SERVER_PATHS):  # the web app when this server also serves it (Caddy does the same)
                    add("cache-control", ASSET_CACHE if path.startswith("/assets/") else "no-cache")
                if path.startswith(settings.API_PREFIX):
                    add("cache-control", "no-store")  # customer data must not sit in shared caches
                if settings.ENVIRONMENT == "production":
                    add("strict-transport-security", HSTS)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class InTurn:
    """At most MAX_REQUESTS requests run at once, the others wait (see spa.db.MAX_REQUESTS). Paths in ``free`` never use
    the database: a large file to a slow phone must not take a turn."""

    def __init__(self, app: ASGIApp, free: tuple[str, ...] = ()) -> None:
        self.app, self.free, self.turns = app, free, asyncio.Semaphore(MAX_REQUESTS)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (self.free and scope.get("path", "").startswith(self.free)):
            await self.app(scope, receive, send)
            return
        async with self.turns:
            await self.app(scope, receive, send)


# --------------------------------------------------------------------------- log redaction

_JWT = re.compile(r"eyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]{5,}")
_BEARER = re.compile(r"(?i)\b(bearer)\s+[\w.~+/=-]{8,}")
_SECRET_PARAM = re.compile(r"(?i)\b(access_token|token|password|api_key|secret|code)=([^&\s\"']+)")
_PHONE = re.compile(r"(?<![\w.])(\+?84|0)(\d{2})\d{4,5}(\d{2})(?![\w.])")


def redact(text: str) -> str:
    text = _JWT.sub("[token]", text)
    text = _BEARER.sub(r"\1 [token]", text)
    text = _SECRET_PARAM.sub(r"\1=[redacted]", text)
    return _PHONE.sub(lambda m: f"{m.group(1)}{m.group(2)}****{m.group(3)}", text)


_installed = False


def install_log_redaction() -> None:
    """Every log record, from any library, is redacted before a handler sees it."""
    global _installed
    if _installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:  # a malformed record: leave it to logging's own error handling
            return record
        cleaned = redact(message)
        if cleaned != message:
            record.msg, record.args = cleaned, None
        return record

    logging.setLogRecordFactory(factory)
    _installed = True


def production_problems() -> list[str]:
    """Settings that must not reach production (checked at start-up)."""
    problems = []
    for origin in settings.ALLOWED_ORIGINS:
        if origin == "*" or not origin.startswith("https://") or "localhost" in origin or "127.0.0.1" in origin:
            problems.append(f"ALLOWED_ORIGINS must list only the https:// address of the web app, not {origin!r}")
    if settings.PUBLIC_BASE_URL and not settings.PUBLIC_BASE_URL.startswith("https://"):
        problems.append("PUBLIC_BASE_URL must start with https://")
    if settings.MFA_ENFORCE is False:
        problems.append("MFA_ENFORCE=false: two-step login must stay required in production")
    if settings.SMS_PROVIDER == "console":
        problems.append("SMS_PROVIDER=console only writes sign-in codes to the log: configure a real SMS provider")
    if settings.DATABASE_URL.startswith("sqlite"):
        problems.append("DATABASE_URL is SQLite: use PostgreSQL in production (one encrypted, backed-up server)")
    return problems
