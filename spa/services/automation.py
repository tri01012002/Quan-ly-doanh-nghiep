"""Automations the spa can see, pause and run by hand (Cấu hình > Tự động hóa; test sheet TC-004-04, 11, 12).

* ``RULES`` lists every automation. A spa that never touched one uses its default.
* ``enabled`` is asked by each background job before it does anything for a spa. While a rule is paused nothing new is
  queued and messages it had already queued wait in the outbox; turned on again, what is still useful goes out (a
  reminder for a visit that has passed is dropped by the reminder rules themselves).
* ``once`` records an event under a unique key: the same event delivered twice is handled once.
* New leads can be shared out by themselves, and call-backs nobody made are reported and, if wanted, handed on.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    AutomationRule, AutomationRun, CareSetting, ChannelAccount, Customer, CustomerActivity, Membership, Organization,
    OutboundMessage, StaffNotification, User,
)
from spa.services import permissions
from spa.tenancy import TenantContext

logger = logging.getLogger(__name__)

# key -> label, what it does, on by default, outbox message kinds it owns
RULES: dict[str, dict] = {
    "booking_reminders": {"label": "Nhắc lịch hẹn", "hint": "Gửi ZNS cho khách trước 1 ngày và trước 2 giờ.",
                          "default": True, "kinds": ("reminder_",)},
    "follow_ups": {"label": "Nhắc tái khám theo hồ sơ", "hint": "Gửi ZNS trước ngày hẹn tái khám 1 ngày.",
                   "default": True, "kinds": ("follow_up",)},
    "recalls": {"label": "Nhắc khám định kỳ", "hint": "Theo chu kỳ ở mục Nhắc tái khám, chỉ với quy tắc bật tự gửi.",
                "default": True, "kinds": ("recall",)},
    "feedback": {"label": "Xin đánh giá sau dịch vụ", "hint": "Gửi link chấm điểm sau khi khách làm xong.",
                 "default": True, "kinds": ("feedback",)},
    "chat_ai": {"label": "Trợ lý AI trả lời khách", "hint": "Tắt: mọi tin nhắn chuyển thẳng cho nhân viên.",
                "default": True, "kinds": ()},
    "lead_assign": {"label": "Tự chia khách mới", "hint": "Giao khách mới chưa có người phụ trách cho người đang ít khách nhất.",
                    "default": False, "kinds": ()},
    "callback_alert": {"label": "Cảnh báo quá hạn gọi lại", "hint": "Báo người phụ trách và quản lý; có thể tự giao người khác.",
                       "default": True, "kinds": ()},
    "auto_invoices": {"label": "Tự xuất hóa đơn điện tử", "hint": "Theo chế độ đã chọn ở Hóa đơn & thuế.",
                      "default": True, "kinds": ()},
    "accounting_sync": {"label": "Đồng bộ kế toán", "hint": "Đẩy khách, dịch vụ, phiếu thu, hóa đơn sang phần mềm kế toán.",
                        "default": True, "kinds": ()},
    "daily_report": {"label": "Báo cáo hằng ngày", "hint": "Lập và gửi báo cáo cho chủ spa mỗi tối.",
                     "default": True, "kinds": ("daily_report",)},
}
DEFAULT_CONFIG = {
    "lead_assign": {"roles": ["telesale"], "language_users": {}},
    "callback_alert": {"reassign_after_days": 0},
}
ASSIGNABLE_ROLES = ("telesale", "receptionist", "marketing", "manager")
NEW_LEAD_DAYS = 7


# --------------------------------------------------------------------------- rules


def _rule(session: Session, organization_id: str, key: str) -> AutomationRule | None:
    return session.execute(select(AutomationRule).where(
        AutomationRule.organization_id == organization_id, AutomationRule.key == key)).scalar_one_or_none()


def enabled(session: Session, organization_id: str, key: str) -> bool:
    rule = _rule(session, organization_id, key)
    return RULES[key]["default"] if rule is None else rule.enabled


CARE_SWITCH = {"lead_assign": "auto_assign", "callback_alert": "alerts"}


def left_to_care(session: Session, organization_id: str, key: str) -> bool:
    """Automatic care (Cấu hình > Chăm sóc tự động) has finer rules for these two. Once it is switched on it does them
    alone: nobody is given a customer twice or told twice about the same late call."""
    row = session.get(CareSetting, organization_id) if key in CARE_SWITCH else None
    return bool(row and getattr(row, CARE_SWITCH[key]))


def config(session: Session, organization_id: str, key: str) -> dict:
    rule = _rule(session, organization_id, key)
    return {**DEFAULT_CONFIG.get(key, {}), **(json.loads(rule.config_json or "{}") if rule else {})}


def rule_for_kind(kind: str) -> str | None:
    for key, rule in RULES.items():
        if any(kind == k or (k.endswith("_") and kind.startswith(k)) for k in rule["kinds"]):
            return key
    return None


def _clean_config(session: Session, organization_id: str, key: str, raw: dict) -> dict:
    if key == "lead_assign":
        roles = [r for r in raw.get("roles", ["telesale"]) if r in ASSIGNABLE_ROLES]
        if not roles:
            raise InvalidRequest("Pick at least one role", code="automation_roles")
        members = set(session.execute(select(Membership.user_id).where(
            Membership.organization_id == organization_id, Membership.status == "active")).scalars())
        by_language = {str(k)[:5]: [u for u in v if u in members]
                       for k, v in (raw.get("language_users") or {}).items() if isinstance(v, list)}
        return {"roles": roles, "language_users": {k: v for k, v in by_language.items() if v}}
    if key == "callback_alert":
        days = raw.get("reassign_after_days", 0)
        if not isinstance(days, int) or not 0 <= days <= 60:
            raise InvalidRequest("0 to 60 days", code="automation_days")
        return {"reassign_after_days": days}
    return {}


def update_rule(session: Session, ctx: TenantContext, key: str, *, enabled: bool | None = None,
                reason: str | None = None, config: dict | None = None) -> dict:
    permissions.require(session, ctx, "automation.manage")
    if key not in RULES:
        raise NotFound("Unknown automation", code="automation_unknown")
    rule = _rule(session, ctx.organization_id, key)
    if rule is None:
        rule = AutomationRule(organization_id=ctx.organization_id, key=key, enabled=RULES[key]["default"],
                              config_json="{}")
        session.add(rule)
    if enabled is not None:
        rule.enabled = enabled
        rule.pause_reason = None if enabled else ((reason or "").strip()[:300] or None)
    if config is not None:
        rule.config_json = json.dumps(_clean_config(session, ctx.organization_id, key, config))
    rule.changed_by_user_id = ctx.user_id
    rule.changed_at = timeutil.now()
    session.commit()
    return next(r for r in overview(session, ctx)["rules"] if r["key"] == key)


def overview(session: Session, ctx: TenantContext) -> dict:
    permissions.require(session, ctx, "automation.manage")
    since = timeutil.now() - timedelta(days=7)
    org = ctx.organization_id
    stored = {r.key: r for r in session.execute(select(AutomationRule).where(
        AutomationRule.organization_id == org)).scalars()}
    names = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({r.changed_by_user_id for r in stored.values() if r.changed_by_user_id}))).all()) if stored else {}
    runs: dict[str, dict] = {}
    for key, status, n, last in session.execute(select(
            AutomationRun.key, AutomationRun.status, func.count(), func.max(AutomationRun.created_at)).where(
            AutomationRun.organization_id == org, AutomationRun.created_at >= since)
            .group_by(AutomationRun.key, AutomationRun.status)):
        row = runs.setdefault(key, {"done": 0, "skipped": 0, "failed": 0, "last": None})
        row[status] += n
        row["last"] = max(filter(None, (row["last"], last)))
    messages: dict[str, dict] = {}
    for kind, status, n, last in session.execute(select(
            OutboundMessage.kind, OutboundMessage.status, func.count(), func.max(OutboundMessage.created_at)).where(
            OutboundMessage.organization_id == org,
            or_(OutboundMessage.created_at >= since, OutboundMessage.status == "pending"))
            .group_by(OutboundMessage.kind, OutboundMessage.status)):
        key = rule_for_kind(kind)
        if key:
            row = messages.setdefault(key, {"sent": 0, "pending": 0, "failed": 0, "skipped": 0, "last": None})
            row[status] = row.get(status, 0) + n
            row["last"] = max(filter(None, (row["last"], last)))
    rules = []
    for key, spec in RULES.items():
        rule = stored.get(key)
        rules.append({
            "key": key, "label": spec["label"], "hint": spec["hint"],
            "enabled": spec["default"] if rule is None else rule.enabled,
            "left_to_care": left_to_care(session, org, key),
            "config": config(session, org, key), "pause_reason": rule.pause_reason if rule else None,
            "changed_at": rule.changed_at if rule else None,
            "changed_by": names.get(rule.changed_by_user_id) if rule else None,
            "runs": runs.get(key), "messages": messages.get(key),
        })
    return {"rules": rules, "assignable_roles": list(ASSIGNABLE_ROLES)}


# --------------------------------------------------------------------------- the log


def once(session: Session, organization_id: str, key: str, event_key: str, *, status: str = "done",
         detail: str | None = None, customer_id: str | None = None) -> bool:
    """Record the event; False when it had already been recorded (do nothing then). Uses a savepoint, so the
    caller's own changes stay in the transaction either way."""
    try:
        with session.begin_nested():
            session.add(AutomationRun(organization_id=organization_id, key=key, event_key=event_key[:160],
                                      status=status, detail=(detail or "")[:500] or None, customer_id=customer_id))
    except IntegrityError:
        return False
    return True


