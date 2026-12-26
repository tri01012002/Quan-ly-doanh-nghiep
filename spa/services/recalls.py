"""Recall (nhắc tái khám): who is due, contacting them, and who came back.

The due day of a customer for a rule = the last day they had one of the rule's services (a completed booking or
a done treatment-plan item) + the rule's interval. Coming back moves it, so nobody ticks customers off by hand.

Contacting is marketing (Nghị định 91/2020): only customers with marketing consent who did not ask to stop are
messaged or called, only between 8:00 and 20:00 branch time, at most one recall message a day and three per due
day. Telling the customer in person at the front desk is always allowed and is recorded as "told".
The background job (rules with auto_send) messages a customer ``days_before`` the due day and once more
``follow_up_days`` after it if they have not booked; customers already overdue by more than a month when the
rule is turned on are left to the staff (no burst of old messages).
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    Customer,
    OutboundMessage,
    RecallContact,
    RecallRule,
    RecallRuleService,
    Service,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.models.booking import ACTIVE_STATUSES
from spa.models.recall import CONTACT_RESULTS
from spa.services import customers as customer_records, permissions
from spa.services.channels import account_config
from spa.services.reminders import _zns_account, zns_phone
from spa.tenancy import FRONT_DESK, TenantContext, load_branch

VIEWERS = FRONT_DESK
RESULT_VIEWERS = ("owner", "manager", "marketing", "accountant", "receptionist", "telesale")
SEND_HOURS = (8, 20)          # local time window for recall messages and calls
HORIZON_DAYS = 30             # list customers due within this many days
OLDEST_DAYS = 365             # and those overdue up to this long
AUTO_OLDEST_DAYS = 30         # the job never starts on customers overdue longer than this
MAX_MESSAGES = 3              # recall messages per customer and due day
STOP_RESULTS = ("declined", "opted_out", "wrong_number")
CALL_RESULTS = ("booked", "call_back", "no_answer", "declined", "wrong_number", "opted_out")
RESULT_TEXT = {
    "queued": "Đã gửi ZNS", "skipped": "Không gửi được ZNS", "booked": "Khách hẹn lịch", "call_back": "Hẹn gọi lại",
    "no_answer": "Không nghe máy", "declined": "Khách không muốn", "wrong_number": "Sai số",
    "opted_out": "Khách yêu cầu không liên hệ", "told": "Đã nhắc tại quầy",
}


# ------------------------------------------------------------------ rules

def _rule_services(session: Session, rule_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    if rule_ids:
        for rule_id, service_id in session.execute(select(RecallRuleService.rule_id, RecallRuleService.service_id)
                                                   .where(RecallRuleService.rule_id.in_(rule_ids))):
            out[rule_id].append(service_id)
    return out


def rule_out(rule: RecallRule, service_ids: list[str]) -> dict:
    return {"id": rule.id, "name": rule.name, "interval_days": rule.interval_days, "service_ids": service_ids,
            "suggest_service_id": rule.suggest_service_id, "auto_send": rule.auto_send, "days_before": rule.days_before,
            "follow_up_days": rule.follow_up_days, "is_active": rule.is_active}


def list_rules(session: Session, ctx: TenantContext) -> list[dict]:
    ctx = permissions.require(session, ctx, "recalls.view", "recalls.results")
    rules = session.execute(select(RecallRule).where(RecallRule.organization_id == ctx.organization_id)
                            .order_by(RecallRule.created_at)).scalars().all()
    services = _rule_services(session, [r.id for r in rules])
    return [rule_out(r, services[r.id]) for r in rules]


def _check_rule(session: Session, ctx: TenantContext, fields: dict) -> None:
    if "name" in fields:
        fields["name"] = (fields["name"] or "").strip()
        if not fields["name"]:
            raise InvalidRequest("Name the rule", code="recall_name_required")
    for key, low, high in (("interval_days", 7, 1095), ("days_before", 0, 60), ("follow_up_days", 0, 90)):
        if key in fields and not (low <= int(fields[key]) <= high):
            raise InvalidRequest(f"{key} must be {low}-{high}", code="invalid_recall_days", details={"field": key})
    ids = set(fields.get("service_ids") or [])
    if fields.get("suggest_service_id"):
        ids.add(fields["suggest_service_id"])
    if ids:
        found = set(session.execute(select(Service.id).where(Service.id.in_(ids),
                                                             Service.organization_id == ctx.organization_id)).scalars())
        if found != ids:
            raise NotFound("Service not found")
    if "service_ids" in fields and not fields["service_ids"]:
        raise InvalidRequest("Pick at least one service that starts the clock", code="recall_services_required")


def create_rule(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "recalls.configure")
    _check_rule(session, ctx, fields)
    if "service_ids" not in fields:
        raise InvalidRequest("Pick at least one service that starts the clock", code="recall_services_required")
    service_ids = fields.pop("service_ids")
    if session.execute(select(RecallRule.id).where(RecallRule.organization_id == ctx.organization_id,
                                                   RecallRule.name == fields["name"])).first():
        raise Conflict("A rule with this name exists", code="recall_rule_exists")
    rule = RecallRule(organization_id=ctx.organization_id, **fields)
    session.add(rule)
    session.flush()
    for service_id in dict.fromkeys(service_ids):
        session.add(RecallRuleService(rule_id=rule.id, service_id=service_id))
    session.commit()
    return rule_out(rule, list(dict.fromkeys(service_ids)))


def update_rule(session: Session, ctx: TenantContext, rule_id: str, **fields) -> dict:
    ctx = permissions.require(session, ctx, "recalls.configure")
    rule = session.get(RecallRule, rule_id)
    if rule is None or rule.organization_id != ctx.organization_id:
        raise NotFound("Rule not found")
    _check_rule(session, ctx, fields)
    if "name" in fields and fields["name"] != rule.name and session.execute(select(RecallRule.id).where(
            RecallRule.organization_id == ctx.organization_id, RecallRule.name == fields["name"])).first():
        raise Conflict("A rule with this name exists", code="recall_rule_exists")
    service_ids = fields.pop("service_ids", None)
    for key, value in fields.items():
        setattr(rule, key, value)
    if service_ids is not None:
        for link in session.execute(select(RecallRuleService).where(RecallRuleService.rule_id == rule.id)).scalars():
            session.delete(link)
        session.flush()
        for service_id in dict.fromkeys(service_ids):
            session.add(RecallRuleService(rule_id=rule.id, service_id=service_id))
    session.commit()
    return rule_out(rule, _rule_services(session, [rule.id])[rule.id])


# ------------------------------------------------------------------ who is due

@dataclass
class Due:
    rule: RecallRule
    customer_id: str
    branch_id: str
    last_day: date
    last_service_id: str
    due_day: date
    customer: Customer | None = None
    upcoming: Booking | None = None
    contacts: list[RecallContact] = field(default_factory=list)

    @property
    def messages(self) -> list[RecallContact]:
        return [c for c in self.contacts if c.method == "zns" and c.result == "queued"]

    @property
    def state(self) -> str:
        c = self.customer
        if self.upcoming is not None:
            return "scheduled"
        if c.do_not_contact or any(x.result in STOP_RESULTS for x in self.contacts):
            return "stopped"
        if not c.marketing_consent:
            return "no_consent"
        return "contacted" if self.contacts else "due"


def _last_visits(session: Session, organization_id: str, service_ids: list[str],
                 zones: dict[str, str]) -> dict[str, tuple[date, str, str]]:
    """customer -> (local day, branch, service) of the latest visit with one of these services."""
    last: dict[str, tuple[date, str, str]] = {}

    def keep(customer_id: str, when: datetime, branch_id: str, service_id: str) -> None:
        day = when.astimezone(timeutil.zone(zones.get(branch_id, "Asia/Ho_Chi_Minh"))).date()
        if customer_id not in last or day > last[customer_id][0]:
            last[customer_id] = (day, branch_id, service_id)

    for row in session.execute(select(Booking.customer_id, Booking.start_at, Booking.branch_id, Booking.service_id).where(
            Booking.organization_id == organization_id, Booking.status == "completed",
            Booking.service_id.in_(service_ids))):
        keep(*row)
    for row in session.execute(
            select(TreatmentPlan.customer_id, TreatmentPlanItem.done_at, TreatmentPlan.branch_id, TreatmentPlanItem.service_id)
            .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id)
            .where(TreatmentPlan.organization_id == organization_id, TreatmentPlanItem.status == "done",
                   TreatmentPlanItem.done_at.is_not(None), TreatmentPlanItem.service_id.in_(service_ids))):
        keep(*row)
    return last


def due_list(session: Session, organization_id: str, *, branch_id: str | None = None, today: date | None = None,
             horizon: int = HORIZON_DAYS, rules: list[RecallRule] | None = None) -> list[Due]:
    """Everyone due within ``horizon`` days or overdue up to a year, per active rule."""
    zones = {b.id: b.timezone for b in session.execute(select(Branch).where(Branch.organization_id == organization_id)).scalars()}
    if today is None:
        today = timeutil.local_today(zones.get(branch_id) or next(iter(zones.values()), "Asia/Ho_Chi_Minh"))
    if rules is None:
        rules = session.execute(select(RecallRule).where(RecallRule.organization_id == organization_id,
                                                         RecallRule.is_active.is_(True))
                                .order_by(RecallRule.created_at)).scalars().all()
    services = _rule_services(session, [r.id for r in rules])
    rows: list[Due] = []
    for r in rules:
        if not services[r.id]:
            continue
        for customer_id, (last_day, last_branch, service_id) in _last_visits(
                session, organization_id, services[r.id], zones).items():
            due = last_day + timedelta(days=r.interval_days)
            if branch_id and last_branch != branch_id:
                continue
            if today - timedelta(days=OLDEST_DAYS) <= due <= today + timedelta(days=horizon):
                rows.append(Due(r, customer_id, last_branch, last_day, service_id, due))
    if not rows:
        return []
    ids = list({row.customer_id for row in rows})
    customers = {c.id: c for c in session.execute(select(Customer).where(Customer.id.in_(ids))).scalars()}
    upcoming: dict[str, Booking] = {}
    for b in session.execute(select(Booking).where(Booking.customer_id.in_(ids), Booking.status.in_(ACTIVE_STATUSES),
                                                   Booking.start_at >= timeutil.now())
                             .order_by(Booking.start_at.desc())).scalars():
        upcoming[b.customer_id] = b  # the earliest one stays
    contacts: dict[tuple[str, str, date], list[RecallContact]] = defaultdict(list)
    for c in session.execute(select(RecallContact).where(RecallContact.customer_id.in_(ids))
                             .order_by(RecallContact.created_at)).scalars():
        contacts[(c.customer_id, c.rule_id, c.due_day)].append(c)
    for row in rows:
        row.customer = customers[row.customer_id]
        row.upcoming = upcoming.get(row.customer_id)
        row.contacts = contacts[(row.customer_id, row.rule.id, row.due_day)]
    return rows


VIEWS = {
    "todo": ("due", "contacted"),
    "scheduled": ("scheduled",),
    "no_consent": ("no_consent",),
    "stopped": ("stopped",),
}


def _contact_out(c: RecallContact, users: dict[str, str], tz: str) -> dict:
    return {"id": c.id, "method": c.method, "result": c.result, "result_text": RESULT_TEXT.get(c.result, c.result),
            "note": c.note, "call_back_day": c.call_back_day, "at": c.created_at, "by": users.get(c.user_id) if c.user_id else "Tự động"}


def recall_list(session: Session, ctx: TenantContext, branch_id: str, view: str = "todo") -> dict:
    ctx = permissions.require(session, ctx, "recalls.view")
    branch = load_branch(session, ctx, branch_id)
    if view not in VIEWS:
        raise InvalidRequest("Unknown view", code="invalid_view")
    today = timeutil.local_today(branch.timezone)
    rows = due_list(session, ctx.organization_id, branch_id=branch.id, today=today)
    if customer_records.own_only(session, ctx):
        seen = customer_records.visible_ids(session, ctx, [r.customer_id for r in rows])
        rows = [r for r in rows if r.customer_id in seen]
    counts = {k: sum(r.state in states for r in rows) for k, states in VIEWS.items()}
    chosen = [r for r in rows if r.state in VIEWS[view]]
    # Call-backs promised for a later day wait until that day.
    if view == "todo":
        def waiting(r: Due) -> bool:
            last = r.contacts[-1] if r.contacts else None
            return bool(last and last.result == "call_back" and last.call_back_day and last.call_back_day > today)
        chosen.sort(key=lambda r: (waiting(r), r.due_day))
    else:
        chosen.sort(key=lambda r: r.due_day)
    user_ids = {c.user_id for r in chosen for c in r.contacts if c.user_id}
    users = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(user_ids))).all()) if user_ids else {}
    service_ids = {r.last_service_id for r in chosen} | {r.rule.suggest_service_id for r in chosen if r.rule.suggest_service_id}
    names = dict(session.execute(select(Service.id, Service.name).where(Service.id.in_(service_ids))).all()) if service_ids else {}
    account = _zns_account(session, ctx.organization_id, branch.id)
    template = (account_config(account).get("templates", {}).get("recall") if account else None) or {}
    out = []
    for r in chosen:
        c = r.customer
        last = r.contacts[-1] if r.contacts else None
        out.append({
            "customer_id": c.id, "full_name": c.full_name, "phone": c.phone, "rule_id": r.rule.id, "rule_name": r.rule.name,
            "last_day": r.last_day, "last_service": names.get(r.last_service_id), "due_day": r.due_day,
            "days_overdue": (today - r.due_day).days, "state": r.state,
            "marketing_consent": c.marketing_consent, "do_not_contact": c.do_not_contact,
            "suggest_service_id": r.rule.suggest_service_id, "suggest_service": names.get(r.rule.suggest_service_id),
            "upcoming_at": r.upcoming.start_at if r.upcoming else None,
            "messages": len(r.messages), "sent_today": any(m.created_at >= timeutil.day_bounds(today, branch.timezone)[0]
                                                           for m in r.messages),
            "last_contact": _contact_out(last, users, branch.timezone) if last else None,
            "contacts": [_contact_out(x, users, branch.timezone) for x in r.contacts],
        })
    return {"today": today, "view": view, "counts": counts, "rows": out,
            "zns_ready": bool(account and template.get("template_id")),
            "rules": session.execute(select(func.count()).select_from(RecallRule).where(
                RecallRule.organization_id == ctx.organization_id, RecallRule.is_active.is_(True))).scalar_one(),
            "send_hours": list(SEND_HOURS)}


def _find(session: Session, ctx: TenantContext, customer_id: str, rule_id: str) -> Due:
    rule = session.get(RecallRule, rule_id)
    if rule is None or rule.organization_id != ctx.organization_id:
        raise NotFound("Rule not found")
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or (
            customer_records.own_only(session, ctx) and not customer_records.can_see(session, ctx, customer)):
        raise NotFound("Customer not found")
    rows = [r for r in due_list(session, ctx.organization_id, rules=[rule]) if r.customer_id == customer_id]
    if not rows:
        raise Conflict("This customer is not due for this rule", code="recall_not_due")
    ctx.check_branch(rows[0].branch_id)
    return rows[0]


def _in_hours(branch: Branch, now: datetime) -> bool:
    hour = now.astimezone(timeutil.zone(branch.timezone)).hour
    return SEND_HOURS[0] <= hour < SEND_HOURS[1]


# ------------------------------------------------------------------ contacting

def record_contact(session: Session, ctx: TenantContext, *, customer_id: str, rule_id: str, method: str, result: str,
                   note: str | None = None, call_back_day: date | None = None) -> dict:
    """A call or a word at the front desk, and what came of it."""
    ctx = permissions.require(session, ctx, "recalls.contact")
    row = _find(session, ctx, customer_id, rule_id)
    customer = row.customer
    if method == "call":
        if result not in CALL_RESULTS:
            raise InvalidRequest("Unknown call result", code="invalid_recall_result")
        if not (customer.marketing_consent and not customer.do_not_contact):
            raise Conflict("The customer has not agreed to be contacted", code="recall_no_consent")
        branch = session.get(Branch, row.branch_id)
        if not _in_hours(branch, timeutil.now()):
            raise Conflict("Outside contact hours", code="recall_outside_hours", details={"hours": list(SEND_HOURS)})
    elif method == "desk":
        if result not in ("told", "booked", "declined", "opted_out"):
            raise InvalidRequest("Unknown result", code="invalid_recall_result")
    else:
        raise InvalidRequest("method: call or desk", code="invalid_recall_method")
    if result == "call_back":
        today = timeutil.local_today(session.get(Branch, row.branch_id).timezone)
        if call_back_day is None or call_back_day < today:
            raise InvalidRequest("Pick the day to call back", code="recall_call_back_day")
    else:
        call_back_day = None
    note = (note or "").strip()[:500] or None
    if result == "opted_out":
        customer.do_not_contact = True
        customer.marketing_consent = False
        customer.consent_updated_at = timeutil.now()
    contact = RecallContact(organization_id=ctx.organization_id, branch_id=row.branch_id, customer_id=customer.id,
                            rule_id=rule_id, due_day=row.due_day, method=method, result=result, note=note,
                            call_back_day=call_back_day, user_id=ctx.user_id)
    session.add(contact)
    session.commit()
    return {"id": contact.id, "result": result}


def _fields(session: Session, row: Due) -> dict[str, str]:
    branch = session.get(Branch, row.branch_id)
    last = session.get(Service, row.last_service_id)
    suggest = session.get(Service, row.rule.suggest_service_id) if row.rule.suggest_service_id else None
    return {"customer_name": row.customer.full_name, "last_service": last.name if last else "",
            "last_visit_date": row.last_day.strftime("%d/%m/%Y"), "due_date": row.due_day.strftime("%d/%m/%Y"),
            "suggest_service": suggest.name if suggest else "", "branch_name": branch.name,
            "branch_phone": branch.phone or "", "branch_address": branch.address or ""}


def _queue(session: Session, row: Due, now: datetime, user_id: str | None) -> RecallContact:
    """Queue one recall ZNS (checks done by the callers). Raises Conflict when nothing can be sent."""
    customer = row.customer
    branch = session.get(Branch, row.branch_id)
    account = _zns_account(session, customer.organization_id, row.branch_id)
    template = (account_config(account).get("templates", {}).get("recall") if account else None) or {}
    if account is None or not template.get("template_id"):
        raise Conflict("Recall ZNS template not set", code="recall_zns_not_configured")
    n = len(row.messages) + 1
    fields = _fields(session, row)
    payload = {"template_id": str(template["template_id"]),
               "template_data": {param: fields.get(source, "") for param, source in (template.get("params") or {}).items()}}
    message = OutboundMessage(
        organization_id=customer.organization_id, channel_account_id=account.id, channel="zns",
        recipient=zns_phone(customer.phone), kind="recall", payload_json=json.dumps(payload, ensure_ascii=False),
        idempotency_key=f"recall:{row.rule.id}:{customer.id}:{row.due_day.isoformat()}:{n}", next_attempt_at=now)
    session.add(message)
    session.flush()
    contact = RecallContact(organization_id=customer.organization_id, branch_id=branch.id, customer_id=customer.id,
                            rule_id=row.rule.id, due_day=row.due_day, method="zns", result="queued",
                            outbound_message_id=message.id, user_id=user_id)
    session.add(contact)
    session.commit()
    row.contacts.append(contact)
    return contact


def _can_message(session: Session, row: Due, now: datetime) -> str | None:
    """Why this customer cannot get a recall message now, or None."""
    if row.state not in ("due", "contacted"):
        return {"scheduled": "recall_scheduled", "stopped": "recall_stopped", "no_consent": "recall_no_consent"}[row.state]
    branch = session.get(Branch, row.branch_id)
    if not _in_hours(branch, now):
        return "recall_outside_hours"
    if len(row.messages) >= MAX_MESSAGES:
        return "recall_message_limit"
    start, _ = timeutil.day_bounds(timeutil.local_today(branch.timezone), branch.timezone)
    if session.execute(select(RecallContact.id).where(
            RecallContact.customer_id == row.customer_id, RecallContact.method == "zns",
            RecallContact.result == "queued", RecallContact.created_at >= start)).first():
        return "recall_sent_today"
    return None


def send_message(session: Session, ctx: TenantContext, *, customer_id: str, rule_id: str) -> dict:
    ctx = permissions.require(session, ctx, "recalls.contact")
    row = _find(session, ctx, customer_id, rule_id)
    now = timeutil.now()
    reason = _can_message(session, row, now)
    if reason:
        raise Conflict("Cannot send a recall message now", code=reason, details={"hours": list(SEND_HOURS)})
    contact = _queue(session, row, now, ctx.user_id)
    return {"id": contact.id, "result": contact.result}


def enqueue_due(session: Session, now: datetime | None = None, organization_id: str | None = None) -> dict[str, int]:
    """Background job: the first message days_before the due day, one follow-up if they have not booked."""
    from spa.services import automation  # noqa: PLC0415

    now = now or timeutil.now()
    counts = {"queued": 0, "waiting": 0}
    rules = session.execute(select(RecallRule).where(RecallRule.is_active.is_(True),
                                                     RecallRule.auto_send.is_(True))).scalars().all()
    by_org: dict[str, list[RecallRule]] = defaultdict(list)
    for r in rules:
        if organization_id in (None, r.organization_id) and automation.enabled(session, r.organization_id, "recalls"):
            by_org[r.organization_id].append(r)
    for org_id, org_rules in by_org.items():
        for row in due_list(session, org_id, rules=org_rules, horizon=max(r.days_before for r in org_rules)):
            branch = session.get(Branch, row.branch_id)
            today = timeutil.local_today(branch.timezone)
            sent = row.messages
            if not sent:
                due_now = (today >= row.due_day - timedelta(days=row.rule.days_before)
                           and row.due_day >= today - timedelta(days=AUTO_OLDEST_DAYS)
                           and not any(c.method in ("call", "desk") for c in row.contacts))
            elif len(sent) == 1 and row.rule.follow_up_days:
                first_day = sent[0].created_at.astimezone(timeutil.zone(branch.timezone)).date()
                gap = timedelta(days=row.rule.follow_up_days)
                last = row.contacts[-1]
                due_now = (today >= row.due_day + gap and today >= first_day + gap
                           and not (last.result == "call_back" and last.call_back_day and last.call_back_day >= today))
            else:
                due_now = False
            if not due_now:
                continue
            reason = _can_message(session, row, now)
            if reason is not None:
                counts["waiting"] += reason == "recall_outside_hours"
                continue
            try:
                _queue(session, row, now, None)
            except Conflict:
                break  # no ZNS template for this spa: nothing to send for anyone
            counts["queued"] += 1
    return counts


# ------------------------------------------------------------------ results

def results(session: Session, ctx: TenantContext, branch_id: str, start: date, end: date) -> dict:
    """Customers reached in the period (first contact of a due day in it), and who booked / came afterwards."""
    ctx = permissions.require(session, ctx, "recalls.results")
    branch = load_branch(session, ctx, branch_id)
    if end < start or (end - start).days > 366:
        raise InvalidRequest("Pick at most one year", code="invalid_range")
    lo, _ = timeutil.day_bounds(start, branch.timezone)
    _, hi = timeutil.day_bounds(end, branch.timezone)
    contacts = session.execute(select(RecallContact).where(
        RecallContact.branch_id == branch.id, RecallContact.created_at >= lo, RecallContact.created_at < hi,
        RecallContact.result != "skipped").order_by(RecallContact.created_at)).scalars().all()
    first: dict[tuple[str, str, date], RecallContact] = {}
    methods: dict[tuple[str, str, date], set[str]] = defaultdict(set)
    for c in contacts:
        key = (c.customer_id, c.rule_id, c.due_day)
        first.setdefault(key, c)
        methods[key].add(c.method)
    totals = {"reached": 0, "booked": 0, "came": 0, "revenue_vnd": 0}
    by_method: dict[str, dict[str, int]] = defaultdict(lambda: {"reached": 0, "booked": 0, "came": 0})
    rule_names = dict(session.execute(select(RecallRule.id, RecallRule.name).where(
        RecallRule.organization_id == ctx.organization_id)).all())
    by_rule: dict[str, dict] = {}
    for key, c in first.items():
        bookings_ = session.execute(select(Booking).where(
            Booking.customer_id == c.customer_id, Booking.created_at >= c.created_at,
            Booking.status.in_((*ACTIVE_STATUSES, "completed", "no_show")))).scalars().all()
        booked = bool(bookings_)
        done = [b for b in bookings_ if b.status == "completed"]
        mix = "call" if "call" in methods[key] else ("zns" if "zns" in methods[key] else "desk")
        rule = by_rule.setdefault(c.rule_id, {"rule_id": c.rule_id, "name": rule_names.get(c.rule_id, ""),
                                              "reached": 0, "booked": 0, "came": 0})
        for bucket in (totals, by_method[mix], rule):
            bucket["reached"] += 1
            bucket["booked"] += booked
            bucket["came"] += bool(done)
        totals["revenue_vnd"] += sum(b.charged_vnd if b.charged_vnd is not None else b.price_vnd for b in done)
    rate = lambda part, whole: round(part * 100 / whole, 1) if whole else None  # noqa: E731
    return {**totals, "booked_pct": rate(totals["booked"], totals["reached"]), "came_pct": rate(totals["came"], totals["reached"]),
            "by_method": [{"method": m, **v, "booked_pct": rate(v["booked"], v["reached"])} for m, v in sorted(by_method.items())],
            "by_rule": sorted(by_rule.values(), key=lambda r: -r["reached"]),
            "due_next_30": sum(1 for r in due_list(session, ctx.organization_id, branch_id=branch.id)
                               if r.state in ("due", "contacted"))}


def report_facts(session: Session, organization_id: str, branch_id: str, today: date) -> dict:
    """For the evening report: customers due within 7 days or overdue, still to contact."""
    rows = due_list(session, organization_id, branch_id=branch_id, today=today, horizon=7)
    todo = [r for r in rows if r.state in ("due", "contacted")]
    return {"to_contact": sum(r.state == "due" for r in todo), "waiting_after_contact": sum(r.state == "contacted" for r in todo),
            "no_consent": sum(r.state == "no_consent" for r in rows)}


assert set(RESULT_TEXT) == set(CONTACT_RESULTS)
