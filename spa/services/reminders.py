"""Booking reminders over Zalo ZNS: one day and two hours before a confirmed booking.

Reminders are transactional messages about a booking the customer made, so
they do not need marketing consent; customers marked ``do_not_contact`` still
get none. Each (booking, kind) is queued at most once (outbox idempotency key),
skipped ones included, so a job that runs every few minutes never double-sends.

ZNS templates are approved by Zalo per spa. Configure them on the ZNS channel
account, mapping each template parameter to a booking field:

    {"templates": {"day_before": {"template_id": "123456",
                                  "params": {"ten_khach": "customer_name", "thoi_gian": "booking_time",
                                             "dich_vu": "service_name", "chi_nhanh": "branch_name",
                                             "ma_lich": "booking_code"}},
                   "two_hours": {...}}}
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.models import Booking, Branch, ChannelAccount, Customer, OutboundMessage, Service
from spa.services.channels import account_config

REMINDERS = {"day_before": timedelta(hours=24), "two_hours": timedelta(hours=2)}


def zns_phone(phone: str) -> str:
    """0901234567 -> 84901234567 (ZNS expects the international form without '+')."""
    return "84" + phone[1:] if phone.startswith("0") else phone.lstrip("+")


def _customer_time(booking: Booking, customer: Customer, local: datetime) -> str:
    """The visit in the customer's own time zone when it differs from the branch's, always naming the zone."""
    zone = customer.timezone
    theirs = booking.start_at.astimezone(timeutil.zone(zone)) if zone else local
    if theirs.utcoffset() == local.utcoffset():
        return local.strftime("%H:%M %d/%m/%Y")
    return f"{theirs:%H:%M %d/%m/%Y} ({zone.split('/')[-1].replace('_', ' ')})"


def booking_fields(booking: Booking, customer: Customer, service: Service, branch: Branch) -> dict[str, str]:
    local = booking.start_at.astimezone(timeutil.zone(branch.timezone))
    return {
        "customer_name": customer.full_name,
        "service_name": service.name,
        "booking_time": local.strftime("%H:%M %d/%m/%Y"),
        "booking_date": local.strftime("%d/%m/%Y"),
        "booking_hour": local.strftime("%H:%M"),
        "customer_time": _customer_time(booking, customer, local),
        "branch_name": branch.name,
        "branch_address": branch.address or "",
        "booking_code": booking.id[:8].upper(),
    }


def _zns_account(session: Session, organization_id: str, branch_id: str) -> ChannelAccount | None:
    accounts = session.execute(
        select(ChannelAccount).where(ChannelAccount.organization_id == organization_id,
                                     ChannelAccount.channel == "zns", ChannelAccount.is_active.is_(True))
        .order_by(ChannelAccount.created_at)
    ).scalars().all()
    for account in accounts:
        if account.branch_id == branch_id:
            return account
    return accounts[0] if accounts else None


def reminder_key(booking: Booking, kind: str) -> str:
    """One reminder per booking, kind and start time: moving a booking makes the reminder due again."""
    return f"reminder:{booking.id}:{kind}:{int(booking.start_at.timestamp())}"


def reminder_is_current(booking: Booking | None, idempotency_key: str | None) -> bool:
    """False when the booking was cancelled or moved after the reminder was queued."""
    if booking is None or booking.status != "confirmed" or not idempotency_key:
        return False
    kind = idempotency_key.split(":")[2] if idempotency_key.count(":") >= 3 else ""
    return idempotency_key == reminder_key(booking, kind)


def _due(session: Session, kind: str, offset: timedelta, now: datetime) -> list[Booking]:
    query = select(Booking).where(
        Booking.status == "confirmed",
        Booking.start_at > now,
        Booking.start_at <= now + offset,
    )
    # Only if the booking already existed when the reminder was due.
    rows = [b for b in session.execute(query).scalars().all() if b.created_at <= b.start_at - offset]
    if kind == "day_before":
        # When the job was down, send only the closer reminder.
        rows = [b for b in rows if b.start_at - now > REMINDERS["two_hours"]]
    return rows


def enqueue_reminders(session: Session, now: datetime | None = None, organization_id: str | None = None) -> dict[str, int]:
    from spa.services import automation  # noqa: PLC0415

    now = now or timeutil.now()
    counts = {"queued": 0, "skipped": 0}
    for kind, offset in REMINDERS.items():
        for booking in _due(session, kind, offset, now):
            if organization_id not in (None, booking.organization_id) or \
                    not automation.enabled(session, booking.organization_id, "booking_reminders"):
                continue
            key = reminder_key(booking, kind)
            if session.execute(select(OutboundMessage.id).where(
                OutboundMessage.organization_id == booking.organization_id, OutboundMessage.idempotency_key == key,
            )).first():
                continue
            customer = session.get(Customer, booking.customer_id)
            account = _zns_account(session, booking.organization_id, booking.branch_id)
            template = (account_config(account).get("templates", {}).get(kind) if account else None) or {}
            skip_reason = None
            if customer.do_not_contact:
                skip_reason = "do_not_contact"
            elif account is None or not template.get("template_id"):
                skip_reason = "zns_not_configured"
            payload: dict = {"kind": kind}
            if skip_reason is None:
                fields = booking_fields(booking, customer, session.get(Service, booking.service_id),
                                        session.get(Branch, booking.branch_id))
                payload = {
                    "template_id": str(template["template_id"]),
                    "template_data": {param: fields.get(source, "") for param, source in
                                      (template.get("params") or {}).items()},
                }
            if account is None:
                # The outbox row needs an account; with none configured there is nothing to record against.
                counts["skipped"] += 1
                continue
            session.add(OutboundMessage(
                organization_id=booking.organization_id, channel_account_id=account.id, channel="zns",
                recipient=zns_phone(customer.phone), kind=f"reminder_{kind}",
                payload_json=json.dumps(payload, ensure_ascii=False), booking_id=booking.id, idempotency_key=key,
                status="skipped" if skip_reason else "pending", last_error=skip_reason, next_attempt_at=now,
            ))
            session.commit()
            counts["skipped" if skip_reason else "queued"] += 1
    return counts