def log(session: Session, ctx: TenantContext, *, key: str | None = None, status: str | None = None,
        limit: int = 100) -> list[dict]:
    """What the automations did, newest first: events and messages together."""
    permissions.require(session, ctx, "automation.manage")
    limit = max(1, min(limit, 300))
    out = []
    from spa.services import customers  # noqa: PLC0415

    q = select(AutomationRun).where(AutomationRun.organization_id == ctx.organization_id)
    if key:
        q = q.where(AutomationRun.key == key)
    if status:
        q = q.where(AutomationRun.status == status)
    runs = session.execute(q.order_by(AutomationRun.created_at.desc()).limit(limit)).scalars().all()
    names = customers.names(session, ctx, [r.customer_id for r in runs])
    for run in runs:
        out.append({"id": run.id, "type": "run", "key": run.key, "label": RULES.get(run.key, {}).get("label", run.key),
                    "status": run.status, "detail": run.detail, "customer_name": names.get(run.customer_id), "at": run.created_at})
    q = select(OutboundMessage, ChannelAccount.display_name).join(
        ChannelAccount, ChannelAccount.id == OutboundMessage.channel_account_id).where(
        OutboundMessage.organization_id == ctx.organization_id, OutboundMessage.kind != "chat_reply")
    if status:
        q = q.where(OutboundMessage.status == ("sent" if status == "done" else status))
    for m, account in session.execute(q.order_by(OutboundMessage.created_at.desc()).limit(limit)):
        owner = rule_for_kind(m.kind)
        if owner is None or (key and owner != key):
            continue
        out.append({"id": m.id, "type": "message", "key": owner, "label": RULES[owner]["label"], "status": m.status,
                    "detail": m.last_error, "customer_name": m.recipient[:3] + "****" + m.recipient[-3:], "at": m.created_at,
                    "attempts": m.attempts, "next_attempt_at": m.next_attempt_at if m.status == "pending" else None,
                    "channel": account})
    out.sort(key=lambda r: r["at"], reverse=True)
    return out[:limit]


