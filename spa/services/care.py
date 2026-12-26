"""Automatic care of customers (contract 4.3, 5.1, 5.3): new customers are given to someone by rules, everyone gets
tasks with a due time, late ones raise an alert and then go to the managers, and closing a task makes the next one.

Nothing here contacts a customer: it tells staff what to do. Whether a customer may be called for marketing is
checked when a task is made and when it is closed (``can_market``), so someone who asked to be left alone is never
put on a list again (contract 5.5).

``run`` is called by the background jobs every pass. Each task has a ``dedupe_key``, each alert a timestamp on the
task, so running it again changes nothing.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    AssignmentRule,
    Booking,
    Branch,
    CareSetting,
    CareTask,
    Customer,
    Membership,
    Organization,
    Service,
    TreatmentPlan,
    User,
)
from spa.models.care import ASSIGN_METHODS, TASK_KINDS, TASK_RESULTS
from spa.models.crm import LEAD_SOURCES
from spa.services import customers as customer_records
from spa.services import dashboard, notifications, permissions
from spa.services.textsearch import fold
from spa.tenancy import TenantContext, works_in

logger = logging.getLogger("spa.care")

WORKERS = ("owner", "manager", "receptionist", "telesale", "doctor", "marketing")
ASSIGNABLE = ("telesale", "receptionist", "manager", "marketing", "owner")
OPEN_LEADS = ("new", "contacted", "follow_up")
KIND_LABELS = {"first_contact": "Liên hệ lần đầu", "call_back": "Gọi lại", "consult": "Nhắc tư vấn",
               "confirm_booking": "Nhắc xác nhận lịch hẹn", "no_reply": "Khách chưa phản hồi", "after_visit": "Hỏi thăm sau dịch vụ",
               "at_risk": "Khách có nguy cơ bị bỏ sót", "other": "Việc khác"}
RESULT_LABELS = {"reached": "Đã nói chuyện", "no_answer": "Không nghe máy", "wrong_number": "Sai số",
                 "refused": "Từ chối dịch vụ", "stop": "Yêu cầu ngừng liên hệ tiếp thị", "booked": "Đã đặt lịch", "other": "Khác"}
# These contact the customer about something they bought or booked, not to sell: allowed without marketing consent,
# never for someone who asked not to be contacted at all.
SERVICE_KINDS = ("confirm_booking", "after_visit")
MAX_PER_PASS = 200

NUMBERS = {"first_contact_minutes": (5, 10080), "escalate_after_minutes": (5, 10080), "retry_hours": (1, 168),
           "max_attempts": (1, 10), "no_reply_days": (1, 60), "after_visit_days": (1, 60), "at_risk_days": (1, 365)}
SWITCHES = ("auto_assign", "auto_tasks", "alerts", "reassign")

# --------------------------------------------------------------------------- settings and score


SCORE_SIGNALS = {
    "next_booking": ("Có lịch hẹn sắp tới", 40), "inbound_2d": ("Nhắn tin trong 2 ngày qua", 35),
    "inbound_7d": ("Nhắn tin trong tuần qua", 20), "answered_call_7d": ("Nghe máy trong tuần qua", 15),
    "contact_2d": ("Trao đổi với nhân viên trong 2 ngày qua", 15), "consulting": ("Đang được tư vấn", 15),
    "contacted": ("Đã liên hệ", 5), "has_interest": ("Có nhu cầu cụ thể", 10), "referral": ("Người quen giới thiệu", 10),
    "idle_30d": ("Không có tương tác hơn 30 ngày", -20),
}
SCORE_LEVELS = {"hot": 50, "warm": 25}


def scoring(session: Session, organization_id: str) -> dict:
    """Points per signal and where hot and warm start: the spa's own once saved, else the built-in ones."""
    row = session.get(CareSetting, organization_id)
    saved = json.loads(row.scoring_json) if row and row.scoring_json else {}
    return {"points": {k: saved.get("points", {}).get(k, v[1]) for k, v in SCORE_SIGNALS.items()},
            "levels": {k: saved.get("levels", {}).get(k, v) for k, v in SCORE_LEVELS.items()}}


