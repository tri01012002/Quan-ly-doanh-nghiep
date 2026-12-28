"""Dịch vụ khách hàng: every service a customer is to have or has had, one line each, for whoever does the work.

The lines are those of the customers' plans (services.finance) and the visits of the calendar (services.bookings); this
module only puts them in one list and lets the performer add, correct and finish their own. The rules stay there: a
technician adds under their own name at the price list's price, to a plan the customer still has to confirm; what is
done, paid or closed is not edited; finishing a line records the visit, so commission follows the spa's policy."""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Booking, ConfigChange, Customer, Employee, Service, TreatmentPlan, TreatmentPlanItem
from spa.services import audit, bookings, finance, permissions, sales_book
from spa.services import customers as customer_records
from spa.tenancy import TenantContext, load_branch

PLAN_TITLE = "Dịch vụ phát sinh"
STATE_LABELS = {"proposed": "Chờ khách xác nhận", "planned": "Chờ làm", "in_progress": "Đang làm", "done": "Hoàn thành",
                "cancelled": "Đã hủy", "booked": "Đã hẹn"}
NOTE_FIELDS = {"work_note": "Ghi chú thực hiện", "result_note": "Kết quả"}
FIELD_LABELS = {**NOTE_FIELDS, "service": "Dịch vụ", "quantity": "Số lượng", "performer": "Người thực hiện",
                "description": "Mô tả", "status": "Trạng thái", "price": "Đơn giá", "started": "Bắt đầu làm"}


def _state(item: TreatmentPlanItem, plan: TreatmentPlan) -> str:
    if item.status in ("done", "cancelled"):
        return item.status
    if plan.status == "draft":
        return "proposed"
    return "in_progress" if item.started_at else "planned"


def _sees_money(session: Session, ctx: TenantContext) -> bool:
    return permissions.has_any(session, ctx, "customer_services.price", "payments.view", "reports.accounting")


def _in_reach(session: Session, ctx: TenantContext):
    """SQL condition on plan lines: the customers the account serves, or the lines of the people it covers."""
    reach = permissions.people(session, ctx, "customer_services")
    if reach.everyone:
        return ctx.only(TreatmentPlan.branch_id)
    ids = sorted(reach.employee_ids or ())
    mine = or_(TreatmentPlanItem.employee_id.in_(ids), TreatmentPlan.doctor_employee_id.in_(ids),
               TreatmentPlanItem.added_by_user_id == ctx.user_id)
    if reach.kind == "assigned":
        mine = or_(mine, TreatmentPlan.customer_id.in_(select(Customer.id).where(customer_records.visible_condition(session, ctx))))
    return mine & ctx.only(TreatmentPlan.branch_id)


def _may(session: Session, ctx: TenantContext, key: str, plan: TreatmentPlan, item: TreatmentPlanItem) -> bool:
    if not permissions.has(session, ctx, key):
        return False
    try:
        finance.check_reach(session, ctx, plan, item, permissions.PERMISSIONS[key].action)
    except Exception:  # noqa: BLE001  (any refusal: not theirs)
        return False
    return True


