"""Sending an SMS (the customers' app sign-in codes).

Providers differ (eSMS, SpeedSMS, Viettel, VNPT...): ``http`` posts a small JSON body that most accept or that a
thin adapter can translate; change ``_send_http`` to your provider's format. In development with no provider the
message goes to the log and ``send`` reports it was not really sent, so the app can show the code for testing.
"""

from __future__ import annotations

import logging

import httpx

from spa.config import settings
from spa.errors import DomainError

log = logging.getLogger(__name__)


class SmsUnavailable(DomainError):
    status_code = 503


def configured() -> bool:
    return settings.SMS_PROVIDER == "http" and bool(settings.SMS_API_URL)


def send(phone: str, text: str) -> bool:
    """Send ``text`` to ``phone``. True: handed to the provider. False: development, written to the log only."""
    if configured():
        _send_http(phone, text)
        return True
    if settings.ENVIRONMENT == "production":
        raise SmsUnavailable("SMS is not configured", code="sms_not_configured")
    log.warning("SMS not configured (development): message to %s not sent", phone[:3] + "****" + phone[-2:])
    return False


def _send_http(phone: str, text: str) -> None:
    try:
        response = httpx.post(settings.SMS_API_URL, timeout=10, headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"},
                              json={"to": phone, "text": text, "brandname": settings.SMS_BRANDNAME})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        log.error("SMS provider error: %s", type(exc).__name__)
        raise SmsUnavailable("Could not send the SMS, try again in a minute", code="sms_failed") from exc