def get_settings(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "care.settings_view")
    row = session.get(CareSetting, ctx.organization_id) or CareSetting(organization_id=ctx.organization_id)
    current = scoring(session, ctx.organization_id)
    approver = session.get(User, row.scoring_approved_by_user_id) if row.scoring_approved_by_user_id else None
    defaults = {c.name: c.default.arg for c in CareSetting.__table__.columns if c.default is not None}
    return {
        **{k: bool(getattr(row, k)) if getattr(row, k) is not None else defaults[k] for k in SWITCHES},
        **{k: getattr(row, k) if getattr(row, k) is not None else defaults[k] for k in NUMBERS},
        "started_at": row.started_at,
        "scoring": {"signals": [{"key": k, "label": v[0], "points": current["points"][k], "default": v[1]}
                                for k, v in SCORE_SIGNALS.items()], "levels": current["levels"],
                    "approved_at": row.scoring_approved_at, "approved_by": approver.full_name if approver else None},
    }


def _settings_row(session: Session, organization_id: str) -> CareSetting:
    row = session.get(CareSetting, organization_id)
    if row is None:
        row = CareSetting(organization_id=organization_id)
        session.add(row)
        session.flush()
    return row


def update_settings(session: Session, ctx: TenantContext, *, scoring: dict | None = None, **fields) -> dict:
    """Owner only: these are the spa's own rules. Saving the points approves them."""
    ctx = permissions.require(session, ctx, "care.configure")
    row = _settings_row(session, ctx.organization_id)
    for key, value in fields.items():
        if key in SWITCHES:
            setattr(row, key, bool(value))
        elif key in NUMBERS:
            low, high = NUMBERS[key]
            if not isinstance(value, int) or not low <= value <= high:
                raise InvalidRequest(f"{key} must be {low} to {high}", code="care_setting_range",
                                     details={"field": key, "min": low, "max": high})
            setattr(row, key, value)
        else:
            raise InvalidRequest(f"Unknown setting {key}", code="care_setting_unknown")
    if row.started_at is None and any(getattr(row, k) for k in ("auto_assign", "auto_tasks", "alerts")):
        row.started_at = timeutil.now()
    if scoring is not None:
        points, levels = scoring.get("points") or {}, scoring.get("levels") or {}
        if set(points) - set(SCORE_SIGNALS) or any(not isinstance(v, int) or not -100 <= v <= 100 for v in points.values()):
            raise InvalidRequest("Points are -100 to 100", code="scoring_points")
        merged = {**SCORE_LEVELS, **levels}
        if set(levels) - set(SCORE_LEVELS) or not 0 < merged["warm"] < merged["hot"] <= 300:
            raise InvalidRequest("Hot starts above warm", code="scoring_levels")
        row.scoring_json = json.dumps({"points": points, "levels": merged})
        row.scoring_approved_by_user_id, row.scoring_approved_at = ctx.user_id, timeutil.now()
    session.commit()
    return get_settings(session, ctx)


# --------------------------------------------------------------------------- assignment rules


def _rule_out(rule: AssignmentRule, users: dict[str, str]) -> dict:
    ids = json.loads(rule.user_ids)
    return {"id": rule.id, "name": rule.name, "priority": rule.priority, "branch_id": rule.branch_id, "source": rule.source,
            "interest_words": rule.interest_words, "method": rule.method, "is_active": rule.is_active, "user_ids": ids,
            "users": [{"user_id": i, "full_name": users[i]} for i in ids if i in users],
            "missing_users": sum(i not in users for i in ids)}


def _workers(session: Session, organization_id: str, branch_id: str | None = None) -> dict[str, str]:
    query = (select(User.id, User.full_name).join(Membership, Membership.user_id == User.id)
             .where(Membership.organization_id == organization_id, Membership.status == "active",
                    Membership.role.in_(ASSIGNABLE), User.is_active.is_(True)).order_by(User.full_name))
    if branch_id:
        query = query.where(works_in(branch_id))
    return dict(session.execute(query).all())


def list_rules(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "care.settings_view")
    users = _workers(session, ctx.organization_id)
    rows = session.execute(select(AssignmentRule).where(AssignmentRule.organization_id == ctx.organization_id)
                           .order_by(AssignmentRule.priority, AssignmentRule.created_at)).scalars()
    return {"rules": [_rule_out(r, users) for r in rows],
            "people": [{"user_id": k, "full_name": v} for k, v in users.items()]}