def _line_out(session: Session, ctx: TenantContext, rows: list[tuple[TreatmentPlanItem, TreatmentPlan]]) -> list[dict]:
    services = {s.id: s for s in session.execute(select(Service).where(
        Service.id.in_({i.service_id for i, _ in rows}))).scalars()} if rows else {}
    people = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({i.employee_id for i, _ in rows if i.employee_id}))).all()) if rows else {}
    names = customer_records.names(session, ctx, {p.customer_id for _, p in rows})
    money, out = _sees_money(session, ctx), []
    for item, plan in rows:
        state = _state(item, plan)
        open_ = item.status == "planned" and plan.status in ("draft", "accepted")
        edit = _may(session, ctx, "customer_services.edit", plan, item)
        notes = item.status != "cancelled" and _may(session, ctx, "sessions.edit", plan, item)
        charge = plan.status == "draft" or permissions.has(session, ctx, "customer_services.confirm")
        out.append({
            "id": item.id, "kind": "line", "customer_id": plan.customer_id, "customer_name": names.get(plan.customer_id),
            "branch_id": plan.branch_id, "service_id": item.service_id,
            "service_name": services[item.service_id].name if item.service_id in services else item.description,
            "description": item.description, "quantity": item.quantity, "price_vnd": item.unit_price_vnd,
            "amount_vnd": item.amount_vnd if money or state == "proposed" else None,
            "employee_id": item.employee_id, "employee_name": people.get(item.employee_id), "state": state,
            "state_label": STATE_LABELS[state], "at": item.done_at or item.started_at or plan.created_at,
            "started_at": item.started_at, "done_at": item.done_at, "work_note": item.work_note, "result_note": item.result_note,
            "plan_id": plan.id, "plan_title": plan.title,
            "can": {"edit": open_ and edit, "charge": open_ and edit and charge, "notes": notes,
                    "start": open_ and plan.status == "accepted" and item.started_at is None and notes,
                    "complete": open_ and plan.status == "accepted" and _may(session, ctx, "sessions.complete", plan, item),
                    "confirm": state == "proposed" and permissions.has(session, ctx, "customer_services.confirm"),
                    "cancel": open_ and edit and (permissions.has(session, ctx, "customer_services.cancel") or (
                        plan.status == "draft" and item.added_by_user_id == ctx.user_id)),
                    "performer": open_ and edit and permissions.has(session, ctx, "customer_services.performer")},
        })
    return out


def _visits(session: Session, ctx: TenantContext, branch_id: str, days: int, customer_id: str | None) -> list[dict]:
    """The visits of the calendar that are not a line of a plan."""
    if not permissions.has(session, ctx, "bookings.view"):
        return []
    linked = select(TreatmentPlanItem.booking_id).where(TreatmentPlanItem.booking_id.is_not(None))
    since = timeutil.now() - timedelta(days=days)
    query = select(Booking).where(Booking.organization_id == ctx.organization_id, Booking.branch_id == branch_id,
                                  Booking.status.in_(("confirmed", "checked_in", "completed")), Booking.start_at >= since,
                                  Booking.start_at <= timeutil.now() + timedelta(days=31), Booking.id.not_in(linked),
                                  bookings.own_bookings(session, ctx))
    if customer_id:
        query = query.where(Booking.customer_id == customer_id)
    rows = list(session.execute(query.order_by(Booking.start_at.desc()).limit(300)).scalars())
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({b.service_id for b in rows}))).all()) if rows else {}
    people = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({b.employee_id for b in rows}))).all()) if rows else {}
    names = customer_records.names(session, ctx, {b.customer_id for b in rows})
    states = {"confirmed": "booked", "checked_in": "in_progress", "completed": "done"}
    may_edit = permissions.has(session, ctx, "sessions.edit")
    everyone = permissions.people(session, ctx, "customer_services", "edit")
    return [{
        "id": b.id, "kind": "visit", "customer_id": b.customer_id, "customer_name": names.get(b.customer_id),
        "branch_id": b.branch_id, "service_id": b.service_id, "service_name": services.get(b.service_id), "description": None,
        "quantity": 1, "price_vnd": b.price_vnd, "amount_vnd": None, "employee_id": b.employee_id,
        "employee_name": people.get(b.employee_id), "state": states[b.status], "state_label": STATE_LABELS[states[b.status]],
        "at": b.start_at, "started_at": None, "done_at": b.end_at if b.status == "completed" else None,
        "work_note": b.work_note, "result_note": b.result_note, "plan_id": None, "plan_title": None,
        "can": {"notes": may_edit and b.status != "confirmed" and everyone.covers(b.employee_id, b.branch_id),
                "complete": b.status == "checked_in" and permissions.has(session, ctx, "sessions.complete")
                and (b.employee_id == ctx.employee_id or permissions.has(session, ctx, "revenue.record"))},
    } for b in rows]