def retry_message(session: Session, ctx: TenantContext, message_id: str) -> None:
    """Send a failed message again (same message, so the customer never gets two)."""
    permissions.require(session, ctx, "automation.manage")
    message = session.get(OutboundMessage, message_id)
    if message is None or message.organization_id != ctx.organization_id:
        raise NotFound("Message not found", code="message_not_found")
    if message.status != "failed":
        raise Conflict("Only a failed message is sent again", code="message_not_failed")
    message.status, message.attempts, message.next_attempt_at = "pending", 0, timeutil.now()
    session.commit()


def notify(session: Session, organization_id: str, user_ids: set[str | None], title: str, body: str | None = None) -> None:
    for user_id in {u for u in user_ids if u}:
        session.add(StaffNotification(organization_id=organization_id, user_id=user_id, kind="automation",
                                      title=title[:200], body=body))


def people(session: Session, organization_id: str, roles: tuple[str, ...], branch_id: str | None = None) -> set[str]:
    q = select(Membership.user_id).join(User, User.id == Membership.user_id).where(
        Membership.organization_id == organization_id, Membership.status == "active", User.is_active.is_(True),
        Membership.role.in_(roles))
    if branch_id:
        q = q.where(or_(Membership.branch_id.is_(None), Membership.branch_id == branch_id))
    return set(session.execute(q).scalars())