def save_rule(session: Session, ctx: TenantContext, rule_id: str | None, **fields) -> dict:
    ctx = permissions.require(session, ctx, "care.configure")
    if rule_id is None:
        rule = AssignmentRule(organization_id=ctx.organization_id, name="", user_ids="[]", position=0)
        session.add(rule)
    else:
        rule = session.get(AssignmentRule, rule_id)
        if rule is None or rule.organization_id != ctx.organization_id:
            raise NotFound("Rule not found", code="rule_not_found")
    with session.no_autoflush:
        if "name" in fields:
            rule.name = (fields["name"] or "").strip()[:200]
        if not rule.name:
            raise InvalidRequest("The rule needs a name", code="name_required")
        if "source" in fields and fields["source"] and fields["source"] not in LEAD_SOURCES:
            raise InvalidRequest("Unknown source", code="invalid_source")
        if "method" in fields and fields["method"] not in ASSIGN_METHODS:
            raise InvalidRequest("Unknown method", code="rule_method")
        if fields.get("branch_id"):
            branch = session.get(Branch, fields["branch_id"])
            if branch is None or branch.organization_id != ctx.organization_id:
                raise NotFound("Branch not found")
        if "user_ids" in fields:
            ids = list(dict.fromkeys(fields["user_ids"] or []))
            if not ids or set(ids) - set(_workers(session, ctx.organization_id)):
                raise InvalidRequest("Pick at least one person who works leads", code="rule_users")
            rule.user_ids, rule.position = json.dumps(ids), 0
        if rule.user_ids == "[]":
            raise InvalidRequest("Pick at least one person who works leads", code="rule_users")
        for key in ("priority", "branch_id", "source", "method", "is_active"):
            if key in fields:
                setattr(rule, key, fields[key] if fields[key] != "" else None)
        if "interest_words" in fields:
            rule.interest_words = ", ".join(w.strip() for w in (fields["interest_words"] or "").split(",") if w.strip())[:500] or None
    session.commit()
    return _rule_out(rule, _workers(session, ctx.organization_id))


def delete_rule(session: Session, ctx: TenantContext, rule_id: str) -> None:
    ctx = permissions.require(session, ctx, "care.configure")
    rule = session.get(AssignmentRule, rule_id)
    if rule is None or rule.organization_id != ctx.organization_id:
        raise NotFound("Rule not found", code="rule_not_found")
    session.delete(rule)
    session.commit()


def _matches(rule: AssignmentRule, customer: Customer) -> bool:
    if rule.branch_id and rule.branch_id != customer.branch_id:
        return False
    if rule.source and rule.source != customer.source:
        return False
    if rule.interest_words:
        interest = fold(customer.interest or "")
        return any(fold(w.strip()) in interest for w in rule.interest_words.split(",") if w.strip())
    return True


def _pick(session: Session, rule: AssignmentRule, branch_id: str | None, skip: str | None = None) -> str | None:
    """The next person of a rule who still works here: in turn, or the one with the fewest open customers."""
    here = _workers(session, rule.organization_id, branch_id)
    ids = [i for i in json.loads(rule.user_ids) if i in here and i != skip]
    if not ids:
        return None
    if rule.method == "least_loaded":
        load = dict(session.execute(select(Customer.assigned_user_id, func.count()).where(
            Customer.assigned_user_id.in_(ids), Customer.deleted_at.is_(None), Customer.lead_status.in_(OPEN_LEADS))
            .group_by(Customer.assigned_user_id)).all())
        return min(ids, key=lambda i: (load.get(i, 0), ids.index(i)))
    chosen = ids[rule.position % len(ids)]
    rule.position = (rule.position + 1) % 1_000_000
    return chosen


def _rules(session: Session, organization_id: str) -> list[AssignmentRule]:
    return list(session.execute(select(AssignmentRule).where(
        AssignmentRule.organization_id == organization_id, AssignmentRule.is_active.is_(True))
        .order_by(AssignmentRule.priority, AssignmentRule.created_at)).scalars())


def _system(organization_id: str) -> TenantContext:
    return TenantContext(user_id="system", organization_id=organization_id, role="manager")


def _assign_new(session: Session, organization_id: str, settings: CareSetting) -> int:
    rules = _rules(session, organization_id)
    if not rules:
        return 0
    ctx = _system(organization_id)
    waiting = session.execute(select(Customer).where(
        Customer.organization_id == organization_id, Customer.deleted_at.is_(None), Customer.assigned_user_id.is_(None),
        Customer.lead_status.in_(OPEN_LEADS), Customer.created_at >= settings.started_at)
        .order_by(Customer.created_at).limit(MAX_PER_PASS)).scalars().all()
    count = 0
    for customer in waiting:
        for rule in rules:
            user_id = _pick(session, rule, customer.branch_id) if _matches(rule, customer) else None
            if user_id is None:
                continue
            name = session.get(User, user_id).full_name
            customer.assigned_user_id = user_id
            customer_records.add_activity(session, ctx, customer, "assign", f"Hệ thống giao cho {name} (quy tắc: {rule.name})")
            notifications.send(session, organization_id, {user_id}, "lead_assigned", f"Khách mới: {customer.full_name}",
                               f"Nguồn {customer.source}" + (f" · {customer.interest}" if customer.interest else ""),
                               link=f"crm/{customer.id}")
            session.flush()
            count += 1
            break
    return count