def listing(session: Session, ctx: TenantContext, *, branch_id: str, state: str | None = None, customer_id: str | None = None,
            q: str | None = None, days: int = 60) -> dict:
    """Open lines, and what was done in the last ``days`` days, of the people and customers in scope."""
    ctx = permissions.require(session, ctx, "customer_services.view")
    load_branch(session, ctx, branch_id)
    days = max(1, min(days, 366))
    since = timeutil.now() - timedelta(days=days)
    query = select(TreatmentPlanItem, TreatmentPlan).join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
        TreatmentPlan.organization_id == ctx.organization_id, TreatmentPlan.branch_id == branch_id,
        _in_reach(session, ctx),
        or_((TreatmentPlanItem.status == "planned") & TreatmentPlan.status.in_(("draft", "accepted")),
            TreatmentPlanItem.done_at >= since,
            (TreatmentPlanItem.status == "cancelled") & (TreatmentPlan.created_at >= since)))
    if customer_id:
        query = query.where(TreatmentPlan.customer_id == customer_id)
    lines = [(i, p) for i, p in session.execute(query.order_by(TreatmentPlan.created_at.desc()).limit(500)).all()]
    rows = _line_out(session, ctx, lines) + _visits(session, ctx, branch_id, days, customer_id)
    if q:
        needle = q.strip().casefold()
        rows = [r for r in rows if needle in (r["customer_name"] or "").casefold() or needle in (r["service_name"] or "").casefold()]
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    if state:
        rows = [r for r in rows if r["state"] == state]
    rows.sort(key=lambda r: r["at"], reverse=True)
    return {"rows": rows[:500], "counts": counts, "states": STATE_LABELS,
            "can_add": permissions.has(session, ctx, "customer_services.add"),
            "can_choose_performer": permissions.has(session, ctx, "customer_services.performer")}


def customers_to_serve(session: Session, ctx: TenantContext, q: str | None = None) -> list[dict]:
    """Whom a service can be added for: the customers the account sees (a technician: those given to or served by them)."""
    ctx = permissions.require(session, ctx, "customer_services.add")
    query = select(Customer).where(customer_records.visible_condition(session, ctx))
    if q and q.strip():
        query = query.where(or_(Customer.full_name.ilike(f"%{q.strip()}%"), Customer.code.ilike(f"%{q.strip()}%")))
    return [{"id": c.id, "full_name": c.full_name, "code": c.code}
            for c in session.execute(query.order_by(Customer.full_name).limit(30)).scalars()]


def add(session: Session, ctx: TenantContext, *, customer_id: str, service_id: str, branch_id: str | None = None,
        quantity: int = 1, employee_id: str | None = None, description: str | None = None,
        work_note: str | None = None) -> dict:
    """Add a service for a customer. It goes to a plan waiting for the customer's yes, whoever adds it: nothing is owed
    before it is confirmed, and no money is recorded here."""
    ctx = permissions.require(session, ctx, "customer_services.add")
    customer = customer_records.get_customer(session, ctx, customer_id)
    if not customer_records.can_serve(session, ctx, customer.id):
        raise NotFound("Customer not found", code="customer_not_yours")
    if branch_id is None:
        me = session.get(Employee, ctx.employee_id) if ctx.employee_id else None
        branch_id = ctx.branch_id or (me.branch_id if me else None) or customer.branch_id
    if branch_id is None:
        raise InvalidRequest("Choose the branch", code="branch_required")
    load_branch(session, ctx, branch_id)
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id or not service.is_active:
        raise NotFound("Service not found")
    raw = {"service_id": service.id, "quantity": quantity, "employee_id": employee_id, "description": description}
    plan = session.execute(select(TreatmentPlan).where(
        TreatmentPlan.customer_id == customer.id, TreatmentPlan.branch_id == branch_id, TreatmentPlan.status == "draft",
        TreatmentPlan.title == PLAN_TITLE, TreatmentPlan.created_by_user_id == ctx.user_id, TreatmentPlan.sent_at.is_(None))
        .order_by(TreatmentPlan.created_at.desc()).limit(1)).scalar_one_or_none()
    if plan is not None:
        item = finance.add_item(session, ctx, plan.id, raw)
    else:
        plan = finance.create_plan(session, ctx, branch_id=branch_id, customer_id=customer.id, title=PLAN_TITLE, items=[raw])
        item = session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id == plan.id)).scalars().one()
    item.work_note = (work_note or "").strip() or None
    _note(session, ctx, item, plan, {"service": [None, service.name], "quantity": [None, quantity],
                                     "performer": [None, _name(session, item.employee_id)], "price": [None, item.unit_price_vnd]})
    from spa.services import notifications  # noqa: PLC0415

    if not permissions.has(session, ctx, "customer_services.confirm"):
        notifications.send(session, ctx.organization_id, permissions.users_with(
            session, ctx.organization_id, "customer_services.confirm", branch_id), "approval",
            f"Dịch vụ phát sinh chờ xác nhận: {service.name}", f"Khách {customer.full_name} · {_name(session, ctx.employee_id) or ''} thêm",
            link="customer-services", skip=ctx.user_id)
    session.commit()
    return _line_out(session, ctx, [(item, plan)])[0]


