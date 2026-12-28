"""Customer 360 and leads (phase 12).

* One page per customer: contact details, lead stage, who looks after them, next call-back, everything that happened
  (bookings, chats, calls, payments, ratings, recall calls, notes) on one timeline, and the service records.
* Leads: stages new -> contacted -> consulting -> booked -> customer (or lost, with a reason). Making a booking and
  finishing a visit move the stage by themselves. Each open lead gets a temperature (nóng / ấm / lạnh) from plain rules
  with the reasons shown, so staff know whom to call first; no AI is needed for it.
* Service records are health data (Nghị định 13/2023): kept only with the customer's consent, encrypted in the database,
  read by clinical staff (owner, manager, doctors; technicians only for customers they served), written by the owner,
  doctors and technicians, editable by their author for EDIT_HOURS, then fixed: a correction is a new record.
* Who sees the customer list: permission "crm.view". Technicians open only customers they served, without the phone number.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import get_settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking, BookingRating, Branch, Call, Conversation, Customer, CustomerActivity, CustomerNote, Employee, Membership, Payment,
    RecallContact, RecordFile, ServiceRecord, Service, TreatmentPlan, User,
)
from spa.models.booking import ACTIVE_STATUSES
from spa.models.crm import LEAD_SOURCES, LEAD_STAGES, RECORD_CATEGORIES
from spa.models.customer_app import CustomerAppAccount
from spa.services import charts, permissions
from spa.tenancy import TenantContext

OPEN_STAGES = ("new", "contacted", "consulting", "booked")
EDIT_HOURS = 24
RECORD_FILE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"}
CATEGORY_OF_SERVICE = {"dental": "dental", "aesthetic": "aesthetic", "spa": "aesthetic", "massage": "therapy",
                       "therapy": "therapy", "medical": "other", "other": "other"}
STAGE_LABELS = {"new": "Mới", "contacted": "Đã liên hệ", "consulting": "Đang tư vấn", "booked": "Đã hẹn",
                "customer": "Đã thành khách", "lost": "Không thành"}
ACTIVITY_LABELS = {"note": "Ghi chú", "call": "Cuộc gọi", "message": "Nhắn tin", "visit": "Khách đến", "status": "Trạng thái",
                   "assign": "Người phụ trách", "tier": "Phân loại", "branch": "Chi nhánh", "merge": "Gộp hồ sơ", "quote": "Báo giá"}
HIDDEN_NOTE = "(ẩn: vai trò của bạn không xem được nội dung ghi chú)"
NOTE_LABELS = {"note": "Ghi chú", "call": "Gọi điện", "message": "Nhắn tin", "meeting": "Gặp trực tiếp"}


# --------------------------------------------------------------------------- access


def _names(session: Session, ids) -> dict[str, str]:
    ids = {i for i in ids if i}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}


def _served(session: Session, ctx: TenantContext, customer_id: str) -> bool:
    if not ctx.employee_id:
        return False
    return session.execute(select(Booking.id).where(
        Booking.customer_id == customer_id, Booking.employee_id == ctx.employee_id,
        Booking.status.notin_(("expired", "cancelled"))).limit(1)).first() is not None


def _open(session: Session, ctx: TenantContext, customer_id: str) -> tuple[Customer, bool]:
    """The customer and whether the user sees all of it (False: a technician who served them: no phone, no leads)."""
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id:
        raise NotFound("Customer not found", code="customer_not_found")
    from spa.services import customers  # noqa: PLC0415  (it imports the booking models this module feeds)

    if permissions.has(session, ctx, "crm.view") and session.execute(select(Customer.id).where(
            Customer.id == customer.id, customers.visible_condition(session, ctx))).first() is not None:
        return customer, True
    if permissions.has(session, ctx, "crm.charts") and _served(session, ctx, customer_id):
        return customer, False
    raise NotFound("Customer not found", code="customer_not_found")


def _contact(session: Session, ctx: TenantContext) -> bool:
    """Phone, email, birthday and notes: the same permission as the customer list (marketing has it off by default)."""
    from spa.services import permissions  # noqa: PLC0415

    return permissions.has(session, ctx, "customers.contact")


def _mask(phone: str) -> str:
    return phone[:3] + "****" + phone[-3:] if phone and len(phone) > 6 else "****"


def _health_consent(session: Session, customer: Customer) -> datetime | None:
    if customer.health_consent_at:
        return customer.health_consent_at
    return session.execute(select(CustomerAppAccount.health_consent_at).where(
        CustomerAppAccount.customer_id == customer.id)).scalar_one_or_none()


def _can_read_records(session: Session, ctx: TenantContext, customer_id: str) -> bool:
    return permissions.has(session, ctx, "crm.charts") and (
        permissions.has(session, ctx, "crm.view") or _served(session, ctx, customer_id))


def _hidden_categories(session: Session, ctx: TenantContext) -> set[str]:
    """Kinds of service records this account may not open (a spa manager: the dental ones)."""
    return {c for c in ("dental", "aesthetic", "therapy") if not permissions.has(session, ctx, f"records.{c}")}


def _can_edit_lead(session: Session, ctx: TenantContext) -> bool:
    return permissions.has(session, ctx, "crm.view") and permissions.has(session, ctx, "customers.status")


# --------------------------------------------------------------------------- lead temperature


def _signals(session: Session, organization_id: str, ids: list[str]) -> dict[str, dict]:
    out = {i: {} for i in ids}
    if not ids:
        return out
    now = timeutil.now()
    for cid, at in session.execute(select(Conversation.customer_id, func.max(Conversation.last_inbound_at)).where(
            Conversation.organization_id == organization_id, Conversation.customer_id.in_(ids))
            .group_by(Conversation.customer_id)).all():
        out[cid]["last_inbound"] = at
    for cid, at in session.execute(select(Call.customer_id, func.max(Call.started_at)).where(
            Call.organization_id == organization_id, Call.customer_id.in_(ids), Call.answered_at.is_not(None))
            .group_by(Call.customer_id)).all():
        out[cid]["last_call"] = at
    for cid, at in session.execute(select(Booking.customer_id, func.min(Booking.start_at)).where(
            Booking.organization_id == organization_id, Booking.customer_id.in_(ids),
            Booking.status.in_(ACTIVE_STATUSES), Booking.start_at >= now).group_by(Booking.customer_id)).all():
        out[cid]["next_booking"] = at
    for cid, n in session.execute(select(Booking.customer_id, func.count()).where(
            Booking.organization_id == organization_id, Booking.customer_id.in_(ids), Booking.status == "completed")
            .group_by(Booking.customer_id)).all():
        out[cid]["visits"] = n
    for cid, kind, total in session.execute(select(Payment.customer_id, Payment.kind, func.sum(Payment.amount_vnd)).where(
            Payment.organization_id == organization_id, Payment.customer_id.in_(ids), Payment.voided_at.is_(None))
            .group_by(Payment.customer_id, Payment.kind)).all():
        out[cid]["paid"] = out[cid].get("paid", 0) + (total if kind == "payment" else -total)
    return out


def _aware(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timeutil.now().tzinfo)


def _temperature(c: Customer, sig: dict, rules: dict | None = None) -> tuple[str | None, int, list[str], datetime]:
    """Hot, warm or cold, from the points of Cấu hình > Chăm sóc khách tự động (the built-in ones without them)."""
    from spa.services.care import SCORE_LEVELS, SCORE_SIGNALS  # noqa: PLC0415  (it imports the customer services)

    points = (rules or {}).get("points") or {k: v[1] for k, v in SCORE_SIGNALS.items()}
    levels = (rules or {}).get("levels") or SCORE_LEVELS
    now = timeutil.now()
    last_inbound, last_call = _aware(sig.get("last_inbound")), _aware(sig.get("last_call"))
    activity = max(x for x in (_aware(c.created_at), last_inbound, last_call, _aware(c.last_contacted_at)) if x)
    if c.lead_stage not in OPEN_STAGES:
        return None, 0, [], activity
    if c.do_not_contact:
        return "cold", 0, ["Khách yêu cầu không liên hệ"], activity
    score, why = 0, []

    def add(signal: str, text: str | None) -> None:
        nonlocal score
        score += points[signal]
        if text and points[signal]:
            why.append(text)

    if sig.get("next_booking"):
        add("next_booking", "Có lịch hẹn sắp tới")
    if last_inbound and now - last_inbound <= timedelta(days=2):
        add("inbound_2d", "Vừa nhắn tin trong 2 ngày qua")
    elif last_inbound and now - last_inbound <= timedelta(days=7):
        add("inbound_7d", "Nhắn tin trong tuần qua")
    if last_call and now - last_call <= timedelta(days=7):
        add("answered_call_7d", "Đã nghe máy trong tuần qua")
    contacted = _aware(c.last_contacted_at)
    if contacted and now - contacted <= timedelta(days=2):
        add("contact_2d", "Vừa trao đổi với nhân viên trong 2 ngày qua")
    if c.lead_stage == "consulting":
        add("consulting", "Đang được tư vấn")
    elif c.lead_stage == "contacted":
        add("contacted", None)
    if c.interest:
        add("has_interest", f"Quan tâm: {c.interest}")
    if c.source == "referral":
        add("referral", "Được người quen giới thiệu")
    if now - activity > timedelta(days=30):
        add("idle_30d", "Không có tương tác hơn 30 ngày")
    level = "hot" if score >= levels["hot"] else "warm" if score >= levels["warm"] else "cold"
    return level, score, why, activity


def _end_of_today() -> datetime:
    tz = get_settings().DEFAULT_TIMEZONE
    return datetime.combine(timeutil.local_today(tz) + timedelta(days=1), time(), tzinfo=timeutil.zone(tz))


def _score_rules(session: Session, ctx: TenantContext) -> dict:
    from spa.services.care import scoring  # noqa: PLC0415

    return scoring(session, ctx.organization_id)


def _row(c: Customer, sig: dict, names: dict, contact: bool, rules: dict | None = None) -> dict:
    level, score, why, activity = _temperature(c, sig, rules)
    follow = _aware(c.follow_up_at)
    return {
        "id": c.id, "full_name": c.full_name, "phone": c.phone if contact else _mask(c.phone),
        "email": c.email if contact else None,
        "source": c.source, "stage": c.lead_stage, "assigned_user_id": c.assigned_user_id,
        "assigned_name": names.get(c.assigned_user_id), "follow_up_at": c.follow_up_at,
        "follow_up_due": bool(follow and follow < _end_of_today() and c.lead_stage in OPEN_STAGES),
        "interest": c.interest, "lost_reason": c.lost_reason,
        "temperature": level, "score": score, "reasons": why, "last_activity_at": activity,
        "next_booking_at": sig.get("next_booking"), "visits": sig.get("visits", 0), "paid_vnd": sig.get("paid", 0),
        "marketing_consent": c.marketing_consent, "do_not_contact": c.do_not_contact, "created_at": c.created_at,
    }


# --------------------------------------------------------------------------- list and pipeline


def list_customers(session: Session, ctx: TenantContext, *, q: str | None = None, stage: str | None = None,
                   assigned: str | None = None, source: str | None = None, temperature: str | None = None,
                   follow_up: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    ctx = permissions.require(session, ctx, "crm.view")
    from spa.services import customers as customer_service  # noqa: PLC0415

    query = select(Customer).where(customer_service.visible_condition(session, ctx))
    if q and q.strip():
        term = q.strip()
        digits = "".join(ch for ch in term if ch.isdigit())
        conds = [Customer.full_name.ilike(f"%{term}%")]
        if _contact(session, ctx):  # what is masked must not be found letter by letter
            conds.append(Customer.email.ilike(f"%{term}%"))
        if len(digits) >= 3 and _contact(session, ctx):
            conds.append(Customer.phone.like(f"%{digits[-9:]}%"))
        query = query.where(or_(*conds))
    if stage == "open":
        query = query.where(Customer.lead_stage.in_(OPEN_STAGES))
    elif stage:
        if stage not in LEAD_STAGES:
            raise InvalidRequest("Unknown stage", code="lead_stage")
        query = query.where(Customer.lead_stage == stage)
    if assigned == "me":
        query = query.where(Customer.assigned_user_id == ctx.user_id)
    elif assigned == "none":
        query = query.where(Customer.assigned_user_id.is_(None))
    elif assigned:
        query = query.where(Customer.assigned_user_id == assigned)
    if source:
        query = query.where(Customer.source == source)
    if follow_up == "due":
        query = query.where(Customer.follow_up_at.is_not(None), Customer.follow_up_at < _end_of_today(),
                            Customer.lead_stage.in_(OPEN_STAGES))
        query = query.order_by(Customer.follow_up_at)
    else:
        query = query.order_by(Customer.created_at.desc())
    customers = list(session.execute(query.limit(5000)).scalars())
    signals = _signals(session, ctx.organization_id, [c.id for c in customers])
    names = _names(session, [c.assigned_user_id for c in customers])
    rules = _score_rules(session, ctx)
    contact = _contact(session, ctx)
    rows = [_row(c, signals[c.id], names, contact, rules) for c in customers]
    if temperature:
        rows = [r for r in rows if r["temperature"] == temperature]
        rows.sort(key=lambda r: -r["score"])
    return {"total": len(rows), "items": rows[offset:offset + max(1, limit)]}


def pipeline(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "crm.view")
    from spa.services import customers as customer_service  # noqa: PLC0415

    seen = customer_service.visible_condition(session, ctx)
    counts = dict(session.execute(select(Customer.lead_stage, func.count()).where(seen).group_by(Customer.lead_stage)).all())
    tomorrow = _end_of_today()
    due = select(func.count()).select_from(Customer).where(
        seen, Customer.lead_stage.in_(OPEN_STAGES),
        Customer.follow_up_at.is_not(None), Customer.follow_up_at < tomorrow)
    open_leads = list(session.execute(select(Customer).where(seen,
                                                             Customer.lead_stage.in_(OPEN_STAGES))).scalars())
    signals = _signals(session, ctx.organization_id, [c.id for c in open_leads])
    rules = _score_rules(session, ctx)
    temps = [_temperature(c, signals[c.id], rules)[0] for c in open_leads]
    week_ago = timeutil.now() - timedelta(days=7)
    return {
        "stages": {s: counts.get(s, 0) for s in LEAD_STAGES},
        "follow_up_due": session.execute(due).scalar(),
        "follow_up_due_mine": session.execute(due.where(Customer.assigned_user_id == ctx.user_id)).scalar(),
        "unassigned_open": sum(1 for c in open_leads if not c.assigned_user_id),
        "hot": temps.count("hot"), "warm": temps.count("warm"), "cold": temps.count("cold"),
        "new_this_week": session.execute(select(func.count()).select_from(Customer).where(
            seen, Customer.created_at >= week_ago)).scalar(),
        "scope": customer_service.scope_out(session, ctx),
    }


def assignees(session: Session, ctx: TenantContext) -> list[dict]:
    """People a lead can be given to: the roles that work leads."""
    ctx = permissions.require(session, ctx, "crm.view")
    workers = permissions.users_with(session, ctx.organization_id, "crm.view") & permissions.users_with(
        session, ctx.organization_id, "customers.status")
    rows = session.execute(select(User.id, User.full_name, Membership.role).join(Membership, Membership.user_id == User.id)
                           .where(Membership.organization_id == ctx.organization_id, Membership.status == "active",
                                  User.id.in_(workers), User.is_active.is_(True))
                           .order_by(User.full_name)).all()
    return [{"user_id": r[0], "full_name": r[1], "role": r[2]} for r in rows]


# --------------------------------------------------------------------------- one customer


def profile(session: Session, ctx: TenantContext, customer_id: str) -> dict:
    customer, full = _open(session, ctx, customer_id)
    sig = _signals(session, ctx.organization_id, [customer.id])[customer.id]
    contact = full and _contact(session, ctx)
    out = _row(customer, sig, _names(session, [customer.assigned_user_id]), contact, _score_rules(session, ctx))
    consent = _health_consent(session, customer)
    can_records = _can_read_records(session, ctx, customer.id)
    out.update({
        "gender": customer.gender, "date_of_birth": customer.date_of_birth if contact else None,
        "address": customer.address if contact else None,
        "notes": customer.notes if contact else None,
        "consent_updated_at": customer.consent_updated_at, "health_consent_at": consent,
        "has_app": session.execute(select(CustomerAppAccount.id).where(
            CustomerAppAccount.customer_id == customer.id)).first() is not None,
        "full_view": full,
        "can_edit_lead": full and _can_edit_lead(session, ctx),
        "can_take_consent": permissions.has(session, ctx, "crm.consent"),
        "can_read_records": can_records,
        "can_write_records": can_records and permissions.has(session, ctx, "crm.charts_add"),
        "records_count": session.execute(select(func.count()).select_from(ServiceRecord).where(
            ServiceRecord.customer_id == customer.id)).scalar(),
        "open_plans": session.execute(select(func.count()).select_from(TreatmentPlan).where(
            TreatmentPlan.customer_id == customer.id, TreatmentPlan.status.in_(("draft", "accepted")))).scalar(),
    })
    # Mã CTV (Excel nghiệp vụ kế toán KT-002).
    ctv = session.get(Employee, customer.collaborator_id) if customer.collaborator_id else None
    out.update({"collaborator_id": customer.collaborator_id, "collaborator_code": ctv.code if ctv else None,
                "collaborator_name": ctv.full_name if ctv else None,
                "can_set_collaborator": full and permissions.has(session, ctx, "customers.collaborator")})
    return out


def _note(session: Session, ctx: TenantContext | None, customer: Customer, kind: str, body: str) -> CustomerNote:
    note = CustomerNote(organization_id=customer.organization_id, customer_id=customer.id, kind=kind, body=body,
                        author_user_id=ctx.user_id if ctx else None)
    session.add(note)
    return note


def update_lead(session: Session, ctx: TenantContext, customer_id: str, **fields) -> dict:
    """Stage, owner, call-back time, interest, lost reason; and the consent to keep health data."""
    from spa.services import customers as customer_service  # noqa: PLC0415
    customer, full = _open(session, ctx, customer_id)
    consent = fields.pop("health_consent", None)
    if consent is not None:
        permissions.require(session, ctx, "crm.consent")
        if bool(consent) != bool(customer.health_consent_at):
            customer.health_consent_at = timeutil.now() if consent else None
            _note(session, ctx, customer, "note", "Khách đã ký đồng ý lưu thông tin sức khỏe" if consent
                  else "Khách rút lại đồng ý lưu thông tin sức khỏe: không ghi thêm hồ sơ dịch vụ")
    if fields:
        if not full or not _can_edit_lead(session, ctx):
            raise permissions.refuse("customers.status")
        if "assigned_user_id" in fields:
            uid = fields["assigned_user_id"]
            if uid and uid not in {a["user_id"] for a in assignees(session, ctx)}:
                raise InvalidRequest("This person cannot be given leads", code="lead_assignee")
            if uid != customer.assigned_user_id:
                if uid != ctx.user_id:  # the same rule as in the customer's record
                    permissions.require(session, ctx, "customers.assign")
                customer.assigned_user_id = uid
                name = _names(session, [uid]).get(uid) if uid else None
                _note(session, ctx, customer, "stage", f"Giao cho {name}" if name else "Bỏ người phụ trách")
        if "interest" in fields:
            customer.interest = (fields["interest"] or "").strip()[:200] or None
        if "follow_up_at" in fields:
            customer.follow_up_at = fields["follow_up_at"]
        stage = fields.get("stage")
        if stage and stage != customer.lead_stage:
            if stage not in LEAD_STAGES:
                raise InvalidRequest("Unknown stage", code="lead_stage")
            reason = (fields.get("lost_reason") or "").strip()
            if stage == "lost" and not reason:
                raise InvalidRequest("Say why the lead was lost", code="lost_reason_required")
            text = f"Chuyển giai đoạn: {STAGE_LABELS[customer.lead_stage]} → {STAGE_LABELS[stage]}"
            customer.lead_stage = stage
            customer.lost_reason = reason[:300] if stage == "lost" else None
            if stage in ("lost", "customer"):
                customer.follow_up_at = None
            _note(session, ctx, customer, "stage", text + (f" ({reason})" if stage == "lost" else ""))
    session.commit()
    if not customer_service.can_see(session, ctx, customer):  # given to a colleague: no longer this person's
        return {"id": customer.id, "full_name": customer.full_name, "handed_over": True}
    return profile(session, ctx, customer.id)


def add_note(session: Session, ctx: TenantContext, customer_id: str, *, kind: str, body: str,
             follow_up_at: datetime | None = None) -> dict:
    permissions.require(session, ctx, "customers.notes_add")
    customer, full = _open(session, ctx, customer_id)
    if kind not in NOTE_LABELS:
        raise InvalidRequest("Unknown kind of note", code="note_kind")
    body = (body or "").strip()
    if not body or len(body) > 4000:
        raise InvalidRequest("Write the note (up to 4000 characters)", code="note_body")
    _note(session, ctx, customer, kind, body)
    if kind != "note" and full:
        customer.last_contacted_at = timeutil.now()
        if customer.lead_stage == "new":
            customer.lead_stage = "contacted"
            _note(session, ctx, customer, "stage", "Chuyển giai đoạn: Mới → Đã liên hệ")
    if follow_up_at is not None and full and _can_edit_lead(session, ctx):
        customer.follow_up_at = follow_up_at
    session.commit()
    return profile(session, ctx, customer.id)


def on_booking_event(session: Session, booking: Booking, event_type: str) -> None:
    """Called by the booking engine: a booking makes a lead 'booked', a finished visit makes them a customer."""
    customer = session.get(Customer, booking.customer_id)
    if customer is None:
        return
    if event_type in ("created", "confirmed", "rescheduled") and booking.status in ("confirmed", "checked_in") \
            and customer.lead_stage in ("new", "contacted", "consulting", "lost"):
        customer.lead_stage, customer.lost_reason = "booked", None
    elif event_type == "completed" and customer.lead_stage != "customer":
        customer.lead_stage, customer.lost_reason, customer.follow_up_at = "customer", None, None


# --------------------------------------------------------------------------- timeline


def timeline(session: Session, ctx: TenantContext, customer_id: str, *, limit: int = 300) -> list[dict]:
    """Everything that happened with this customer, newest first."""
    customer, full = _open(session, ctx, customer_id)
    items: list[dict] = []
    services = {}
    staff = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.organization_id == ctx.organization_id)).all())

    def service(sid):
        if sid not in services:
            s = session.get(Service, sid)
            services[sid] = (s.name, CATEGORY_OF_SERVICE.get(s.category, "other")) if s else ("", "other")
        return services[sid]

    for b in session.execute(select(Booking).where(Booking.customer_id == customer.id,
                                                   Booking.status != "expired")).scalars():
        name, record_category = service(b.service_id)
        items.append({"at": b.start_at, "kind": "booking", "status": b.status, "id": b.id,
                      "title": name, "record_category": record_category, "detail": staff.get(b.employee_id),
                      "channel": b.channel, "amount_vnd": b.charged_vnd if b.charged_vnd is not None else b.price_vnd})
    if full:
        for c in session.execute(select(Conversation).where(Conversation.customer_id == customer.id)).scalars():
            items.append({"at": c.last_message_at or c.created_at, "kind": "chat", "id": c.id, "channel": c.channel,
                          "title": "Trò chuyện", "detail": c.handoff_reason, "status": c.status,
                          "count": c.message_seq})
        for call in session.execute(select(Call).where(Call.customer_id == customer.id)).scalars():
            items.append({"at": call.started_at or call.created_at, "kind": "call", "id": call.id,
                          "title": "Cuộc gọi đến" if call.direction == "inbound" else "Gọi cho khách",
                          "detail": staff.get(call.employee_id), "status": call.outcome,
                          "seconds": call.talk_seconds, "score_pct": call.score_pct})
        for p in session.execute(select(Payment).where(Payment.customer_id == customer.id)).scalars():
            items.append({"at": p.received_at, "kind": "payment", "id": p.id, "status": "voided" if p.voided_at else p.kind,
                          "title": "Hoàn tiền" if p.kind == "refund" else "Thanh toán", "detail": p.receipt_no,
                          "amount_vnd": p.amount_vnd})
        for r in session.execute(select(RecallContact).where(RecallContact.customer_id == customer.id)).scalars():
            items.append({"at": r.created_at, "kind": "recall", "id": r.id, "title": "Nhắc tái khám",
                          "detail": r.note, "status": r.result})
        for plan in session.execute(select(TreatmentPlan).where(TreatmentPlan.customer_id == customer.id)).scalars():
            items.append({"at": plan.created_at, "kind": "plan", "id": plan.id, "title": plan.title,
                          "detail": staff.get(plan.doctor_employee_id), "status": plan.status})
    for rating in session.execute(select(BookingRating).join(Booking, Booking.id == BookingRating.booking_id).where(
            Booking.customer_id == customer.id, BookingRating.rated_at.is_not(None))).scalars():
        items.append({"at": rating.rated_at, "kind": "rating", "id": rating.id, "title": f"Khách chấm {rating.rating}/5",
                      "detail": rating.comment, "status": staff.get(rating.employee_id)})
    notes = list(session.execute(select(CustomerNote).where(CustomerNote.customer_id == customer.id)).scalars())
    names = _names(session, [n.author_user_id for n in notes])
    contact = full and _contact(session, ctx)
    for n in notes:
        if not full and n.kind == "stage":
            continue
        items.append({"at": n.created_at, "kind": "note", "note_kind": n.kind, "id": n.id,
                      "title": NOTE_LABELS.get(n.kind, "Cập nhật"),
                      # Others' notes may hold contact details (as in customers.activities); one's own stay readable.
                      "detail": n.body if contact or n.kind == "stage" or n.author_user_id == ctx.user_id else HIDDEN_NOTE, "by": names.get(n.author_user_id)})
    if full:  # care history: results of care tasks, forms from a sign-up page, who the customer was given to
        for a in session.execute(select(CustomerActivity).where(CustomerActivity.customer_id == customer.id)).scalars():
            items.append({"at": a.created_at, "kind": "note", "note_kind": a.kind, "id": a.id,
                          "title": ACTIVITY_LABELS.get(a.kind, "Cập nhật"), "by": a.actor_name,
                          "detail": a.body if contact or a.kind not in ("note", "call", "message", "visit")
                          else HIDDEN_NOTE})
    if _can_read_records(session, ctx, customer.id):
        for rec in session.execute(select(ServiceRecord).where(
                ServiceRecord.customer_id == customer.id,
                ServiceRecord.category.notin_(_hidden_categories(session, ctx)))).scalars():
            items.append({"at": datetime.combine(rec.record_day, time(12), tzinfo=timeutil.zone(get_settings().DEFAULT_TIMEZONE)),
                          "kind": "record", "id": rec.id, "title": rec.title, "detail": staff.get(rec.employee_id)})
    items.sort(key=lambda i: _aware(i["at"]) or timeutil.now(), reverse=True)
    return items[:limit]


# --------------------------------------------------------------------------- service records


def _record_out(session: Session, ctx: TenantContext, r: ServiceRecord, staff: dict, names: dict) -> dict:
    files = list(session.execute(select(RecordFile).where(RecordFile.record_id == r.id)
                                 .order_by(RecordFile.created_at)).scalars())
    editable = r.author_user_id == ctx.user_id and timeutil.now() - _aware(r.created_at) < timedelta(hours=EDIT_HOURS)
    return {
        "id": r.id, "booking_id": r.booking_id, "category": r.category, "record_day": r.record_day, "title": r.title,
        "findings": r.findings, "treatment": r.treatment, "advice": r.advice, "chart": charts.load(r.chart),
        "employee_id": r.employee_id, "employee_name": staff.get(r.employee_id),
        "author_name": names.get(r.author_user_id), "created_at": r.created_at, "updated_at": r.updated_at,
        "editable": editable,
        "files": [{"id": f.id, "name": f.name, "content_type": f.content_type, "size_bytes": f.size_bytes}
                  for f in files],
    }


def list_records(session: Session, ctx: TenantContext, customer_id: str) -> list[dict]:
    customer, _ = _open(session, ctx, customer_id)
    if not _can_read_records(session, ctx, customer.id):
        raise permissions.refuse("crm.charts")
    rows = list(session.execute(select(ServiceRecord).where(
        ServiceRecord.customer_id == customer.id, ServiceRecord.category.notin_(_hidden_categories(session, ctx)))
                                .order_by(ServiceRecord.record_day.desc(), ServiceRecord.created_at.desc())).scalars())
    staff = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.organization_id == ctx.organization_id)).all())
    names = _names(session, [r.author_user_id for r in rows])
    return [_record_out(session, ctx, r, staff, names) for r in rows]


def customer_charts(session: Session, ctx: TenantContext, customer_id: str) -> dict:
    """Tooth chart, pain trend, skin trend and all photos of one customer, from their service records."""
    records = list_records(session, ctx, customer_id)
    return charts.summary(list(reversed(records)))


def _clean(text: str | None, limit: int = 8000) -> str | None:
    text = (text or "").strip()
    if len(text) > limit:
        raise InvalidRequest("Text too long", code="record_too_long")
    return text or None


def create_record(session: Session, ctx: TenantContext, customer_id: str, *, title: str, record_day: date | None = None,
                  booking_id: str | None = None, category: str | None = None, findings: str | None = None,
                  treatment: str | None = None, advice: str | None = None, chart: dict | None = None) -> dict:
    customer, _ = _open(session, ctx, customer_id)
    if not permissions.has(session, ctx, "crm.charts_add") or not _can_read_records(session, ctx, customer.id):
        raise Forbidden("Only doctors, technicians and the owner write service records", code="records_forbidden")
    if not _health_consent(session, customer):
        raise Conflict("The customer has not agreed to keep health information", code="health_consent_required")
    title = (title or "").strip()
    if not title or len(title) > 200:
        raise InvalidRequest("A title of up to 200 characters is needed", code="record_title")
    booking = None
    if booking_id:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.customer_id != customer.id:
            raise NotFound("Booking not found", code="booking_not_found")
    if category is None:
        service = session.get(Service, booking.service_id) if booking else None
        category = CATEGORY_OF_SERVICE.get(service.category if service else "other", "other")
    if category not in RECORD_CATEGORIES:
        raise InvalidRequest("Unknown category", code="record_category")
    stored_chart = charts.clean(category, chart)
    branch_id = booking.branch_id if booking else (ctx.branch_id or session.execute(
        select(Branch.id).where(Branch.organization_id == ctx.organization_id, ctx.only(Branch.id)).order_by(Branch.created_at)).scalars().first())
    record = ServiceRecord(
        organization_id=ctx.organization_id, branch_id=branch_id, customer_id=customer.id,
        booking_id=booking.id if booking else None, category=category,
        record_day=record_day or (booking.start_at.date() if booking else timeutil.local_today(get_settings().DEFAULT_TIMEZONE)),
        title=title, findings=_clean(findings), treatment=_clean(treatment), advice=_clean(advice), chart=stored_chart,
        employee_id=booking.employee_id if booking else ctx.employee_id, author_user_id=ctx.user_id)
    session.add(record)
    session.commit()
    return _record_out(session, ctx, record, dict(session.execute(select(Employee.id, Employee.full_name)).all()),
                       _names(session, [ctx.user_id]))


def _record(session: Session, ctx: TenantContext, record_id: str) -> ServiceRecord:
    record = session.get(ServiceRecord, record_id)
    if record is None or record.organization_id != ctx.organization_id or \
            not _can_read_records(session, ctx, record.customer_id):
        raise NotFound("Record not found", code="record_not_found")
    return record


def update_record(session: Session, ctx: TenantContext, record_id: str, **fields) -> dict:
    record = _record(session, ctx, record_id)
    if record.author_user_id != ctx.user_id or \
            timeutil.now() - _aware(record.created_at) >= timedelta(hours=EDIT_HOURS):
        raise Forbidden(f"A record can be changed by its author within {EDIT_HOURS} hours; add a new one instead",
                        code="record_locked")
    if "title" in fields:
        title = (fields["title"] or "").strip()
        if not title or len(title) > 200:
            raise InvalidRequest("A title of up to 200 characters is needed", code="record_title")
        record.title = title
    for key in ("findings", "treatment", "advice"):
        if key in fields:
            setattr(record, key, _clean(fields[key]))
    if "chart" in fields:
        record.chart = charts.clean(record.category, fields["chart"])
    record.updated_at = timeutil.now()
    session.commit()
    return _record_out(session, ctx, record, dict(session.execute(select(Employee.id, Employee.full_name)).all()),
                       _names(session, [record.author_user_id]))


def _file_path(organization_id: str, file_id: str) -> Path:
    return Path(get_settings().DRIVE_DIR) / organization_id / f"rec-{file_id}"


def add_record_file(session: Session, ctx: TenantContext, record_id: str, *, name: str, data: bytes) -> dict:
    record = _record(session, ctx, record_id)
    if not permissions.has(session, ctx, "crm.charts_add"):
        raise permissions.refuse("crm.charts_add")
    if record.author_user_id != ctx.user_id or \
            timeutil.now() - _aware(record.created_at) >= timedelta(hours=EDIT_HOURS):
        raise Forbidden(f"Files are added by the record's author within {EDIT_HOURS} hours", code="record_locked")
    name = "".join(ch for ch in (name or "") if ch not in '\\/:*?"<>|' and ord(ch) >= 32).strip().strip(".")[:200]
    content_type = mimetypes.guess_type(name)[0] or ""
    if name.lower().endswith(".heic"):
        content_type = "image/heic"
    if not name or content_type not in RECORD_FILE_TYPES:
        raise InvalidRequest("Photos (JPG, PNG, WEBP, HEIC) or PDF only", code="record_file_type")
    limit = get_settings().DRIVE_MAX_FILE_MB * 1024 * 1024
    if not data or len(data) > limit:
        raise InvalidRequest("File empty or too large", code="file_too_large", details={"max_mb": limit // 1048576})
    f = RecordFile(organization_id=ctx.organization_id, record_id=record.id, name=name, content_type=content_type,
                   size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), uploaded_by_user_id=ctx.user_id)
    session.add(f)
    session.flush()
    path = _file_path(ctx.organization_id, f.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    session.commit()
    return {"id": f.id, "name": f.name, "content_type": f.content_type, "size_bytes": f.size_bytes}


def file_customer_id(session: Session, f: RecordFile) -> str:
    return session.get(ServiceRecord, f.record_id).customer_id


def record_file(session: Session, ctx: TenantContext, file_id: str) -> tuple[Path, RecordFile]:
    f = session.get(RecordFile, file_id)
    if f is None or f.organization_id != ctx.organization_id:
        raise NotFound("File not found", code="file_not_found")
    _record(session, ctx, f.record_id)
    path = _file_path(f.organization_id, f.id)
    if not path.is_file():
        raise NotFound("The file is missing on the server", code="file_missing")
    return path, f


# --------------------------------------------------------------------------- where customers come from


def source_report(session: Session, ctx: TenantContext, *, start_day: date, end_day: date) -> dict:
    """Per source: new customers in the period, how many booked, came, were lost, and what they paid so far."""
    permissions.require(session, ctx, "crm.view")
    ctx = permissions.require(session, ctx, "sources.view")
    if end_day < start_day or (end_day - start_day).days > 366:
        raise InvalidRequest("Pick up to one year", code="report_range")
    tz = timeutil.zone(get_settings().DEFAULT_TIMEZONE)
    start = datetime.combine(start_day, time(), tzinfo=tz)
    end = datetime.combine(end_day + timedelta(days=1), time(), tzinfo=tz)
    from spa.services import customers as customer_service  # noqa: PLC0415

    new = list(session.execute(select(Customer).where(customer_service.counted_condition(session, ctx),
                                                      Customer.created_at >= start, Customer.created_at < end)).scalars())
    ids = [c.id for c in new]
    booked = set(session.execute(select(Booking.customer_id).where(
        Booking.customer_id.in_(ids), Booking.status.in_(("confirmed", "checked_in", "completed", "no_show")))).scalars()) \
        if ids else set()
    came = set(session.execute(select(Booking.customer_id).where(
        Booking.customer_id.in_(ids), Booking.status == "completed")).scalars()) if ids else set()
    paid: dict[str, int] = {}
    if ids:
        for cid, kind, total in session.execute(select(Payment.customer_id, Payment.kind, func.sum(Payment.amount_vnd)).where(
                Payment.customer_id.in_(ids), Payment.voided_at.is_(None)).group_by(Payment.customer_id, Payment.kind)).all():
            paid[cid] = paid.get(cid, 0) + (total if kind == "payment" else -total)
    rows = {}
    for c in new:
        r = rows.setdefault(c.source, {"source": c.source, "new": 0, "booked": 0, "came": 0, "lost": 0, "open": 0,
                                       "revenue_vnd": 0})
        r["new"] += 1
        r["booked"] += c.id in booked
        r["came"] += c.id in came
        r["lost"] += c.lead_stage == "lost"
        r["open"] += c.lead_stage in OPEN_STAGES
        r["revenue_vnd"] += paid.get(c.id, 0)
    out = sorted(rows.values(), key=lambda r: (-r["revenue_vnd"], -r["new"]))
    for r in out:
        r["booked_pct"] = round(100 * r["booked"] / r["new"]) if r["new"] else 0
        r["came_pct"] = round(100 * r["came"] / r["new"]) if r["new"] else 0
        r["revenue_per_new_vnd"] = r["revenue_vnd"] // r["new"] if r["new"] else 0
    reasons: dict[str, int] = {}
    for c in new:
        if c.lead_stage == "lost" and c.lost_reason:
            reasons[c.lost_reason] = reasons.get(c.lost_reason, 0) + 1
    totals = {k: sum(r[k] for r in out) for k in ("new", "booked", "came", "lost", "open", "revenue_vnd")}
    totals["booked_pct"] = round(100 * totals["booked"] / totals["new"]) if totals["new"] else 0
    totals["came_pct"] = round(100 * totals["came"] / totals["new"]) if totals["new"] else 0
    return {"start_day": start_day, "end_day": end_day, "sources": out, "totals": totals,
            "lost_reasons": sorted(({"reason": k, "count": v} for k, v in reasons.items()), key=lambda x: -x["count"])[:10],
            "known_sources": list(LEAD_SOURCES)}


def temperatures(session: Session, ctx: TenantContext, people: list[Customer]) -> dict[str, dict]:
    """customer id -> {level, score, why}: the same hot / warm / cold as the lead board."""
    signals = _signals(session, ctx.organization_id, [c.id for c in people])
    rules = _score_rules(session, ctx)
    out = {}
    for c in people:
        level, score, why, _ = _temperature(c, signals[c.id], rules)
        out[c.id] = {"level": level, "score": score, "why": why, "next_booking": signals[c.id].get("next_booking"),
                     "visits": signals[c.id].get("visits", 0)}
    return out