# --------------------------------------------------------------------------- tasks


def can_market(customer: Customer) -> bool:
    return not customer.do_not_contact and customer.deleted_at is None


def _allowed(customer: Customer, kind: str) -> bool:
    if customer.do_not_contact or customer.deleted_at is not None:
        return False
    # Answering a person who asked for advice is not marketing; calling again later is only with their consent or
    # while their request is still open.
    return kind in SERVICE_KINDS or customer.marketing_consent or customer.lead_status in OPEN_LEADS


def _add(session: Session, customer: Customer, kind: str, title: str, due_at: datetime, *, key: str | None = None,
         user_id: str | None = None, booking_id: str | None = None, attempt: int = 1, created_by: str | None = None,
         branch_id: str | None = None) -> CareTask | None:
    if not _allowed(customer, kind):
        return None
    if key and session.execute(select(CareTask.id).where(CareTask.organization_id == customer.organization_id,
                                                         CareTask.dedupe_key == key)).first():
        return None
    task = CareTask(organization_id=customer.organization_id, branch_id=branch_id or customer.branch_id, customer_id=customer.id,
                    booking_id=booking_id, assigned_user_id=user_id or customer.assigned_user_id, kind=kind, title=title[:300],
                    due_at=due_at, attempt=attempt, dedupe_key=key, created_by_user_id=created_by)
    session.add(task)
    session.flush()
    return task


def _day_at(day, tz: str, hour: int = 9) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=timeutil.zone(tz)).astimezone(timeutil.zone("UTC"))


def _branch_tz(session: Session, organization_id: str) -> dict:
    zones = defaultdict(lambda: "Asia/Ho_Chi_Minh")
    zones.update(dict(session.execute(select(Branch.id, Branch.timezone).where(
        Branch.organization_id == organization_id)).all()))
    return zones


def _make_tasks(session: Session, organization_id: str, settings: CareSetting) -> int:
    now, since = timeutil.now(), settings.started_at
    zones = _branch_tz(session, organization_id)
    made = 0
    people = list(session.execute(select(Customer).where(
        Customer.organization_id == organization_id, Customer.deleted_at.is_(None), Customer.do_not_contact.is_(False),
        Customer.lead_status.in_(OPEN_LEADS))).scalars())
    has_open = set(session.execute(select(CareTask.customer_id).where(
        CareTask.organization_id == organization_id, CareTask.status == "open")).scalars())

    def add(customer, *args, **kwargs) -> None:
        nonlocal made
        if _add(session, customer, *args, **kwargs) is not None:
            has_open.add(customer.id)
            made += 1

    new = [c for c in people if c.lead_status == "new" and c.created_at >= since and c.last_contacted_at is None]
    reached = dashboard.first_contacts(session, [c.id for c in new])
    for c in new:
        if c.id not in reached:
            add(c, "first_contact", f"Gọi khách mới {c.full_name}" + (f": {c.interest}" if c.interest else ""),
                c.created_at + timedelta(minutes=settings.first_contact_minutes), key=f"first:{c.id}")
    for c in people:
        # The call-back day set on the customer page.
        due = c.follow_up_at or (_day_at(c.next_follow_up_on, zones[c.branch_id]) if c.next_follow_up_on else None)
        if due is not None and due >= since - timedelta(days=1) and c.id not in has_open:
            add(c, "call_back", f"Gọi lại {c.full_name}" + (f": {c.interest}" if c.interest else ""), due,
                key=f"follow:{c.id}:{due:%Y%m%d%H%M}")

    # A quote sent and no answer: remind the person who made it. The call-back on the day the quote ends is weeks away
    # and does not count as somebody looking after it now.
    soon = set(session.execute(select(CareTask.customer_id).where(
        CareTask.organization_id == organization_id, CareTask.status == "open", CareTask.due_at <= now + timedelta(days=1))).scalars())
    cutoff = now - timedelta(days=settings.no_reply_days)
    for plan in session.execute(select(TreatmentPlan).where(
            TreatmentPlan.organization_id == organization_id, TreatmentPlan.status == "draft", TreatmentPlan.sent_at.is_not(None),
            TreatmentPlan.sent_at >= since, TreatmentPlan.sent_at <= cutoff)).scalars():
        customer = session.get(Customer, plan.customer_id)
        if customer.id not in soon:
            add(customer, "no_reply", f"{customer.full_name} chưa trả lời báo giá «{plan.title}»", now, branch_id=plan.branch_id,
                key=f"quote:{plan.id}:{plan.version}", user_id=customer.assigned_user_id or plan.sent_by_user_id)
    # Contacted, then silence: nobody has a task for them and nothing happened for days.
    quiet = now - timedelta(days=settings.at_risk_days)
    for c in people:
        last = max(x for x in (c.created_at, c.last_activity_at, c.last_contacted_at) if x)
        if c.id not in has_open and quiet - timedelta(days=90) <= last <= quiet and last >= since - timedelta(days=90):
            add(c, "at_risk", f"{c.full_name}: {settings.at_risk_days} ngày chưa ai liên hệ lại", now, key=f"risk:{c.id}:{last:%Y%m%d}")

    # Tomorrow's bookings not confirmed by the customer yet are confirmed by phone; done visits get a follow-up call.
    for b in session.execute(select(Booking).where(
            Booking.organization_id == organization_id, Booking.status == "confirmed", Booking.created_at >= since,
            Booking.start_at > now, Booking.start_at <= now + timedelta(hours=24),
            Booking.created_at <= now - timedelta(hours=12))).scalars():
        customer = session.get(Customer, b.customer_id)
        at = b.start_at.astimezone(timeutil.zone(zones[b.branch_id]))
        add(customer, "confirm_booking", f"Nhắc {customer.full_name} xác nhận lịch {at:%H:%M %d/%m}",
            max(now, b.start_at - timedelta(hours=3)), key=f"confirm:{b.id}:{b.start_at:%Y%m%d%H%M}", booking_id=b.id,
            branch_id=b.branch_id)
    after = now - timedelta(days=settings.after_visit_days)
    for b, service in session.execute(select(Booking, Service.name).join(Service, Service.id == Booking.service_id).where(
            Booking.organization_id == organization_id, Booking.status == "completed", Booking.start_at >= since,
            Booking.start_at <= after)).all():
        customer = session.get(Customer, b.customer_id)
        day = b.start_at.astimezone(timeutil.zone(zones[b.branch_id])).date()
        add(customer, "after_visit", f"Hỏi thăm {customer.full_name} sau {service}", now, branch_id=b.branch_id,
            key=f"after:{b.customer_id}:{day:%Y%m%d}", booking_id=b.id)
    return made