def _name(session: Session, employee_id: str | None) -> str | None:
    employee = session.get(Employee, employee_id) if employee_id else None
    return employee.full_name if employee else None


def _note(session: Session, ctx: TenantContext, row, plan: TreatmentPlan | None, changes: dict) -> None:
    service = session.get(Service, row.service_id) if row.service_id else None
    customer = session.get(Customer, plan.customer_id if plan else row.customer_id)
    audit.note(session, ctx.organization_id, entity_type="customer_service", entity_id=row.id,
               label=f"{service.name if service else 'Dịch vụ'} · {customer.full_name}",
               branch_id=(plan or row).branch_id, changes=changes)


def update(session: Session, ctx: TenantContext, item_id: str, **fields) -> dict:
    """Correct a line of one's own (or in scope): service, quantity, description while it is open; notes and result also
    once it is done. Every change keeps what was there before."""
    item, plan = finance._item(session, ctx, item_id)
    before = {"service": _service_name(session, item), "quantity": item.quantity, "description": item.description,
              "performer": _name(session, item.employee_id), "price": item.unit_price_vnd, "work_note": item.work_note,
              "result_note": item.result_note, "started": bool(item.started_at)}
    main = {k: v for k, v in fields.items() if k in ("service_id", "quantity", "description", "employee_id")
            and (v is not None or k == "description")}
    main = {k: v for k, v in main.items() if v != getattr(item, k)}
    notes = {k: v for k, v in fields.items() if k in NOTE_FIELDS or k == "started"}
    if not main and not notes:
        permissions.require(session, ctx, "customer_services.edit", "sessions.edit")
    if main:
        permissions.require(session, ctx, "customer_services.edit")
        finance.check_reach(session, ctx, plan, item)
        if item.status != "planned" or plan.status not in ("draft", "accepted"):
            raise Conflict("Only a planned line can be changed", code="plan_item_locked")
        if "service_id" in main:
            finance.change_service(session, ctx, item, plan, main.pop("service_id"))
        if "employee_id" in main:
            permissions.require(session, ctx, "customer_services.performer")
            item.employee_id = finance.check_performer(session, ctx, main.pop("employee_id"), plan.branch_id)
        if main:
            finance.update_item(session, ctx, item.id, **main)
    if notes:
        permissions.require(session, ctx, "sessions.edit")
        finance.check_reach(session, ctx, plan, item)
        if item.status == "cancelled":
            raise Conflict("Only a planned line can be changed", code="plan_item_locked")
        for key in NOTE_FIELDS:
            if key in notes:
                setattr(item, key, (notes[key] or "").strip() or None)
        if notes.get("started") and item.started_at is None and item.status == "planned":
            if plan.status != "accepted":
                raise Conflict("The customer has not agreed yet", code="plan_not_accepted")
            item.started_at = timeutil.now()
            sales_book.sync(session, plan)
    after = {"service": _service_name(session, item), "quantity": item.quantity, "description": item.description,
             "performer": _name(session, item.employee_id), "price": item.unit_price_vnd, "work_note": item.work_note,
             "result_note": item.result_note, "started": bool(item.started_at)}
    _note(session, ctx, item, plan, {k: [before[k], after[k]] for k in after})
    session.commit()
    return _line_out(session, ctx, [(item, plan)])[0]