# --------------------------------------------------------------------------- sharing out new leads


def _pick(session: Session, customer: Customer, settings: dict, exclude: str | None = None) -> str | None:
    """Who looks after the fewest open customers, among the people who speak the customer's language if any."""
    candidates = people(session, customer.organization_id, tuple(settings["roles"]), customer.branch_id)
    speakers = set(settings.get("language_users", {}).get(customer.language or "vi", []))
    everyone = people(session, customer.organization_id, ASSIGNABLE_ROLES, customer.branch_id)
    if speakers & everyone:
        candidates = speakers & everyone
    candidates.discard(exclude)
    if not candidates:
        return None
    load = dict(session.execute(select(Customer.assigned_user_id, func.count()).where(
        Customer.organization_id == customer.organization_id, Customer.assigned_user_id.in_(candidates),
        Customer.deleted_at.is_(None), Customer.lead_status.in_(("new", "contacted", "follow_up", "booked")))
        .group_by(Customer.assigned_user_id)).all())
    return min(candidates, key=lambda u: (load.get(u, 0), u))


def _give(session: Session, customer: Customer, user_id: str, why: str, expected: str | None) -> bool:
    """Hand the customer over only if nobody else did meanwhile."""
    changed = session.execute(update(Customer).where(
        Customer.id == customer.id,
        Customer.assigned_user_id.is_(None) if expected is None else Customer.assigned_user_id == expected)
        .values(assigned_user_id=user_id).execution_options(synchronize_session=False)).rowcount
    if changed != 1:
        return False
    session.refresh(customer)
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_({user_id, expected}))).all())
    session.add(CustomerActivity(organization_id=customer.organization_id, customer_id=customer.id, kind="assign",
                                 body=f"Người phụ trách: {names.get(expected, 'chưa có')} → {names.get(user_id)} ({why})"))
    return True


def assign_lead(session: Session, customer: Customer) -> str | None:
    """Give one new customer to someone. Does nothing when the rule is off or somebody already has them."""
    org = customer.organization_id
    if customer.assigned_user_id or not enabled(session, org, "lead_assign") or left_to_care(session, org, "lead_assign"):
        return None
    user_id = _pick(session, customer, config(session, org, "lead_assign"))
    if user_id is None or not _give(session, customer, user_id, "tự chia khách mới", None):
        return None
    once(session, org, "lead_assign", f"assign:{customer.id}:{user_id}", customer_id=customer.id,
         detail=f"Giao cho {session.get(User, user_id).full_name}")
    notify(session, org, {user_id}, f"Khách mới: {customer.full_name}",
           "Hệ thống vừa giao khách này cho bạn." + (f" Quan tâm: {customer.interest}" if customer.interest else ""))
    session.commit()
    return user_id


def assign_new_leads(session: Session, organization_id: str) -> int:
    if not enabled(session, organization_id, "lead_assign") or left_to_care(session, organization_id, "lead_assign"):
        return 0
    rows = session.execute(select(Customer).where(
        Customer.organization_id == organization_id, Customer.assigned_user_id.is_(None), Customer.deleted_at.is_(None),
        Customer.lead_status == "new", Customer.do_not_contact.is_(False),
        Customer.created_at >= timeutil.now() - timedelta(days=NEW_LEAD_DAYS)).order_by(Customer.created_at)
        .limit(500)).scalars().all()
    return sum(1 for c in rows if assign_lead(session, c))


# --------------------------------------------------------------------------- call-backs nobody made


def _callback_day(c: Customer, tz: str) -> date | None:
    days = [c.next_follow_up_on] if c.next_follow_up_on else []
    if c.follow_up_at:
        days.append(c.follow_up_at.astimezone(timeutil.zone(tz)).date())
    return min(days) if days else None


def overdue_callbacks(session: Session, organization_id: str, today: date) -> list[tuple[Customer, date]]:
    rows = session.execute(select(Customer).where(
        Customer.organization_id == organization_id, Customer.deleted_at.is_(None), Customer.do_not_contact.is_(False),
        Customer.lead_status.in_(("new", "contacted", "follow_up")),
        or_(Customer.next_follow_up_on < today, Customer.follow_up_at < timeutil.now()))).scalars()
    out = [(c, day) for c in rows if (day := _callback_day(c, "Asia/Ho_Chi_Minh")) and day < today]
    return sorted(out, key=lambda r: r[1])