def _close_answered(session: Session, organization_id: str) -> None:
    """A task whose reason is gone is closed by itself: the new customer was contacted from another screen, the booking
    was cancelled, the customer asked not to be contacted."""
    tasks = list(session.execute(select(CareTask).where(CareTask.organization_id == organization_id,
                                                        CareTask.status == "open")).scalars())
    if not tasks:
        return
    people = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_({t.customer_id for t in tasks}))).scalars()}
    firsts = dashboard.first_contacts(session, [t.customer_id for t in tasks if t.kind == "first_contact"])
    now = timeutil.now()
    waiting = set(session.execute(select(TreatmentPlan.id).where(TreatmentPlan.organization_id == organization_id,
                                                                 TreatmentPlan.status == "draft")).scalars())
    for t in tasks:
        customer = people[t.customer_id]
        why = None
        if not can_market(customer):
            why = "Khách yêu cầu không liên hệ" if customer.do_not_contact else "Hồ sơ khách đã ẩn hoặc gộp"
        elif t.kind == "first_contact" and (t.customer_id in firsts or customer.lead_status != "new"):
            t.status, t.result, t.done_at = "done", "reached", firsts.get(t.customer_id, now)
            t.result_note = "Đã liên hệ ở màn hình khác"
            t.done_by_user_id = customer.assigned_user_id
            continue
        elif t.booking_id and t.kind == "confirm_booking":
            booking = session.get(Booking, t.booking_id)
            if booking.status != "confirmed" or booking.start_at < now:
                why = "Lịch hẹn đã đổi trạng thái"
        elif t.kind == "no_reply" and (t.dedupe_key or "").startswith("quote:") and t.dedupe_key.split(":")[1] not in waiting:
            why = "Khách đã trả lời báo giá"
        elif t.kind in ("call_back", "no_reply", "at_risk", "consult") and customer.lead_status in ("booked", "customer"):
            why = "Khách đã đặt lịch"
        if why:
            t.status, t.done_at, t.result_note = "cancelled", now, why