def _service_name(session: Session, item: TreatmentPlanItem) -> str | None:
    service = session.get(Service, item.service_id) if item.service_id else None
    return service.name if service else None


def visit_notes(session: Session, ctx: TenantContext, booking_id: str, **fields) -> dict:
    """What was done and how it went, on a visit of the calendar."""
    ctx = permissions.require(session, ctx, "sessions.edit")
    booking = session.get(Booking, booking_id)
    if booking is None or booking.organization_id != ctx.organization_id or not permissions.people(
            session, ctx, "customer_services", "edit").covers(booking.employee_id, booking.branch_id):
        raise NotFound("Booking not found")
    if booking.status not in ("checked_in", "completed"):
        raise Conflict("The visit has not started", code="not_started")
    changes = {}
    for key in NOTE_FIELDS:
        if key in fields:
            value = (fields[key] or "").strip() or None
            changes[key] = [getattr(booking, key), value]
            setattr(booking, key, value)
    _note(session, ctx, booking, None, changes)
    session.commit()
    return {"id": booking.id, "work_note": booking.work_note, "result_note": booking.result_note}


def complete(session: Session, ctx: TenantContext, item_id: str, *, work_note: str | None = None,
             result_note: str | None = None) -> dict:
    """The line is done: recorded as a visit by its performer (the signed-in technician for their own), at the line's
    price, so commission follows the policy in force. No payment is taken here."""
    ctx = permissions.require(session, ctx, "sessions.complete")
    item, plan = finance._item(session, ctx, item_id)
    finance.check_reach(session, ctx, plan, item, "confirm")
    performer = item.employee_id if permissions.has(session, ctx, "customer_services.performer") else ctx.employee_id
    if performer is None:
        raise InvalidRequest("Choose who did the service", code="performer_required")
    finance.check_usable(session, item, plan)
    before = {k: getattr(item, k) for k in NOTE_FIELDS}
    for key, value in (("work_note", work_note), ("result_note", result_note)):
        if value is not None:
            setattr(item, key, value.strip() or None)
    _note(session, ctx, item, plan, {"status": [STATE_LABELS[_state(item, plan)], STATE_LABELS["done"]],
                                     **{k: [before[k], getattr(item, k)] for k in NOTE_FIELDS}})
    bookings.record_done(session, ctx, branch_id=plan.branch_id, customer_id=plan.customer_id, employee_id=performer,
                         plan_item_id=item.id, idempotency_key=f"line:{item.id}:{timeutil.now().timestamp()}")
    return _line_out(session, ctx, [(item, plan)])[0]


def history(session: Session, ctx: TenantContext, row_id: str) -> list[dict]:
    """Who changed what on this service, before and after; for whoever may open it."""
    ctx = permissions.require(session, ctx, "customer_services.view")
    booking = session.get(Booking, row_id)
    if booking is not None:
        if booking.organization_id != ctx.organization_id or not bookings.sees_booking(session, ctx, booking):
            raise NotFound("Booking not found")
    elif session.execute(select(TreatmentPlanItem.id).join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
            TreatmentPlanItem.id == row_id, TreatmentPlan.organization_id == ctx.organization_id,
            _in_reach(session, ctx))).first() is None:
        raise NotFound("Plan item not found", code="plan_item_not_found")
    rows = session.execute(select(ConfigChange).where(
        ConfigChange.organization_id == ctx.organization_id, ConfigChange.entity_type == "customer_service",
        ConfigChange.entity_id == row_id).order_by(ConfigChange.id.desc()).limit(200)).scalars()
    return [{"id": r.id, "at": r.created_at, "actor": r.actor_name, "changes": [
        {"label": FIELD_LABELS.get(k, k), "before": b, "after": a} for k, (b, a) in json.loads(r.changes_json or "{}").items()]}
        for r in rows]
