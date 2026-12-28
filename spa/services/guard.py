"""Keeping customer data from walking out of the door.

A browser cannot forbid a screenshot, so the screens give away as little as possible and say whose they are:

* lists show masked phone numbers (``hide``); ``reveal_phone`` gives one number at a time, writes down who asked, and
  stops an account that asks for far more than a working hour needs;
* every download says why (``reason``) and is written down;
* the web app draws the person's name over the page, locks itself when nobody is there, and does not let the customer
  screens be selected and copied (``page_rules``; the owner sets all of it in Cấu hình > Truy cập dữ liệu).
"""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import unquote

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest, NotFound, TooManyRequests
from spa.models import Customer, DataAccessLog
from spa.services import permissions, security
from spa.services.customers import mask_phone, visible_ids
from spa.tenancy import TenantContext

PHONES = ("phone", "customer_phone")
USES = {"view": "Xem số", "call": "Bấm gọi", "copy": "Sao chép số"}
REASON_HEADER = "X-Export-Reason"


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}" if domain else "***"


def hide(session: Session, ctx: TenantContext, payload, *, strangers: bool = False):
    """Masks the contact details of every customer in a list about to be sent (nested rows too). A number without a
    customer behind it, such as an unknown caller, stays, as nobody could ask for it
    later; ``strangers`` masks those too, for a list whose rows are opened one by one (calls)."""
    if security.rules(session, ctx.organization_id).hide_phones:
        _mask(payload, strangers)
    return payload


def _mask(value, strangers: bool) -> None:
    if isinstance(value, dict):
        if strangers or value.get("customer_id", value.get("id")):
            for key in PHONES:
                if isinstance(value.get(key), str) and "*" not in value[key]:
                    value[key] = mask_phone(value[key])
            if "contact_hidden" in value:  # a customer's row: the rest is on their own page
                value["notes"] = value["date_of_birth"] = value["address"] = None
            if isinstance(value.get("email"), str) and "phone" in value and "*" not in value["email"]:
                value["email"] = mask_email(value["email"])
        value = value.values()
    elif not isinstance(value, list | tuple):
        return
    for item in value:
        _mask(item, strangers)


def reveal_phone(session: Session, ctx: TenantContext, customer_id: str, *, use: str = "view", ip: str | None = None) -> dict:
    """One customer's number, for whoever may see it. Asking is what gets logged, whatever is done with it after."""
    ctx = permissions.require(session, ctx, "customers.contact")
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or not visible_ids(session, ctx, [customer_id]):
        raise NotFound("Customer not found", code="customer_not_found")
    limit = security.rules(session, ctx.organization_id).max_customers_per_hour * 2
    if ctx.role != "owner":
        asked = set(session.execute(select(func.distinct(DataAccessLog.entity_id)).where(
            DataAccessLog.user_id == ctx.user_id, DataAccessLog.organization_id == ctx.organization_id, DataAccessLog.action == "phone",
            DataAccessLog.created_at > timeutil.now() - timedelta(hours=1))).scalars())
        if customer_id not in asked and len(asked) >= limit:
            raise TooManyRequests("Too many phone numbers in one hour", code="phone_limit", details={"limit": limit})
    security.record(session, ctx, "phone", customer_id, label=USES.get(use, USES["view"]), ip=ip)
    return {"phone": customer.phone}


def reason(header: str | None) -> str:
    """Why the file is taken out, as typed by the person (percent-encoded: a header holds no Vietnamese)."""
    text = " ".join(unquote(header or "").split())[:200]
    if len(text) < 5:
        raise InvalidRequest("Say what the file is for", code="export_reason_required")
    return text


def log_export(session: Session, ctx: TenantContext, label: str, why: str, *, rows: int | None = None, ip: str | None = None) -> None:
    security.record(session, ctx, "export", label=f"{label}. Lý do: {why}", rows=rows, ip=ip)


def page_rules(session: Session, ctx: TenantContext) -> dict:
    """What the web app has to do on its side."""
    rules = security.rules(session, ctx.organization_id)
    return {"watermark": rules.watermark, "block_copy": rules.block_copy and ctx.role != "owner", "lock_minutes": rules.lock_minutes}