def _alert_late(session: Session, organization_id: str, settings: CareSetting) -> tuple[int, int]:
    """A late task: tell its owner once; still open after the limit: tell the managers, and give it to the next person
    of the rule when the spa wants that."""
    now = timeutil.now()
    late = list(session.execute(select(CareTask).where(
        CareTask.organization_id == organization_id, CareTask.status == "open", CareTask.due_at < now,
        CareTask.escalated_at.is_(None)).order_by(CareTask.due_at).limit(MAX_PER_PASS)).scalars())
    alerted = escalated = 0
    for t in late:
        if t.alerted_at is None:
            t.alerted_at = now
            notifications.send(session, organization_id, {t.assigned_user_id}, "care_due", f"Quá hạn: {t.title}",
                               KIND_LABELS[t.kind], link="care")
            alerted += 1
        if now - max(t.due_at, settings.started_at) < timedelta(minutes=settings.escalate_after_minutes):
            continue
        t.escalated_at = now
        escalated += 1
        body = f"{KIND_LABELS[t.kind]} · " + (
            f"đang giao {session.get(User, t.assigned_user_id).full_name}" if t.assigned_user_id else "chưa giao cho ai")
        if settings.reassign:
            customer = session.get(Customer, t.customer_id)
            rule = next((r for r in _rules(session, organization_id) if _matches(r, customer)), None)
            other = _pick(session, rule, t.branch_id, skip=t.assigned_user_id) if rule else None
            if other:
                name = session.get(User, other).full_name
                if customer.lead_status in OPEN_LEADS:
                    customer.assigned_user_id = other
                t.assigned_user_id = other
                customer_records.add_activity(session, _system(organization_id), customer, "assign",
                                              f"Chuyển cho {name} vì nhiệm vụ «{t.title}» quá hạn")
                notifications.send(session, organization_id, {other}, "lead_assigned", f"Chuyển cho bạn: {t.title}",
                                   "Người trước để quá hạn", link="care")
                body += f", đã chuyển cho {name}"
        managers = notifications.role_users(session, organization_id, ("manager",), t.branch_id) \
            or notifications.role_users(session, organization_id, ("owner",))
        notifications.send(session, organization_id, managers, "care_escalated", f"Chăm sóc quá hạn lâu: {t.title}", body,
                           link="care?view=late")
    return alerted, escalated


def run(session: Session) -> dict:
    """One pass for every spa that switched something on."""
    totals = {"assigned": 0, "tasks": 0, "alerted": 0, "escalated": 0}
    rows = session.execute(select(CareSetting).join(Organization, Organization.id == CareSetting.organization_id).where(
        Organization.status == "active", CareSetting.started_at.is_not(None))).scalars().all()
    for settings in rows:
        org = settings.organization_id
        try:
            if settings.auto_assign:
                totals["assigned"] += _assign_new(session, org, settings)
            _close_answered(session, org)
            if settings.auto_tasks:
                totals["tasks"] += _make_tasks(session, org, settings)
            if settings.alerts:
                alerted, escalated = _alert_late(session, org, settings)
                totals["alerted"] += alerted
                totals["escalated"] += escalated
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("care pass failed for one organization")
    return totals


# --------------------------------------------------------------------------- staff side


def _query(session: Session, ctx: TenantContext):
    query = select(CareTask).where(CareTask.organization_id == ctx.organization_id)
    reach = permissions.people(session, ctx, "care")
    if not reach.everyone:
        return query.where(CareTask.assigned_user_id.in_(permissions.users_of(session, ctx, reach)))
    if reach.branch_ids is not None:
        query = query.where(or_(CareTask.branch_id.in_(reach.branch_ids), CareTask.branch_id.is_(None),
                                CareTask.assigned_user_id == ctx.user_id))
    return query


def _out(session: Session, ctx: TenantContext, tasks: list[CareTask]) -> list[dict]:
    people = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_({t.customer_id for t in tasks}))).scalars()} if tasks else {}
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(
        {u for t in tasks for u in (t.assigned_user_id, t.done_by_user_id) if u}))).all()) if tasks else {}
    now = timeutil.now()
    contact = permissions.has(session, ctx, "customers.contact")
    return [{
        "id": t.id, "kind": t.kind, "kind_label": KIND_LABELS[t.kind], "title": t.title, "due_at": t.due_at, "status": t.status,
        "late": t.status == "open" and t.due_at < now, "escalated": t.escalated_at is not None, "attempt": t.attempt,
        "customer_id": t.customer_id, "customer_name": people[t.customer_id].full_name,
        "customer_phone": people[t.customer_id].phone if contact else customer_records.mask_phone(people[t.customer_id].phone),
        "interest": people[t.customer_id].interest, "lead_status": people[t.customer_id].lead_status,
        "do_not_contact": people[t.customer_id].do_not_contact, "booking_id": t.booking_id, "branch_id": t.branch_id,
        "assigned_user_id": t.assigned_user_id, "assigned_name": names.get(t.assigned_user_id), "automatic": t.created_by_user_id is None,
        "result": t.result, "result_label": RESULT_LABELS.get(t.result), "result_note": t.result_note, "done_at": t.done_at,
        "done_by": names.get(t.done_by_user_id),
    } for t in tasks]