def check_callbacks(session: Session, organization_id: str) -> int:
    """Once per customer and call-back day: tell whoever looks after them and the managers. After
    ``reassign_after_days`` hand the customer to somebody else, keeping the history."""
    if not enabled(session, organization_id, "callback_alert") or left_to_care(session, organization_id, "callback_alert"):
        return 0
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    limit = config(session, organization_id, "callback_alert")["reassign_after_days"]
    count = 0
    for customer, day in overdue_callbacks(session, organization_id, today):
        late = (today - day).days
        if once(session, organization_id, "callback_alert", f"late:{customer.id}:{day}", customer_id=customer.id,
                detail=f"Hẹn gọi lại {day:%d/%m/%Y}, chưa gọi"):
            notify(session, organization_id,
                   {customer.assigned_user_id} | people(session, organization_id, ("manager",), customer.branch_id),
                   f"Quá hạn gọi lại: {customer.full_name}", f"Hẹn gọi lại ngày {day:%d/%m/%Y}, đã trễ {late} ngày.")
            count += 1
        if limit and late >= limit and customer.assigned_user_id:
            before = customer.assigned_user_id
            user_id = _pick(session, customer, config(session, organization_id, "lead_assign"), exclude=before)
            key = f"handover:{customer.id}:{day}"
            if user_id and once(session, organization_id, "callback_alert", key, customer_id=customer.id,
                                detail=f"Trễ {late} ngày, giao cho {session.get(User, user_id).full_name}"):
                _give(session, customer, user_id, f"trễ hẹn gọi lại {late} ngày", before)
                notify(session, organization_id, {user_id}, f"Nhận khách trễ hẹn: {customer.full_name}",
                       f"Khách hẹn gọi lại {day:%d/%m/%Y} nhưng chưa ai gọi.")
        session.commit()
    return count


# --------------------------------------------------------------------------- running


def run_due(session: Session) -> dict[str, int]:
    """Background pass for the automations kept in this module."""
    out = {"leads_assigned": 0, "callbacks_late": 0}
    for org in session.execute(select(Organization.id).where(Organization.status == "active")).scalars().all():
        out["leads_assigned"] += assign_new_leads(session, org)
        out["callbacks_late"] += check_callbacks(session, org)
    return out


def run_now(session: Session, ctx: TenantContext, key: str) -> dict:
    """The "Chạy ngay" button: one pass of this automation. A paused one does not run."""
    permissions.require(session, ctx, "automation.manage")
    if key not in RULES:
        raise NotFound("Unknown automation", code="automation_unknown")
    org = ctx.organization_id
    if not enabled(session, org, key):
        raise Conflict("Turn it on first", code="automation_paused")
    if left_to_care(session, org, key):
        raise Conflict("Automatic care does this now", code="automation_left_to_care")
    from spa.services import accounting, auto_invoices, feedback, recalls, records, reminders  # noqa: PLC0415

    if key == "lead_assign":
        return {"message": f"Đã giao {assign_new_leads(session, org)} khách mới."}
    if key == "callback_alert":
        return {"message": f"Đã báo {check_callbacks(session, org)} khách quá hạn gọi lại."}
    if key == "auto_invoices":
        made = auto_invoices.run_organization(session, org)
        return {"message": f"Đã xuất {made['issued']} hóa đơn" + (f", {made['failed']} lỗi" if made["failed"] else "") + "."}
    if key == "accounting_sync":
        return {"message": f"Đã đồng bộ {accounting.run(session, org)['sent']} bản ghi."}
    jobs = {"booking_reminders": reminders.enqueue_reminders, "follow_ups": records.enqueue_follow_up_reminders,
            "recalls": recalls.enqueue_due, "feedback": feedback.enqueue_requests}
    if key in jobs:
        made = jobs[key](session, organization_id=org)
        return {"message": f"Đã xếp {made.get('queued', 0)} tin vào hàng gửi, bỏ qua {made.get('skipped', 0)}."}
    raise InvalidRequest("This one starts by itself", code="automation_not_manual")