def tasks(session: Session, ctx: TenantContext, *, view: str = "open", mine: bool = False, customer_id: str | None = None) -> dict:
    """``open`` (late ones first), ``late``, ``today``, ``done`` (last 30 days). Counts are of all open ones."""
    ctx = permissions.require(session, ctx, "care.view")
    base = _query(session, ctx)
    if mine:
        base = base.where(CareTask.assigned_user_id == ctx.user_id)
    if customer_id:
        base = base.where(CareTask.customer_id == customer_id)
    now = timeutil.now()
    open_tasks = list(session.execute(base.where(CareTask.status == "open").order_by(CareTask.due_at).limit(1000)).scalars())
    tomorrow = _day_at(timeutil.local_today("Asia/Ho_Chi_Minh") + timedelta(days=1), "Asia/Ho_Chi_Minh", 0)
    counts = {"open": len(open_tasks), "late": sum(t.due_at < now for t in open_tasks),
              "today": sum(t.due_at < tomorrow for t in open_tasks)}
    if view == "late":
        rows = [t for t in open_tasks if t.due_at < now]
    elif view == "today":
        rows = [t for t in open_tasks if t.due_at < tomorrow]
    elif view == "done":
        rows = list(session.execute(base.where(CareTask.status == "done", CareTask.done_at >= now - timedelta(days=30))
                                    .order_by(CareTask.done_at.desc()).limit(300)).scalars())
    else:
        rows = open_tasks
    settings = session.get(CareSetting, ctx.organization_id)
    return {"counts": counts, "tasks": _out(session, ctx, rows[:300]), "own_only": not permissions.people(session, ctx, "care").everyone,
            "automatic": bool(settings and settings.auto_tasks)}


def _load(session: Session, ctx: TenantContext, task_id: str) -> CareTask:
    task = session.get(CareTask, task_id)
    if task is None or task.organization_id != ctx.organization_id or (
            session.execute(_query(session, ctx).with_only_columns(CareTask.id).where(CareTask.id == task_id)).first() is None):
        raise NotFound("Task not found", code="care_task_not_found")
    if task.branch_id and task.assigned_user_id != ctx.user_id:
        ctx.check_branch(task.branch_id)
    return task


def create_task(session: Session, ctx: TenantContext, *, customer_id: str, kind: str, title: str, due_at: datetime,
                assigned_user_id: str | None = None) -> dict:
    ctx = permissions.require(session, ctx, "care.add")
    customer = customer_records.get_visible_customer(session, ctx, customer_id)
    if kind not in TASK_KINDS:
        raise InvalidRequest("Unknown kind of task", code="care_task_kind")
    title = (title or "").strip()
    if not title:
        raise InvalidRequest("Say what has to be done", code="care_task_title")
    if not _allowed(customer, kind):
        raise Conflict("This customer asked not to be contacted, or has not agreed to marketing", code="contact_not_allowed")
    user_id = assigned_user_id or customer.assigned_user_id or ctx.user_id
    if user_id != ctx.user_id and user_id not in _workers(session, ctx.organization_id) | {customer.assigned_user_id: ""}:
        raise InvalidRequest("This person cannot be given tasks", code="care_task_user")
    task = _add(session, customer, kind, title, due_at, user_id=user_id, created_by=ctx.user_id,
                branch_id=customer.branch_id or ctx.branch_id)
    if user_id != ctx.user_id:
        notifications.send(session, ctx.organization_id, {user_id}, "lead_assigned", f"Việc mới: {title}", customer.full_name,
                           link="care")
    session.commit()
    return _out(session, ctx, [task])[0]


def finish_task(session: Session, ctx: TenantContext, task_id: str, *, result: str, note: str | None = None,
                next_at: datetime | None = None) -> dict:
    """What came of it. Writes the care history, moves the customer on, and makes the next task: another try when
    nobody answered, or the call-back the customer asked for."""
    ctx = permissions.require(session, ctx, "care.work")
    task = _load(session, ctx, task_id)
    if task.status != "open":
        raise Conflict("This task is already closed", code="care_task_closed")
    if result not in TASK_RESULTS:
        raise InvalidRequest("Unknown result", code="care_task_result")
    now = timeutil.now()
    if next_at is not None and next_at <= now:
        raise InvalidRequest("The next contact is in the past", code="care_next_past")
    note = (note or "").strip()[:1000] or None
    customer = session.get(Customer, task.customer_id)
    settings = session.get(CareSetting, ctx.organization_id)
    task.status, task.result, task.result_note = "done", result, note
    task.done_at, task.done_by_user_id = now, ctx.user_id
    customer_records.add_activity(session, ctx, customer, "call", f"{task.title}: {RESULT_LABELS[result]}" + (f". {note}" if note else ""))
    if result not in ("no_answer", "wrong_number"):
        customer.last_contacted_at = now
        customer_records.move_lead_status(session, ctx, customer, "contacted", only_from=("new",), why="đã liên hệ")
    following = None
    if result == "stop":
        customer.do_not_contact, customer.marketing_consent, customer.consent_updated_at = True, False, now
        customer.next_follow_up_on = customer.follow_up_at = None
        customer_records.add_activity(session, ctx, customer, "note", "Khách yêu cầu ngừng liên hệ tiếp thị: hệ thống không tạo "
                                      "nhiệm vụ, không gửi tin và không cho gọi tiếp thị nữa")
    elif result == "refused":
        customer.lost_reason = (note or "Từ chối dịch vụ")[:300]
        customer.next_follow_up_on = customer.follow_up_at = None
        customer_records.move_lead_status(session, ctx, customer, "declined", only_from=OPEN_LEADS, why="khách từ chối")
    elif next_at is not None:
        customer.follow_up_at = next_at
        customer_records.move_lead_status(session, ctx, customer, "follow_up", only_from=("new", "contacted"), why="hẹn gọi lại")
        following = _add(session, customer, "call_back", f"Gọi lại {customer.full_name}", next_at,
                         key=f"follow:{customer.id}:{next_at:%Y%m%d%H%M}", user_id=task.assigned_user_id or ctx.user_id)
    elif result == "no_answer":
        limit = settings.max_attempts if settings else 3
        if task.attempt < limit:
            following = _add(session, customer, task.kind, task.title, now + timedelta(hours=settings.retry_hours if settings else 4),
                             attempt=task.attempt + 1, user_id=task.assigned_user_id, booking_id=task.booking_id,
                             branch_id=task.branch_id)
        else:
            customer_records.add_activity(session, ctx, customer, "note", f"Không liên hệ được sau {task.attempt} lần gọi")
    if following is None and result not in ("stop", "refused", "booked") and next_at is None:
        # The call-back this task stood for has happened: without a new day the customer has none left.
        if task.kind == "call_back":
            customer.next_follow_up_on = customer.follow_up_at = None
    for other in session.execute(select(CareTask).where(CareTask.customer_id == customer.id, CareTask.status == "open")).scalars():
        if result in ("stop",) or (result == "refused" and other.kind not in SERVICE_KINDS):
            other.status, other.done_at, other.result_note = "cancelled", now, RESULT_LABELS[result]
    session.commit()
    return {"task": _out(session, ctx, [task])[0], "next": _out(session, ctx, [following])[0] if following else None}


def update_task(session: Session, ctx: TenantContext, task_id: str, *, assigned_user_id: str | None = None,
                due_at: datetime | None = None, cancel_reason: str | None = None) -> dict:
    """Give it to someone else, move it, or drop it with a reason."""
    ctx = permissions.require(session, ctx, "care.work")
    task = _load(session, ctx, task_id)
    if task.status != "open":
        raise Conflict("This task is already closed", code="care_task_closed")
    if assigned_user_id and assigned_user_id != task.assigned_user_id:
        if assigned_user_id != ctx.user_id:
            ctx = permissions.require(session, ctx, "care.assign")
        if assigned_user_id != ctx.user_id and assigned_user_id not in _workers(session, ctx.organization_id):
            raise InvalidRequest("This person cannot be given tasks", code="care_task_user")
        task.assigned_user_id = assigned_user_id
        notifications.send(session, ctx.organization_id, {assigned_user_id}, "lead_assigned", f"Chuyển cho bạn: {task.title}",
                           None, link="care", skip=ctx.user_id)
    if due_at is not None:
        if due_at <= timeutil.now():
            raise InvalidRequest("The new time is in the past", code="care_next_past")
        task.due_at, task.alerted_at, task.escalated_at = due_at, None, None
    if cancel_reason is not None:
        if not cancel_reason.strip():
            raise InvalidRequest("Say why", code="cancel_reason_required")
        task.status, task.done_at, task.done_by_user_id = "cancelled", timeutil.now(), ctx.user_id
        task.result_note = cancel_reason.strip()[:1000]
    session.commit()
    return _out(session, ctx, [task])[0]
