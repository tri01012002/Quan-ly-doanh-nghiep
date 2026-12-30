"""Money coming in: treatment plans, payments and refunds with receipt numbers, customer balances,
installments and overdue amounts, and closing the cash drawer.

What a customer owes = completed bookings that are not part of a plan (their charged amount, or list
price) + plan items marked done − payments + refunds. Negative means they paid in advance (deposit).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    CashClosing,
    Customer,
    DiscountRequest,
    DocumentCounter,
    Employee,
    Expense,
    Organization,
    Payment,
    PlanInstallment,
    RefundRequest,
    Service,
    TreatmentPlan,
    TreatmentPlanItem,
    TreatmentPlanVersion,
    User,
)
from spa.models.finance import PAYMENT_METHODS, PAYMENT_PURPOSES, PURPOSE_LABELS
from spa.services import business_models
from spa.services import commissions, periods, permissions, sales_book, workplaces
from spa.services import customers as customer_records
from spa.services.bookings import _event
from spa.tenancy import TenantContext, load_branch

# Taking money, receipts, the cash drawer: permission "payments.collect" (Cấu hình > Phân quyền; by default the
# cashier, accountants and the owner). Refunds: "refunds.request" and "refunds.approve".
# Quotes and plans: "customer_services.*", and "customer_services.price" for a price other than the list's. Whose:
# the data scope "customer_services" (a technician: only the lines they look after).
# Staff may give up to this discount on a plan line; more needs the owner or a manager.
FREE_DISCOUNT_PCT = 10
MAX_AMOUNT = commissions.MAX_AMOUNT
MAX_ITEMS = 50


# ------------------------------------------------------------------ helpers


def _require_viewer(session: Session, ctx: TenantContext) -> TenantContext:
    """Plans, quotes and a customer's account (what is owed, paid, receipts): whoever works on customers' services, and
    whoever takes the money or records revenue (Excel nghiệp vụ kế toán: Thu ngân "Thu tiền", "Tạo phiếu thu" Có)."""
    return permissions.require(session, ctx, "customer_services.view", "payments.collect", "revenue.record")


def check_reach(session: Session, ctx: TenantContext, plan: TreatmentPlan, item: TreatmentPlanItem | None = None,
                action: str = "edit") -> None:
    """Whether the account's data scope covers this plan, or this line of it, for changing."""
    reach = permissions.people(session, ctx, "customer_services", action)
    if reach.everyone and (reach.branch_ids is None or plan.branch_id in reach.branch_ids):
        return
    if reach.kind in ("performed", "team", "department"):
        ids = reach.employee_ids or frozenset()
        mine = item is not None and (item.employee_id in ids or (
            item.employee_id is None and item.added_by_user_id == ctx.user_id))
        if not (mine or plan.doctor_employee_id in ids or (item is None and plan.created_by_user_id == ctx.user_id)):
            raise Forbidden("You can only change the services you look after yourself", code="not_your_service")
    if not customer_records.can_serve(session, ctx, plan.customer_id):
        raise NotFound("Customer not found", code="customer_not_yours")


def _check_charge(session: Session, ctx: TenantContext, plan: TreatmentPlan) -> None:
    """What a customer already agreed to pay only changes through someone who may confirm it with them."""
    if plan.status != "draft" and not permissions.has(session, ctx, "customer_services.confirm"):
        raise Conflict("The customer already agreed to this plan: add the service to a new one, to be confirmed",
                       code="service_needs_confirmation")


def _money(value: int | None, code: str = "invalid_amount", *, positive: bool = True) -> int:
    if value is None or not (1 if positive else 0) <= value <= MAX_AMOUNT:
        raise InvalidRequest("Amount out of range", code=code)
    return value


def _clean(text: str | None, limit: int) -> str | None:
    text = (text or "").strip()
    return text[:limit] or None


def _plan(session: Session, ctx: TenantContext, plan_id: str) -> TreatmentPlan:
    plan = session.get(TreatmentPlan, plan_id)
    if plan is None or plan.organization_id != ctx.organization_id:
        raise NotFound("Treatment plan not found", code="plan_not_found")
    ctx.check_branch(plan.branch_id)
    customer_records.check_served(session, ctx, plan.customer_id)
    return plan


def _item(session: Session, ctx: TenantContext, item_id: str) -> tuple[TreatmentPlanItem, TreatmentPlan]:
    item = session.get(TreatmentPlanItem, item_id)
    if item is None:
        raise NotFound("Plan item not found", code="plan_item_not_found")
    return item, _plan(session, ctx, item.plan_id)


def _customer(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or customer.deleted_at is not None:
        raise NotFound("Customer not found")
    return customer


def _check_sees(session: Session, ctx: TenantContext, customer_id: str) -> None:
    if not customer_records.can_serve(session, ctx, customer_id):
        raise NotFound("Customer not found", code="customer_not_yours")


def _employee(session: Session, ctx: TenantContext, employee_id: str | None) -> Employee | None:
    if employee_id is None:
        return None
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    return employee


def _next_number(session: Session, organization_id: str, doc_type: str, year: int) -> str:
    counter = session.execute(select(DocumentCounter).where(
        DocumentCounter.organization_id == organization_id, DocumentCounter.doc_type == doc_type,
        DocumentCounter.year == year).with_for_update()).scalar_one_or_none()
    if counter is None:
        counter = DocumentCounter(organization_id=organization_id, doc_type=doc_type, year=year, last_number=0)
        session.add(counter)
    counter.last_number += 1
    return f"{doc_type}{year}-{counter.last_number:05d}"


_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_GROUPS = ["", " nghìn", " triệu", " tỷ", " nghìn tỷ", " triệu tỷ"]


def _three(n: int, full: bool) -> str:
    """0 < n < 1000; ``full``: not the leading group, so "không trăm" / "linh" are spelled out."""
    hundreds, tens, units = n // 100, n // 10 % 10, n % 10
    words = []
    if hundreds or full:
        words.append(f"{_DIGITS[hundreds]} trăm")
    if tens == 0:
        if units and words:
            words.append("linh")
    elif tens == 1:
        words.append("mười")
    else:
        words.append(f"{_DIGITS[tens]} mươi")
    if units:
        if units == 1 and tens >= 2:
            words.append("mốt")
        elif units == 5 and tens >= 1:
            words.append("lăm")
        elif units == 4 and tens >= 2:
            words.append("tư")
        else:
            words.append(_DIGITS[units])
    return " ".join(words)


def amount_in_words(amount: int) -> str:
    """1_250_000 -> "Một triệu hai trăm năm mươi nghìn đồng" (as written on Vietnamese receipts)."""
    if amount == 0:
        return "Không đồng"
    groups = []
    while amount:
        groups.append(amount % 1000)
        amount //= 1000
    parts = []
    for index in range(len(groups) - 1, -1, -1):
        if groups[index]:
            parts.append(_three(groups[index], full=index != len(groups) - 1) + _GROUPS[index])
    text = " ".join(parts) + " đồng"
    return text[0].upper() + text[1:]


# ------------------------------------------------------------------ balances


def _linked_bookings():
    return select(TreatmentPlanItem.booking_id).where(TreatmentPlanItem.booking_id.is_not(None))


def balances(session: Session, organization_id: str, customer_ids: list[str] | None = None) -> dict[str, dict]:
    """{customer_id: {"charged", "paid", "balance"}} over the whole spa (a customer owes the spa, not a branch)."""
    out: dict[str, dict] = defaultdict(lambda: {"charged": 0, "paid": 0})
    booking_q = (select(Booking.customer_id, func.sum(func.coalesce(Booking.charged_vnd, Booking.price_vnd)))
                 .where(Booking.organization_id == organization_id, Booking.status == "completed",
                        Booking.id.not_in(_linked_bookings())).group_by(Booking.customer_id))
    item_q = (select(TreatmentPlan.customer_id,
                     func.sum(TreatmentPlanItem.unit_price_vnd * TreatmentPlanItem.quantity
                              - TreatmentPlanItem.discount_vnd))
              .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id)
              .where(TreatmentPlan.organization_id == organization_id, TreatmentPlanItem.status == "done")
              .group_by(TreatmentPlan.customer_id))
    paid_q = (select(Payment.customer_id, Payment.kind, func.sum(Payment.amount_vnd))
              .where(Payment.organization_id == organization_id, Payment.voided_at.is_(None))
              .group_by(Payment.customer_id, Payment.kind))
    if customer_ids is not None:
        booking_q = booking_q.where(Booking.customer_id.in_(customer_ids))
        item_q = item_q.where(TreatmentPlan.customer_id.in_(customer_ids))
        paid_q = paid_q.where(Payment.customer_id.in_(customer_ids))
    for cid, amount in session.execute(booking_q):
        out[cid]["charged"] += int(amount or 0)
    for cid, amount in session.execute(item_q):
        out[cid]["charged"] += int(amount or 0)
    for cid, kind, amount in session.execute(paid_q):
        out[cid]["paid"] += int(amount or 0) * (1 if kind == "payment" else -1)
    for row in out.values():
        row["balance"] = row["charged"] - row["paid"]
    return dict(out)


def _plan_paid(session: Session, plan_ids: list[str]) -> dict[str, int]:
    paid: dict[str, int] = defaultdict(int)
    if plan_ids:
        for pid, kind, amount in session.execute(
                select(Payment.plan_id, Payment.kind, func.sum(Payment.amount_vnd))
                .where(Payment.plan_id.in_(plan_ids), Payment.voided_at.is_(None))
                .group_by(Payment.plan_id, Payment.kind)):
            paid[pid] += int(amount or 0) * (1 if kind == "payment" else -1)
    return paid


def plan_figures(plan: TreatmentPlan, items: list[TreatmentPlanItem], installments: list[PlanInstallment],
                 paid: int, today: date) -> dict:
    """Value, done, paid, remaining and overdue of one plan. With a schedule, what is due by today is the
    installments up to today; without one, the customer pays as the work is done."""
    value = sum(i.amount_vnd for i in items if i.status != "cancelled")
    done = sum(i.amount_vnd for i in items if i.status == "done")
    if plan.status in ("draft", "cancelled"):
        due = 0
    elif installments:
        due = sum(i.amount_vnd for i in installments if i.due_day <= today)
    else:
        due = done
    upcoming = [i for i in sorted(installments, key=lambda i: i.due_day) if i.due_day > today]
    scheduled = sum(i.amount_vnd for i in installments)
    return {
        "value_vnd": value, "done_vnd": done, "paid_vnd": paid, "remaining_vnd": value - paid,
        "due_vnd": due, "overdue_vnd": max(0, due - paid),
        "next_due": {"day": upcoming[0].due_day, "amount_vnd": upcoming[0].amount_vnd} if upcoming else None,
        "schedule_mismatch": bool(installments) and scheduled != value and plan.status != "cancelled",
    }


def _plans_for(session: Session, plans: list[TreatmentPlan], today: date) -> dict[str, dict]:
    ids = [p.id for p in plans]
    items: dict[str, list] = defaultdict(list)
    inst: dict[str, list] = defaultdict(list)
    if ids:
        for i in session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id.in_(ids))
                                 .order_by(TreatmentPlanItem.sort_order)).scalars():
            items[i.plan_id].append(i)
        for i in session.execute(select(PlanInstallment).where(PlanInstallment.plan_id.in_(ids))
                                 .order_by(PlanInstallment.due_day)).scalars():
            inst[i.plan_id].append(i)
    paid = _plan_paid(session, ids)
    versions: dict[str, list] = defaultdict(list)
    if ids:
        for v in session.execute(select(TreatmentPlanVersion).where(TreatmentPlanVersion.plan_id.in_(ids))
                                 .order_by(TreatmentPlanVersion.version)).scalars():
            versions[v.plan_id].append({"version": v.version, "reason": v.reason, "total_vnd": v.total_vnd,
                                        "created_at": v.created_at, "valid_until": v.valid_until})
    discounts = _last_discounts(session, [i.id for p in items.values() for i in p])
    users = _user_names(session, {r.requested_by_user_id for r in discounts.values()}
                        | {r.decided_by_user_id for r in discounts.values()})
    decided = {item_id: {
        "id": r.id, "status": r.status, "discount_vnd": r.discount_vnd, "reason": r.reason,
        "requested_by": users.get(r.requested_by_user_id), "decided_by": users.get(r.decided_by_user_id),
        "decided_at": r.decided_at, "decision_note": r.decision_note} for item_id, r in discounts.items()}
    return {p.id: {"discounts": decided, "items": items[p.id], "installments": inst[p.id], "versions": versions[p.id],
                   "quote_state": quote_state(p, today),
                   "figures": plan_figures(p, items[p.id], inst[p.id], paid[p.id], today)} for p in plans}


# ------------------------------------------------------------------ treatment plans


def _new_item(session: Session, ctx: TenantContext, raw: dict, order: int, branch_id: str) -> TreatmentPlanItem:
    service = session.get(Service, raw.get("service_id"))
    if service is None or service.organization_id != ctx.organization_id:
        raise NotFound("Service not found")
    business_models.check_service_at_branch(session.get(Branch, branch_id), service)
    item = TreatmentPlanItem(service_id=service.id, sort_order=order, added_by_user_id=ctx.user_id, status="planned",
                             quantity=1, discount_vnd=0)
    item.unit_price_vnd = service.price_vnd
    item.employee_id = check_performer(session, ctx, raw.get("employee_id"), branch_id)
    _set_item_fields(session, ctx, item, {k: v for k, v in raw.items() if v is not None})
    return item


def check_performer(session: Session, ctx: TenantContext, employee_id: str | None, branch_id: str) -> str | None:
    """Who looks after a planned service. Someone who may not choose the performer is it themselves."""
    if not permissions.has(session, ctx, "customer_services.performer"):
        if employee_id not in (None, ctx.employee_id):
            raise permissions.refuse("customer_services.performer")
        return ctx.employee_id
    employee = _employee(session, ctx, employee_id)
    if employee is not None and (not employee.is_active or branch_id not in workplaces.all_of(session, employee)
                                 or employee.department == "collaborator"):
        raise InvalidRequest("This person does not work at the branch", code="performer_other_branch")
    return employee.id if employee else None


CHARGE_FIELDS = ("quantity", "unit_price_vnd", "discount_vnd")


def _check_unit_price(session: Session, ctx: TenantContext, item: TreatmentPlanItem, before: int) -> None:
    """A lower unit price is a discount under another name, one the free limit would not see: only who approves
    discounts lowers it. Everyone else gives the discount as a discount, or asks for it (``request_discount``)."""
    if item.unit_price_vnd < before and not permissions.has(session, ctx, "discounts.approve"):
        raise Forbidden(f"Không tự hạ đơn giá: giảm đến {FREE_DISCOUNT_PCT}% thì nhập ở ô giảm giá, hơn nữa thì gửi xin "
                        "duyệt giảm giá", code="unit_price_needs_manager")


def _set_item_fields(session: Session, ctx: TenantContext, item: TreatmentPlanItem, raw: dict) -> None:
    price_before = item.unit_price_vnd or 0  # of a new line: the price list's
    if any(raw.get(k) is not None and raw[k] != (getattr(item, k) or 0) for k in ("unit_price_vnd", "discount_vnd")):
        permissions.require(session, ctx, "customer_services.price")  # otherwise the price list applies
    if "quantity" in raw:
        if not 1 <= raw["quantity"] <= 100:
            raise InvalidRequest("Quantity must be 1 to 100", code="invalid_quantity")
        item.quantity = raw["quantity"]
    if "unit_price_vnd" in raw:
        item.unit_price_vnd = _money(raw["unit_price_vnd"], positive=False)
    if "discount_vnd" in raw:
        item.discount_vnd = raw["discount_vnd"] or 0
    if "tooth" in raw:
        item.tooth = _clean(raw["tooth"], 64)
    if "description" in raw:
        item.description = _clean(raw["description"], 200)
    item.discount_vnd = item.discount_vnd or 0
    gross = item.unit_price_vnd * (item.quantity or 1)
    if not 0 <= item.discount_vnd <= gross:
        raise InvalidRequest("Discount must be between 0 and the line amount", code="invalid_discount")
    # A line whose large discount a manager approved can still get a note or a tooth number from the staff.
    priced = {"quantity", "unit_price_vnd", "discount_vnd"} & raw.keys()
    if priced and item.discount_vnd * 100 > gross * FREE_DISCOUNT_PCT and not permissions.has(session, ctx, "discounts.approve"):
        raise Forbidden("A larger discount needs the owner or a manager", code="discount_needs_manager",
                        details={"max_pct": FREE_DISCOUNT_PCT})
    _check_unit_price(session, ctx, item, price_before)


# ------------------------------------------------------------------ discounts above the free limit


def _record_discount(session: Session, ctx: TenantContext, plan: TreatmentPlan, item: TreatmentPlanItem,
                     reason: str = "Quản lý giảm trực tiếp") -> None:
    """A manager gave a large discount themself: kept as an approved decision, so every large discount on a quote
    shows who allowed it. The same figures are not recorded twice."""
    gross = item.unit_price_vnd * item.quantity
    if item.discount_vnd <= 0 or item.discount_vnd * 100 <= gross * FREE_DISCOUNT_PCT:
        return
    last = _last_discounts(session, [item.id]).get(item.id)
    if last is not None and last.status == "approved" and (last.gross_vnd, last.discount_vnd) == (gross, item.discount_vnd):
        return
    now, user = timeutil.now(), ctx.user_id if ctx.user_id not in (None, "system") else None
    session.add(DiscountRequest(organization_id=plan.organization_id, branch_id=plan.branch_id, plan_id=plan.id,
                                item_id=item.id, gross_vnd=gross, discount_vnd=item.discount_vnd, reason=reason,
                                status="approved", requested_by_user_id=user, decided_by_user_id=user, decided_at=now))


def _last_discounts(session: Session, item_ids: list[str]) -> dict[str, DiscountRequest]:
    if not item_ids:
        return {}
    rows = session.execute(select(DiscountRequest).where(DiscountRequest.item_id.in_(item_ids))
                           .order_by(DiscountRequest.requested_at)).scalars()
    return {r.item_id: r for r in rows}


def request_discount(session: Session, ctx: TenantContext, item_id: str, *, discount_vnd: int, reason: str) -> dict:
    """Staff ask for more than the free limit on a quote line. The line keeps its price until a manager agrees."""
    ctx = permissions.require(session, ctx, "discounts.request")
    item, plan = _item(session, ctx, item_id)
    check_reach(session, ctx, plan, item)
    if item.status != "planned" or plan.status in ("completed", "cancelled"):
        raise Conflict("Only a planned line can be changed", code="plan_item_locked")
    gross = item.unit_price_vnd * item.quantity
    if not 0 < discount_vnd <= gross:
        raise InvalidRequest("Discount must be between 0 and the line amount", code="invalid_discount")
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why the customer gets this discount", code="discount_reason_required")
    last = _last_discounts(session, [item.id]).get(item.id)
    if last is not None and last.status == "pending":
        raise Conflict("A request for this line is already waiting", code="discount_request_pending")
    row = DiscountRequest(organization_id=plan.organization_id, branch_id=plan.branch_id, plan_id=plan.id,
                          item_id=item.id, gross_vnd=gross, discount_vnd=discount_vnd, reason=reason, status="pending",
                          requested_by_user_id=ctx.user_id)
    session.add(row)
    session.flush()
    if permissions.has(session, ctx, "discounts.approve"):
        return decide_discount(session, ctx, row.id, approve=True, note=None)
    from spa.services import notifications  # noqa: PLC0415

    customer = session.get(Customer, plan.customer_id)
    notifications.send(
        session, plan.organization_id, permissions.users_with(session, plan.organization_id, "discounts.approve", plan.branch_id),
        "approval", f"Xin giảm {round(100 * discount_vnd / gross)}%: {plan.title}",
        f"Khách {customer.full_name} · giảm {_vnd(discount_vnd)} trên {_vnd(gross)} · {reason}",
        link="cashier?view=discounts", skip=ctx.user_id)
    session.commit()
    return _discount_rows(session, [row])[0]


def decide_discount(session: Session, ctx: TenantContext, request_id: str, *, approve: bool, note: str | None) -> dict:
    """The owner or a manager answers. Approving puts the discount on the line (a sent quote becomes a new version)."""
    ctx = permissions.require(session, ctx, "discounts.approve" if approve else "discounts.reject")
    row = session.get(DiscountRequest, request_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Discount request not found", code="discount_request_not_found")
    ctx.check_branch(row.branch_id)
    if row.status != "pending":
        raise Conflict("This request is already decided", code="discount_already_decided")
    note = _clean(note, 500)
    if not approve and not note:
        raise InvalidRequest("Say why it is refused", code="discount_reject_reason_required")
    item, plan = session.get(TreatmentPlanItem, row.item_id), session.get(TreatmentPlan, row.plan_id)
    if approve:
        if item.status != "planned" or plan.status in ("completed", "cancelled"):
            raise Conflict("Only a planned line can be changed", code="plan_item_locked")
        if item.unit_price_vnd * item.quantity != row.gross_vnd:
            raise Conflict("The line changed since the request", code="discount_line_changed")
        item.discount_vnd = row.discount_vnd
        _revise(plan)
        sales_book.sync(session, plan)
    row.status = "approved" if approve else "rejected"
    row.decided_by_user_id, row.decided_at, row.decision_note = ctx.user_id, timeutil.now(), note
    if row.requested_by_user_id != ctx.user_id:
        from spa.services import notifications  # noqa: PLC0415

        notifications.send(session, plan.organization_id, {row.requested_by_user_id}, "approval",
                           f"{'Đã duyệt' if approve else 'Không duyệt'} giảm giá: {plan.title}",
                           f"{_vnd(row.discount_vnd)}" + (f" · {note}" if note else ""), link=f"cashier/{plan.customer_id}")
    session.commit()
    return _discount_rows(session, [row])[0]


def _discount_rows(session: Session, rows: list[DiscountRequest]) -> list[dict]:
    plans = {p.id: p for p in session.execute(select(TreatmentPlan).where(
        TreatmentPlan.id.in_({r.plan_id for r in rows}))).scalars()} if rows else {}
    items = {i.id: i for i in session.execute(select(TreatmentPlanItem).where(
        TreatmentPlanItem.id.in_({r.item_id for r in rows}))).scalars()} if rows else {}
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({i.service_id for i in items.values()}))).all()) if items else {}
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({p.customer_id for p in plans.values()}))).all()) if plans else {}
    users = _user_names(session, {r.requested_by_user_id for r in rows} | {r.decided_by_user_id for r in rows})
    return [{
        "id": r.id, "plan_id": r.plan_id, "plan_title": plans[r.plan_id].title, "item_id": r.item_id,
        "service_name": services.get(items[r.item_id].service_id), "customer_id": plans[r.plan_id].customer_id,
        "customer_name": customers.get(plans[r.plan_id].customer_id), "gross_vnd": r.gross_vnd,
        "discount_vnd": r.discount_vnd, "pct": round(100 * r.discount_vnd / r.gross_vnd, 1), "reason": r.reason,
        "status": r.status, "requested_by": users.get(r.requested_by_user_id), "requested_at": r.requested_at,
        "decided_by": users.get(r.decided_by_user_id), "decided_at": r.decided_at, "decision_note": r.decision_note,
    } for r in rows]


def discount_requests(session: Session, ctx: TenantContext, branch_id: str, status: str | None = None) -> list[dict]:
    """Large discounts of a branch, waiting ones first: what was asked, by whom, and who decided."""
    ctx = _require_viewer(session, ctx)
    load_branch(session, ctx, branch_id)
    query = select(DiscountRequest).where(DiscountRequest.branch_id == branch_id)
    if status:
        query = query.where(DiscountRequest.status == status)
    rows = list(session.execute(query.order_by(DiscountRequest.requested_at.desc()).limit(300)).scalars())
    rows.sort(key=lambda r: r.status != "pending")
    out = _discount_rows(session, rows)
    hidden = customer_records.hidden_from(session, ctx, [r["customer_id"] for r in out])
    return [r for r in out if r["customer_id"] not in hidden]


def _check_second_doctor(session: Session, ctx: TenantContext, doctor_id: str | None, assistant_id: str | None) -> None:
    _employee(session, ctx, assistant_id)
    if assistant_id is not None and assistant_id == doctor_id:
        raise InvalidRequest("The main and the second doctor are two people", code="same_doctor_twice")


def create_plan(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str, title: str,
                items: list[dict], doctor_employee_id: str | None = None, note: str | None = None,
                assistant_employee_id: str | None = None, sales_by_stage: bool = False) -> TreatmentPlan:
    ctx = permissions.require(session, ctx, "customer_services.add")
    load_branch(session, ctx, branch_id)
    _customer(session, ctx, customer_id)
    _check_sees(session, ctx, customer_id)
    _employee(session, ctx, doctor_employee_id)
    _check_second_doctor(session, ctx, doctor_employee_id, assistant_employee_id)
    if not 1 <= len(items) <= MAX_ITEMS:
        raise InvalidRequest("A plan needs 1 to 50 lines", code="plan_items")
    title = _clean(title, 200)
    if not title:
        raise InvalidRequest("The plan needs a title", code="plan_title")
    plan = TreatmentPlan(organization_id=ctx.organization_id, branch_id=branch_id, customer_id=customer_id,
                         title=title, doctor_employee_id=doctor_employee_id, note=_clean(note, 2000),
                         assistant_employee_id=assistant_employee_id, sales_by_stage=sales_by_stage,
                         created_by_user_id=ctx.user_id, status="draft")
    session.add(plan)
    session.flush()
    for order, raw in enumerate(items):
        item = _new_item(session, ctx, raw, order, branch_id)
        item.plan_id = plan.id
        session.add(item)
        session.flush()
        _record_discount(session, ctx, plan, item)
    session.commit()
    return plan


def update_plan(session: Session, ctx: TenantContext, plan_id: str, **fields) -> TreatmentPlan:
    ctx = permissions.require(session, ctx, "customer_services.edit")
    plan = _plan(session, ctx, plan_id)
    check_reach(session, ctx, plan)
    if plan.status in ("completed", "cancelled"):
        raise Conflict("This plan is closed", code="plan_closed")
    if "title" in fields and fields["title"] is not None:
        title = _clean(fields["title"], 200)
        if not title:
            raise InvalidRequest("The plan needs a title", code="plan_title")
        plan.title = title
    if "doctor_employee_id" in fields:
        _employee(session, ctx, fields["doctor_employee_id"])
        plan.doctor_employee_id = fields["doctor_employee_id"]
    if "assistant_employee_id" in fields:
        plan.assistant_employee_id = fields["assistant_employee_id"]
    if {"doctor_employee_id", "assistant_employee_id"} & fields.keys():
        _check_second_doctor(session, ctx, plan.doctor_employee_id, plan.assistant_employee_id)
    if fields.get("sales_by_stage") is not None and fields["sales_by_stage"] != plan.sales_by_stage:
        if plan.status != "draft":
            raise Conflict("Sales already booked: choose this before the customer agrees", code="sales_mode_locked")
        plan.sales_by_stage = fields["sales_by_stage"]
    if "note" in fields:
        plan.note = _clean(fields["note"], 2000)
    if session.is_modified(plan):
        _revise(plan)
    if "expires_on" in fields and fields["expires_on"] != plan.expires_on:
        if not permissions.has(session, ctx, "packages.edit") and not permissions.has(session, ctx, "sessions.undo"):
            raise Forbidden("Only the owner or a manager can change a package's expiry", code="expiry_needs_manager")
        plan.expires_on = fields["expires_on"]
    session.commit()
    return plan


def add_item(session: Session, ctx: TenantContext, plan_id: str, raw: dict) -> TreatmentPlanItem:
    ctx = permissions.require(session, ctx, "customer_services.add")
    plan = _plan(session, ctx, plan_id)
    check_reach(session, ctx, plan)
    if plan.status in ("completed", "cancelled"):
        raise Conflict("This plan is closed", code="plan_closed")
    _check_charge(session, ctx, plan)
    count = session.execute(select(func.count()).select_from(TreatmentPlanItem)
                            .where(TreatmentPlanItem.plan_id == plan.id)).scalar_one()
    if count >= MAX_ITEMS:
        raise InvalidRequest("A plan has at most 50 lines", code="plan_items")
    item = _new_item(session, ctx, raw, count, plan.branch_id)
    item.plan_id = plan.id
    session.add(item)
    session.flush()
    _record_discount(session, ctx, plan, item)
    _revise(plan)
    sales_book.sync(session, plan)
    session.commit()
    return item


def update_item(session: Session, ctx: TenantContext, item_id: str, **fields) -> TreatmentPlanItem:
    ctx = permissions.require(session, ctx, "customer_services.edit")
    item, plan = _item(session, ctx, item_id)
    check_reach(session, ctx, plan, item)
    if item.status != "planned":
        raise Conflict("Only a planned line can be changed", code="plan_item_locked")
    if {k for k in CHARGE_FIELDS if fields.get(k) is not None and fields[k] != getattr(item, k)}:
        _check_charge(session, ctx, plan)
    _set_item_fields(session, ctx, item, {k: v for k, v in fields.items() if v is not None or k in ("tooth", "description")})
    if session.is_modified(item):
        _revise(plan)
        _record_discount(session, ctx, plan, item)
        sales_book.sync(session, plan)
    session.commit()
    return item


def change_service(session: Session, ctx: TenantContext, item: TreatmentPlanItem, plan: TreatmentPlan, service_id: str) -> None:
    """Another service on an open line, at its price in the price list (the discount given for the old one goes). The
    caller commits."""
    _check_charge(session, ctx, plan)
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id or not service.is_active:
        raise NotFound("Service not found")
    business_models.check_service_at_branch(session.get(Branch, plan.branch_id), service)
    item.service_id, item.unit_price_vnd, item.discount_vnd = service.id, service.price_vnd, 0
    _revise(plan)
    sales_book.sync(session, plan)


def cancel_item(session: Session, ctx: TenantContext, item_id: str) -> TreatmentPlanItem:
    ctx = permissions.require(session, ctx, "customer_services.cancel", "customer_services.edit")
    item, plan = _item(session, ctx, item_id)
    check_reach(session, ctx, plan, item)
    if not permissions.has(session, ctx, "customer_services.cancel") and not (
            plan.status == "draft" and item.added_by_user_id == ctx.user_id):
        raise permissions.refuse("customer_services.cancel")  # what they added themselves, while nobody confirmed it
    if item.status != "planned":
        raise Conflict("Only a planned line can be cancelled", code="plan_item_locked")
    item.status = "cancelled"
    _revise(plan)
    _refresh_status(session, plan)
    sales_book.sync(session, plan)
    session.commit()
    return item


def accept_plan(session: Session, ctx: TenantContext, plan_id: str) -> TreatmentPlan:
    """The customer agreed to the quote: payments can go against it and lines can be done."""
    ctx = permissions.require(session, ctx, "customer_services.confirm")
    plan = _plan(session, ctx, plan_id)
    check_reach(session, ctx, plan)
    if plan.status != "draft":
        raise Conflict("Only a quote can be accepted", code="plan_not_draft")
    if not session.execute(select(TreatmentPlanItem.id).where(TreatmentPlanItem.plan_id == plan.id,
                                                              TreatmentPlanItem.status == "planned")).first():
        raise InvalidRequest("The plan has no line to do", code="plan_items")
    plan.status = "accepted"
    plan.accepted_at = timeutil.now()
    session.flush()
    sales_book.sync(session, plan)
    version = _version_row(session, plan.id, plan.version) or _snapshot(session, ctx, plan, "accepted")
    plan.accepted_version = plan.version
    customer = session.get(Customer, plan.customer_id)
    customer_records.add_activity(session, ctx, customer, "quote",
                                  f"Khách chốt báo giá «{plan.title}» bản {plan.version}: {_vnd(version.total_vnd)}")
    customer_records.move_lead_status(session, ctx, customer, "booked",
                                      only_from=("new", "contacted", "follow_up", "declined"), why="chốt báo giá")
    session.commit()
    return plan


def cancel_plan(session: Session, ctx: TenantContext, plan_id: str, reason: str | None) -> TreatmentPlan:
    """A quote the customer declined, or treatment stopped. Work already done stays owed; lines not
    done are cancelled. Money paid stays on the customer's account (refund it separately if asked)."""
    plan = _plan(session, ctx, plan_id)
    ctx = permissions.require(session, ctx, "customer_services.cancel")
    check_reach(session, ctx, plan)
    if plan.status != "draft" and not permissions.has(session, ctx, "sessions.undo"):
        raise Forbidden("Stopping a treatment the customer agreed to needs the owner or a manager",
                        code="cancel_needs_manager")
    if plan.status in ("completed", "cancelled"):
        raise Conflict("This plan is closed", code="plan_closed")
    reason = _clean(reason, 500)
    if plan.status != "draft" and not reason:
        raise InvalidRequest("Say why the treatment stopped", code="cancel_reason_required")
    items = session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id == plan.id)).scalars().all()
    for item in items:
        if item.status == "planned":
            item.status = "cancelled"
    declined = plan.status == "draft"
    plan.status = "completed" if any(i.status == "done" for i in items) else "cancelled"
    plan.cancel_reason = reason
    plan.closed_at = timeutil.now()
    sales_book.sync(session, plan)
    if declined:
        customer = session.get(Customer, plan.customer_id)
        customer_records.add_activity(session, ctx, customer, "quote",
                                      f"Khách không làm theo báo giá «{plan.title}»" + (f": {reason}" if reason else ""))
        customer_records.move_lead_status(session, ctx, customer, "declined",
                                          only_from=("new", "contacted", "follow_up"), why="từ chối báo giá")
    session.commit()
    return plan


# ------------------------------------------------------------------ quotes: sending and versions

QUOTE_VALID_DAYS = 14


def _vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + " đ"


def _revise(plan: TreatmentPlan) -> None:
    """A sent quote is being changed: what was sent stays as it was (its copy), the change becomes the next
    version, which has to be sent again. Quotes not sent yet, and plans already accepted, keep their version."""
    if plan.status == "draft" and plan.sent_at is not None:
        plan.version += 1
        plan.sent_at = None
        plan.sent_by_user_id = None


def _version_row(session: Session, plan_id: str, version: int) -> TreatmentPlanVersion | None:
    return session.execute(select(TreatmentPlanVersion).where(TreatmentPlanVersion.plan_id == plan_id,
                                                              TreatmentPlanVersion.version == version)).scalar_one_or_none()


def _snapshot(session: Session, ctx: TenantContext, plan: TreatmentPlan, reason: str) -> TreatmentPlanVersion:
    items = session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id == plan.id,
                                                            TreatmentPlanItem.status != "cancelled")
                            .order_by(TreatmentPlanItem.sort_order)).scalars().all()
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({i.service_id for i in items}))).all()) if items else {}
    lines = [{"service_id": i.service_id, "service_name": services.get(i.service_id), "description": i.description,
              "tooth": i.tooth, "quantity": i.quantity, "unit_price_vnd": i.unit_price_vnd,
              "discount_vnd": i.discount_vnd, "amount_vnd": i.amount_vnd} for i in items]
    total = sum(line["amount_vnd"] for line in lines)
    row = TreatmentPlanVersion(organization_id=plan.organization_id, plan_id=plan.id, version=plan.version,
                               reason=reason, total_vnd=total, valid_until=plan.valid_until,
                               created_by_user_id=ctx.user_id if ctx.user_id not in (None, "system") else None,
                               snapshot=json.dumps({"title": plan.title, "note": plan.note, "lines": lines,
                                                    "total_vnd": total}, ensure_ascii=False))
    session.add(row)
    session.flush()
    return row


def send_quote(session: Session, ctx: TenantContext, plan_id: str, *, valid_until: date | None = None) -> TreatmentPlan:
    """The quote goes to the customer (printed, sent by chat): its lines and prices are kept as they are now.
    The customer moves to "Cần gọi lại" with a call-back on the valid-until day (14 days by default)."""
    ctx = permissions.require(session, ctx, "customer_services.edit")
    plan = _plan(session, ctx, plan_id)
    check_reach(session, ctx, plan)
    if plan.status != "draft":
        raise Conflict("Only a quote can be sent", code="plan_not_draft")
    if plan.sent_at is not None:
        raise Conflict("This version was already sent", code="quote_already_sent")
    if not session.execute(select(TreatmentPlanItem.id).where(TreatmentPlanItem.plan_id == plan.id,
                                                              TreatmentPlanItem.status == "planned")).first():
        raise InvalidRequest("The quote has no line", code="plan_items")
    today = timeutil.local_today(session.get(Branch, plan.branch_id).timezone)
    valid_until = valid_until or today + timedelta(days=QUOTE_VALID_DAYS)
    if valid_until < today:
        raise InvalidRequest("The valid-until day is in the past", code="invalid_valid_until")
    plan.valid_until = valid_until
    plan.sent_at = timeutil.now()
    plan.sent_by_user_id = ctx.user_id if ctx.user_id not in (None, "system") else None
    version = _snapshot(session, ctx, plan, "sent")
    customer = session.get(Customer, plan.customer_id)
    customer_records.add_activity(
        session, ctx, customer, "quote",
        f"Gửi báo giá «{plan.title}» bản {plan.version}: {_vnd(version.total_vnd)}, hiệu lực đến "
        f"{valid_until.strftime('%d/%m/%Y')}")
    customer_records.move_lead_status(session, ctx, customer, "follow_up", only_from=("new", "contacted"),
                                      why="đã gửi báo giá")
    if customer.lead_status in ("new", "contacted", "follow_up") and (
            customer.next_follow_up_on is None or customer.next_follow_up_on > valid_until):
        customer.next_follow_up_on = valid_until
    session.commit()
    return plan


def plan_version(session: Session, ctx: TenantContext, plan_id: str, version: int) -> dict:
    """A version as it was sent or accepted: to reprint it, or compare it with the current one."""
    ctx = _require_viewer(session, ctx)
    plan = _plan(session, ctx, plan_id)
    _check_sees(session, ctx, plan.customer_id)
    row = _version_row(session, plan.id, version)
    if row is None:
        raise NotFound("No such version", code="version_not_found")
    branch = session.get(Branch, plan.branch_id)
    customer = session.get(Customer, plan.customer_id)
    org = session.get(Organization, plan.organization_id)
    return {"plan_id": plan.id, "version": row.version, "reason": row.reason, "created_at": row.created_at,
            "created_by": _user_names(session, {row.created_by_user_id}).get(row.created_by_user_id),
            "valid_until": row.valid_until, "total_vnd": row.total_vnd, **json.loads(row.snapshot),
            "customer_name": customer.full_name,
            "customer_phone": customer.phone if permissions.has(session, ctx, "customers.contact") else None,
            "spa_name": org.name, "branch_name": branch.name, "branch_address": branch.address,
            "branch_phone": branch.phone, "current_version": plan.version, "plan_status": plan.status}


def quote_state(plan: TreatmentPlan, today: date) -> str:
    """draft (not sent yet), revised (changed after sending, to send again), waiting (sent, customer has
    not decided), expired (sent, past its valid-until day), accepted, declined (customer did not take it)."""
    if plan.status == "draft":
        if plan.sent_at is None:
            return "revised" if plan.version > 1 else "draft"
        return "expired" if plan.valid_until and plan.valid_until < today else "waiting"
    if plan.status == "cancelled" and plan.accepted_at is None:
        return "declined"
    return "accepted"


def quotes(session: Session, ctx: TenantContext, branch_id: str, state: str | None = None, days: int = 90) -> list[dict]:
    """Quotes of a branch for follow-up: those waiting for the customer first, oldest sent first."""
    ctx = _require_viewer(session, ctx)
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    since = timeutil.now() - timedelta(days=days)
    plans = session.execute(select(TreatmentPlan).where(
        TreatmentPlan.branch_id == branch_id,
        (TreatmentPlan.status == "draft") | (TreatmentPlan.created_at >= since))).scalars().all()
    if not can_see_debts(session, ctx):
        seen = customer_records.visible_ids(session, ctx, [p.customer_id for p in plans])
        plans = [p for p in plans if p.customer_id in seen]
    data = _plans_for(session, plans, today)
    customers = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_({p.customer_id for p in plans}))).scalars()} if plans else {}
    users = _user_names(session, {p.sent_by_user_id for p in plans} | {p.created_by_user_id for p in plans})
    order = {"expired": 0, "waiting": 1, "revised": 2, "draft": 3, "accepted": 4, "declined": 5}
    rows = []
    for p in plans:
        st = quote_state(p, today)
        if state and st != state:
            continue
        c = customers[p.customer_id]
        rows.append({
            "id": p.id, "title": p.title, "state": st, "status": p.status, "version": p.version,
            "customer_id": c.id, "customer_name": c.full_name,
            "customer_phone": c.phone if permissions.has(session, ctx, "customers.contact") else customer_records.mask_phone(c.phone),
            # A declined quote has its lines cancelled: show what the customer was quoted (the last copy).
            "value_vnd": data[p.id]["versions"][-1]["total_vnd"] if st == "declined" and data[p.id]["versions"]
            else data[p.id]["figures"]["value_vnd"], "created_at": p.created_at,
            "created_by": users.get(p.created_by_user_id), "sent_at": p.sent_at, "sent_by": users.get(p.sent_by_user_id),
            "valid_until": p.valid_until, "accepted_at": p.accepted_at, "cancel_reason": p.cancel_reason,
            "days_waiting": (today - p.sent_at.astimezone(timeutil.zone(branch.timezone)).date()).days if p.sent_at and st in ("waiting", "expired") else None,
        })
    rows.sort(key=lambda r: (order[r["state"]], r["sent_at"] or r["created_at"]))
    return rows


def _refresh_status(session: Session, plan: TreatmentPlan) -> None:
    if plan.status != "accepted":
        return
    statuses = {s for (s,) in session.execute(select(TreatmentPlanItem.status)
                                              .where(TreatmentPlanItem.plan_id == plan.id))}
    if "planned" not in statuses and "done" in statuses:
        plan.status = "completed"
        plan.closed_at = timeutil.now()


def complete_item(session: Session, ctx: TenantContext, item_id: str, *, booking_id: str | None = None,
                  employee_id: str | None = None, lots: dict[str, str] | None = None) -> TreatmentPlanItem:
    """The work on this line was done (from now on it is owed). ``booking_id``: the appointment it was
    done in; that booking then takes the line's price (so it is not charged twice and the commission
    follows what the customer was quoted)."""
    ctx = permissions.require(session, ctx, "sessions.complete")
    item, plan = _item(session, ctx, item_id)
    check_reach(session, ctx, plan, item)
    mark_done(session, ctx, item, plan, booking_id=booking_id, employee_id=employee_id, lots=lots)
    session.commit()
    return item


def check_usable(session: Session, item: TreatmentPlanItem, plan: TreatmentPlan) -> None:
    """Refuse a line that cannot be marked done now (plan not accepted, line done or dropped, expired)."""
    if plan.status != "accepted":
        raise Conflict("Accept the plan before marking work done", code="plan_not_accepted")
    if item.status != "planned":
        raise Conflict("This line is not planned", code="plan_item_locked")
    branch = session.get(Branch, plan.branch_id)
    if plan.expires_on is not None and timeutil.local_today(branch.timezone) > plan.expires_on:
        raise Conflict("This package has expired", code="package_expired",
                       details={"expires_on": plan.expires_on.isoformat()})


def mark_done(session: Session, ctx: TenantContext, item: TreatmentPlanItem, plan: TreatmentPlan, *,
              booking_id: str | None = None, employee_id: str | None = None,
              lots: dict[str, str] | None = None) -> None:
    """The body of ``complete_item``, without committing (completing a booking with a package session
    does both in one transaction)."""
    check_usable(session, item, plan)
    now = timeutil.now()
    if booking_id is not None:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.organization_id != ctx.organization_id or booking.customer_id != plan.customer_id:
            raise NotFound("Booking not found")
        if booking.status != "completed":
            raise Conflict("Complete the booking first", code="not_completed")
        if session.execute(select(TreatmentPlanItem.id).where(TreatmentPlanItem.booking_id == booking.id)).first():
            raise Conflict("That booking is already linked to a plan line", code="booking_already_linked")
        # The visit's revenue moves to the plan line, so its month must be open even when the amount is the same.
        commissions.ensure_month_open(session, booking)
        before = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
        if before != item.amount_vnd:
            booking.charged_vnd = item.amount_vnd
            booking.version += 1
            booking.updated_at = now
            _event(session, booking, ctx, "charged", previous=before, charged_vnd=item.amount_vnd, plan_item=item.id)
        item.booking_id = booking.id
        item.booking_charge_before_vnd = before
        employee_id = employee_id or booking.employee_id
    employee_id = employee_id or item.employee_id
    if not permissions.has(session, ctx, "customer_services.performer"):
        employee_id = employee_id or ctx.employee_id
    _employee(session, ctx, employee_id)
    item.status = "done"
    # Work done in a visit is work of that visit's day: its revenue stays with its commission.
    item.done_at = min(now, booking.start_at) if booking_id is not None else now
    item.done_by_user_id = ctx.user_id
    item.employee_id = employee_id
    if item.service_id is not None:
        # Materials: the line's service × quantity. A linked booking already took its own service's
        # usage when it was completed: that is put back first so nothing is taken twice.
        from spa.services import inventory

        if item.booking_id is not None:
            inventory.reverse_usage(session, user_id=ctx.user_id, booking_id=item.booking_id)
        inventory.consume_for_service(session, organization_id=plan.organization_id,
                                      branch_id=booking.branch_id if booking_id is not None else plan.branch_id,
                                      service_id=item.service_id, factor=item.quantity, user_id=ctx.user_id,
                                      booking_id=item.booking_id, plan_item_id=item.id, customer_id=plan.customer_id,
                                      lots=lots, ctx=ctx)
    _refresh_status(session, plan)
    sales_book.sync(session, plan)


def undo_item(session: Session, ctx: TenantContext, item_id: str) -> TreatmentPlanItem:
    """Marked done by mistake: back to planned (owner or manager). A linked booking gets its amount back."""
    ctx = permissions.require(session, ctx, "sessions.undo")
    item, plan = _item(session, ctx, item_id)
    if item.status != "done":
        raise Conflict("This line is not done", code="plan_item_not_done")
    periods.ensure_open_at(session, plan.branch_id, item.done_at, "plan_item")
    if item.booking_id is not None:
        booking = session.get(Booking, item.booking_id)
        commissions.ensure_month_open(session, booking)
        current = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
        if item.booking_charge_before_vnd is not None and current != item.booking_charge_before_vnd:
            booking.charged_vnd = item.booking_charge_before_vnd
            booking.version += 1
            booking.updated_at = timeutil.now()
            _event(session, booking, ctx, "charged", previous=current, charged_vnd=item.booking_charge_before_vnd,
                   plan_item_undone=item.id)
    from spa.services import inventory

    inventory.reverse_usage(session, user_id=ctx.user_id, plan_item_id=item.id)
    if item.booking_id is not None:
        booking = session.get(Booking, item.booking_id)
        inventory.consume_for_service(session, organization_id=booking.organization_id, branch_id=booking.branch_id,
                                      service_id=booking.service_id, factor=1, user_id=ctx.user_id,
                                      booking_id=booking.id, customer_id=booking.customer_id)
    item.status = "planned"
    item.done_at = item.done_by_user_id = item.booking_id = None  # who looks after it stays
    item.booking_charge_before_vnd = None
    if plan.status == "completed" and plan.cancel_reason is None:
        plan.status = "accepted"
        plan.closed_at = None
    elif plan.cancel_reason is not None:  # the treatment was stopped: the line is dropped like the others not done
        item.status = "cancelled"
        session.flush()
        if not session.execute(select(TreatmentPlanItem.id).where(TreatmentPlanItem.plan_id == plan.id,
                                                                  TreatmentPlanItem.status == "done")).first():
            plan.status = "cancelled"
    sales_book.sync(session, plan)
    session.commit()
    return item


def set_installments(session: Session, ctx: TenantContext, plan_id: str, rows: list[dict]) -> list[PlanInstallment]:
    """Replace the plan's payment schedule. The amounts must add up to the plan value."""
    ctx = permissions.require(session, ctx, "customer_services.confirm", "payments.collect")
    plan = _plan(session, ctx, plan_id)
    if plan.status in ("completed", "cancelled"):
        raise Conflict("This plan is closed", code="plan_closed")
    days = [r["due_day"] for r in rows]
    if len(set(days)) != len(days):
        raise InvalidRequest("Two installments on the same day", code="installment_days")
    for r in rows:
        _money(r.get("amount_vnd"))
    items = session.execute(select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id == plan.id)).scalars().all()
    value = sum(i.amount_vnd for i in items if i.status != "cancelled")
    total = sum(r["amount_vnd"] for r in rows)
    if rows and total != value:
        raise InvalidRequest("The installments must add up to the plan value", code="installments_total",
                             details={"plan_vnd": value, "schedule_vnd": total})
    for old in session.execute(select(PlanInstallment).where(PlanInstallment.plan_id == plan.id)).scalars():
        session.delete(old)
    session.flush()
    created = [PlanInstallment(plan_id=plan.id, due_day=r["due_day"], amount_vnd=r["amount_vnd"],
                               note=_clean(r.get("note"), 200)) for r in sorted(rows, key=lambda r: r["due_day"])]
    session.add_all(created)
    session.commit()
    return created


def plans_data(session: Session, plans: list[TreatmentPlan], today: date) -> dict[str, dict]:
    """Lines, installments and figures of plans the caller already checked the reader may see (the customers' app)."""
    return _plans_for(session, plans, today)


def plan_out(session: Session, plan: TreatmentPlan, data: dict) -> dict:
    services = {s.id: s.name for s in session.execute(select(Service).where(
        Service.id.in_({i.service_id for i in data["items"]}))).scalars()} if data["items"] else {}
    names = _employee_names(session, {plan.doctor_employee_id, plan.assistant_employee_id, *(i.employee_id for i in data["items"])})
    return {
        "id": plan.id, "branch_id": plan.branch_id, "customer_id": plan.customer_id, "title": plan.title,
        "status": plan.status, "note": plan.note, "doctor_employee_id": plan.doctor_employee_id,
        "doctor_name": names.get(plan.doctor_employee_id), "assistant_employee_id": plan.assistant_employee_id,
        "assistant_name": names.get(plan.assistant_employee_id), "sales_by_stage": plan.sales_by_stage, "created_at": plan.created_at,
        "accepted_at": plan.accepted_at, "closed_at": plan.closed_at, "cancel_reason": plan.cancel_reason,
        "version": plan.version, "sent_at": plan.sent_at, "valid_until": plan.valid_until,
        "accepted_version": plan.accepted_version, "quote_state": data.get("quote_state"),
        "versions": data.get("versions", []),
        "package_id": plan.package_id, "expires_on": plan.expires_on,
        "items": [{
            "id": i.id, "service_id": i.service_id, "service_name": services.get(i.service_id),
            "description": i.description, "tooth": i.tooth, "quantity": i.quantity,
            "unit_price_vnd": i.unit_price_vnd, "discount_vnd": i.discount_vnd, "amount_vnd": i.amount_vnd,
            "status": i.status, "done_at": i.done_at, "employee_name": names.get(i.employee_id),
            "booking_id": i.booking_id, "discount_request": data.get("discounts", {}).get(i.id),
        } for i in data["items"]],
        "installments": [{"id": i.id, "due_day": i.due_day, "amount_vnd": i.amount_vnd, "note": i.note}
                         for i in data["installments"]],
        **data["figures"],
    }


def _employee_names(session: Session, ids: set) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(session.execute(select(Employee.id, Employee.full_name).where(Employee.id.in_(ids))).all())


def get_plan(session: Session, ctx: TenantContext, plan_id: str) -> dict:
    ctx = _require_viewer(session, ctx)
    plan = _plan(session, ctx, plan_id)
    _check_sees(session, ctx, plan.customer_id)
    branch = session.get(Branch, plan.branch_id)
    data = _plans_for(session, [plan], timeutil.local_today(branch.timezone))
    return plan_out(session, plan, data[plan.id])


# ------------------------------------------------------------------ payments


def record_payment(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str, amount_vnd: int,
                   method: str, kind: str = "payment", plan_id: str | None = None, booking_id: str | None = None,
                   reference: str | None = None, note: str | None = None, purpose: str | None = None,
                   allow_duplicate: bool = False, _approved: bool = False) -> Payment:
    """Money in (``payment``, permission "payments.collect") or back out (``refund``). Refunds come from
    an approved RefundRequest (``_approved``); called directly only the owner may refund.
    A refund cannot exceed what the customer (or the plan) has paid.

    ``purpose`` of money in: ``service`` pays what is owed (on a plan, a done booking, or the customer's
    account) and cannot be more than that; ``deposit`` (đặt cọc) is for a booked service or a plan not done
    yet; ``advance`` (tạm ứng) is money left to be used later. Not given, it is worked out: a booking not
    done yet makes a deposit, money beyond what the customer owes an advance, else a service payment. Deposits and advances are used up against
    what the customer owes as services are done. The same amount taken from the same customer again within
    two minutes is refused as a double entry unless ``allow_duplicate``."""
    if kind == "payment":
        ctx = permissions.require(session, ctx, "payments.collect")
    elif not _approved:
        raise_unless_owner(ctx)  # a refund otherwise goes through a request and its approval
    if kind not in ("payment", "refund"):
        raise InvalidRequest("Unknown kind", code="invalid_kind")
    if method not in PAYMENT_METHODS:
        raise InvalidRequest("Unknown payment method", code="invalid_method")
    if purpose is None:
        purpose = "service" if kind == "refund" else _guess_purpose(session, ctx, customer_id, amount_vnd, plan_id,
                                                                     booking_id)
    if purpose not in PAYMENT_PURPOSES or (kind == "refund" and purpose != "service"):
        raise InvalidRequest("Unknown purpose", code="invalid_purpose")
    _money(amount_vnd)
    branch = load_branch(session, ctx, branch_id)
    _customer(session, ctx, customer_id)
    if plan_id is not None:
        plan = _plan(session, ctx, plan_id)
        if plan.customer_id != customer_id:
            raise InvalidRequest("That plan belongs to another customer", code="plan_other_customer")
        if kind == "payment" and plan.status not in ("accepted", "completed"):
            raise Conflict("Accept the plan before taking payments for it", code="plan_not_accepted")
    if booking_id is not None:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.organization_id != ctx.organization_id or booking.customer_id != customer_id:
            raise NotFound("Booking not found")
    if kind == "payment":
        _check_purpose(session, ctx, customer_id, amount_vnd, purpose, plan_id, booking_id)
        if not allow_duplicate:
            _check_duplicate(session, customer_id, amount_vnd, method, plan_id, booking_id)
    if kind == "refund":
        paid = balances(session, ctx.organization_id, [customer_id]).get(customer_id, {"paid": 0})["paid"]
        if plan_id is not None:
            paid = min(paid, _plan_paid(session, [plan_id])[plan_id])
        if amount_vnd > paid:
            raise Conflict("Cannot refund more than was paid", code="refund_exceeds_paid", details={"paid_vnd": paid})
    now = timeutil.now()
    year = now.astimezone(timeutil.zone(branch.timezone)).year
    payment = Payment(
        organization_id=ctx.organization_id, branch_id=branch_id, customer_id=customer_id, plan_id=plan_id,
        booking_id=booking_id, kind=kind, purpose=purpose, method=method, amount_vnd=amount_vnd,
        receipt_no=_next_number(session, ctx.organization_id, "PT" if kind == "payment" else "PC", year),
        reference=_clean(reference, 100), note=_clean(note, 500), received_at=now, received_by_user_id=ctx.user_id,
    )
    session.add(payment)
    session.commit()
    return payment


DUPLICATE_WINDOW = timedelta(minutes=2)


def _guess_purpose(session: Session, ctx: TenantContext, customer_id: str, amount: int, plan_id: str | None,
                   booking_id: str | None) -> str:
    booking = session.get(Booking, booking_id) if booking_id else None
    if booking is not None:
        return "service" if booking.status == "completed" else "deposit"
    if plan_id:
        return "service"  # paying a plan (deposit or installment) up to what it costs
    due = balances(session, ctx.organization_id, [customer_id]).get(customer_id, {"balance": 0})["balance"]
    return "service" if amount <= max(0, due) else "advance"


def _booking_due(session: Session, booking: Booking) -> int:
    paid = session.execute(select(func.coalesce(func.sum(Payment.amount_vnd), 0)).where(
        Payment.booking_id == booking.id, Payment.kind == "payment", Payment.voided_at.is_(None))).scalar_one()
    refunded = session.execute(select(func.coalesce(func.sum(Payment.amount_vnd), 0)).where(
        Payment.booking_id == booking.id, Payment.kind == "refund", Payment.voided_at.is_(None))).scalar_one()
    charged = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
    return max(0, charged - int(paid) + int(refunded))


def _still_to_pay(session: Session, ctx: TenantContext, customer_id: str, plan_id: str | None) -> int:
    """What the customer really owes for a plan or a visit: their balance, plus this plan's lines not done yet, plus
    money kept for something else (another plan, a booking not done yet), which does not pay this one."""
    due = balances(session, ctx.organization_id, [customer_id]).get(customer_id, {"balance": 0})["balance"]
    plans = session.execute(select(TreatmentPlan).where(
        TreatmentPlan.organization_id == ctx.organization_id, TreatmentPlan.customer_id == customer_id)).scalars().all()
    lines: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for item in session.execute(select(TreatmentPlanItem).where(
            TreatmentPlanItem.plan_id.in_([p.id for p in plans]))).scalars() if plans else []:
        lines[item.plan_id][item.status] += item.amount_vnd
    paid = _plan_paid(session, [p.id for p in plans])
    for plan in plans:
        if plan.id == plan_id:
            due += lines[plan.id]["planned"]
        elif plan.status not in ("completed", "cancelled"):
            due += max(0, paid[plan.id] - lines[plan.id]["done"])
    for kind, amount in session.execute(select(Payment.kind, func.sum(Payment.amount_vnd)).join(
            Booking, Booking.id == Payment.booking_id).where(
            Payment.customer_id == customer_id, Payment.voided_at.is_(None),
            Booking.status.in_(("held", "confirmed", "checked_in"))).group_by(Payment.kind)):
        due += int(amount or 0) * (1 if kind == "payment" else -1)
    return due


def _check_purpose(session: Session, ctx: TenantContext, customer_id: str, amount: int, purpose: str,
                   plan_id: str | None, booking_id: str | None) -> None:
    booking = session.get(Booking, booking_id) if booking_id else None
    if purpose == "advance":
        if plan_id or booking_id:
            raise InvalidRequest("An advance is not for one service: leave the plan and booking empty",
                                 code="advance_unlinked")
        return
    if purpose == "deposit":
        if not plan_id and booking is None:
            raise InvalidRequest("A deposit is for a booked service or a plan", code="deposit_needs_service")
        if booking is not None and booking.status in ("completed", "cancelled", "expired", "no_show"):
            raise Conflict("A deposit is taken before the service", code="deposit_after_service")
        if plan_id:
            plan = session.get(TreatmentPlan, plan_id)
            figures = _plans_for(session, [plan], timeutil.now().date())[plan.id]["figures"]
            if amount > figures["remaining_vnd"]:
                raise Conflict("More than the plan still costs", code="payment_exceeds_due",
                               details={"due_vnd": max(0, figures["remaining_vnd"])})
        return
    # Paying for services: no more than is owed.
    if plan_id:
        plan = session.get(TreatmentPlan, plan_id)
        due = min(_plans_for(session, [plan], timeutil.now().date())[plan.id]["figures"]["remaining_vnd"],
                  _still_to_pay(session, ctx, customer_id, plan_id))
    elif booking is not None:
        if booking.status != "completed":
            raise Conflict("The service is not done yet: take a deposit", code="service_not_done")
        due = min(_booking_due(session, booking), _still_to_pay(session, ctx, customer_id, None))
    else:
        due = balances(session, ctx.organization_id, [customer_id]).get(customer_id, {"balance": 0})["balance"]
    if amount > max(0, due):
        raise Conflict("More than is owed: take the rest as a deposit or an advance", code="payment_exceeds_due",
                       details={"due_vnd": max(0, due)})


def _check_duplicate(session: Session, customer_id: str, amount: int, method: str, plan_id: str | None,
                     booking_id: str | None) -> None:
    since = timeutil.now() - DUPLICATE_WINDOW
    same = session.execute(select(Payment).where(
        Payment.customer_id == customer_id, Payment.kind == "payment", Payment.voided_at.is_(None),
        Payment.amount_vnd == amount, Payment.method == method, Payment.received_at >= since,
        Payment.plan_id.is_(None) if plan_id is None else Payment.plan_id == plan_id,
        Payment.booking_id.is_(None) if booking_id is None else Payment.booking_id == booking_id,
    ).order_by(Payment.received_at.desc())).scalars().first()
    if same is not None:
        raise Conflict("The same amount was just taken from this customer", code="payment_duplicate",
                       details={"receipt_no": same.receipt_no, "received_at": same.received_at.isoformat()})


def raise_unless_owner(ctx: TenantContext) -> None:
    if ctx.role != "owner":
        raise Forbidden("A refund goes through a request and its approval", code="role_forbidden")


def _payment(session: Session, ctx: TenantContext, payment_id: str) -> Payment:
    payment = session.get(Payment, payment_id)
    if payment is None or payment.organization_id != ctx.organization_id:
        raise NotFound("Payment not found", code="payment_not_found")
    ctx.check_branch(payment.branch_id)
    return payment


def void_payment(session: Session, ctx: TenantContext, payment_id: str, reason: str | None) -> Payment:
    """Cancel a receipt entered by mistake (owner or manager), before the drawer is closed. The number
    stays used and the receipt is kept, marked void, so the sequence has no gaps."""
    ctx = permissions.require(session, ctx, "payments.void")
    payment = _payment(session, ctx, payment_id)
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why the receipt is cancelled", code="void_reason_required")
    if payment.voided_at is not None:
        raise Conflict("This receipt is already cancelled", code="payment_voided")
    periods.ensure_open_at(session, payment.branch_id, payment.received_at, "payment")
    if payment.cash_closing_id is not None:
        raise Conflict("The drawer with this receipt is closed: make a refund instead", code="payment_in_closed_drawer")
    commissions.ensure_payment_not_counted(session, payment)
    payment.voided_at = timeutil.now()
    payment.voided_by_user_id = ctx.user_id
    payment.void_reason = reason
    session.commit()
    return payment


def confirm_payment(session: Session, ctx: TenantContext, payment_id: str) -> Payment:
    """Seen on the bank / card / e-wallet statement."""
    ctx = permissions.require(session, ctx, "payments.confirm")
    payment = _payment(session, ctx, payment_id)
    if payment.method == "cash":
        raise InvalidRequest("Cash is checked when the drawer is closed", code="cash_not_confirmed")
    if payment.voided_at is not None:
        raise Conflict("This receipt is cancelled", code="payment_voided")
    if payment.confirmed_at is None:
        payment.confirmed_at = timeutil.now()
        payment.confirmed_by_user_id = ctx.user_id
        session.commit()
    return payment


def _user_names(session: Session, ids: set) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


def payments_out(session: Session, payments: list[Payment]) -> list[dict]:
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({p.customer_id for p in payments}))).all()) if payments else {}
    plans = dict(session.execute(select(TreatmentPlan.id, TreatmentPlan.title).where(
        TreatmentPlan.id.in_({p.plan_id for p in payments if p.plan_id}))).all()) if payments else {}
    users = _user_names(session, {u for p in payments for u in (p.received_by_user_id, p.voided_by_user_id)})
    return [{
        "id": p.id, "receipt_no": p.receipt_no, "kind": p.kind, "method": p.method, "amount_vnd": p.amount_vnd,
        "purpose": p.purpose, "purpose_label": PURPOSE_LABELS.get(p.purpose) if p.kind == "payment" else "Hoàn tiền",
        "customer_id": p.customer_id, "customer_name": customers.get(p.customer_id),
        "plan_id": p.plan_id, "plan_title": plans.get(p.plan_id), "booking_id": p.booking_id,
        "reference": p.reference, "note": p.note, "received_at": p.received_at,
        "received_by": users.get(p.received_by_user_id), "confirmed_at": p.confirmed_at,
        "closed": p.cash_closing_id is not None, "voided_at": p.voided_at,
        "voided_by": users.get(p.voided_by_user_id), "void_reason": p.void_reason,
    } for p in payments]


def _signed(p: Payment) -> int:
    return p.amount_vnd if p.kind == "payment" else -p.amount_vnd


def day_summary(session: Session, ctx: TenantContext, branch_id: str, day: date) -> dict:
    """One day at the front desk: money collected by method, and the work done that day (owed)."""
    ctx = permissions.require(session, ctx, "payments.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(day, day, branch.timezone)
    payments = session.execute(select(Payment).where(Payment.branch_id == branch_id, Payment.received_at >= start,
                                                     Payment.received_at < end)
                               .order_by(Payment.received_at.desc())).scalars().all()
    live = [p for p in payments if p.voided_at is None]
    by_method = {m: sum(_signed(p) for p in live if p.method == m) for m in PAYMENT_METHODS}
    booked = session.execute(select(func.coalesce(func.sum(func.coalesce(Booking.charged_vnd, Booking.price_vnd)), 0))
                             .where(Booking.branch_id == branch_id, Booking.status == "completed",
                                    Booking.start_at >= start, Booking.start_at < end,
                                    Booking.id.not_in(_linked_bookings()))).scalar_one()
    plan_work = session.execute(
        select(func.coalesce(func.sum(TreatmentPlanItem.unit_price_vnd * TreatmentPlanItem.quantity
                                      - TreatmentPlanItem.discount_vnd), 0))
        .join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id)
        .where(TreatmentPlan.branch_id == branch_id, TreatmentPlanItem.status == "done",
               TreatmentPlanItem.done_at >= start, TreatmentPlanItem.done_at < end)).scalar_one()
    return {
        "day": day, "collected_vnd": sum(by_method.values()), "by_method": by_method,
        "refunds_vnd": sum(p.amount_vnd for p in live if p.kind == "refund"),
        "receipts": len([p for p in live if p.kind == "payment"]), "voided": len(payments) - len(live),
        "work_done_vnd": int(booked) + int(plan_work), "work_bookings_vnd": int(booked), "work_plans_vnd": int(plan_work),
        "unconfirmed": len([p for p in live if p.method != "cash" and p.confirmed_at is None]),
        "expenses_vnd": int(session.execute(select(func.coalesce(func.sum(Expense.amount_vnd), 0)).where(
            Expense.branch_id == branch_id, Expense.voided_at.is_(None), Expense.paid_at >= start,
            Expense.paid_at < end)).scalar_one()),
        "payments": payments_out(session, payments),
    }


def receipt(session: Session, ctx: TenantContext, payment_id: str) -> dict:
    """What goes on the printed receipt (biên nhận): not a VAT invoice."""
    ctx = permissions.require(session, ctx, "payments.print")
    payment = _payment(session, ctx, payment_id)
    branch = session.get(Branch, payment.branch_id)
    org = session.get(Organization, payment.organization_id)
    customer = session.get(Customer, payment.customer_id)
    out = payments_out(session, [payment])[0]
    plan = None
    if payment.plan_id:
        p = session.get(TreatmentPlan, payment.plan_id)
        figures = _plans_for(session, [p], timeutil.local_today(branch.timezone))[p.id]["figures"]
        plan = {"title": p.title, "value_vnd": figures["value_vnd"], "paid_vnd": figures["paid_vnd"],
                "remaining_vnd": figures["remaining_vnd"]}
    balance = balances(session, ctx.organization_id, [customer.id]).get(customer.id, {"balance": 0})["balance"]
    from spa.services import auto_invoices  # noqa: PLC0415  (it imports this module)

    return {**out, "invoice": auto_invoices.for_payment(session, payment) if payment.kind == "payment" else None,
            "amount_in_words": amount_in_words(payment.amount_vnd), "spa_name": org.name,
            "branch_name": branch.name, "branch_address": branch.address, "branch_phone": branch.phone,
            "customer_phone": customer.phone, "customer_code": customer.code, "plan": plan,
            "balance_after_vnd": balance}


# ------------------------------------------------------------------ refunds with approval

def can_see_debts(session: Session, ctx: TenantContext) -> bool:
    return permissions.has_any(session, ctx, "payments.collect", "debts.view")


def _sees_refunds(session: Session, ctx: TenantContext) -> bool:
    return permissions.has_any(session, ctx, "refunds.request", "refunds.approve")


def _refundable(session: Session, ctx: TenantContext, customer_id: str, plan_id: str | None,
                skip_request: str | None = None) -> int:
    """What can still be given back: paid (or paid for the plan), minus refunds already waiting for approval."""
    waiting = select(func.coalesce(func.sum(RefundRequest.amount_vnd), 0)).where(
        RefundRequest.customer_id == customer_id, RefundRequest.status == "pending",
        RefundRequest.id != (skip_request or ""))
    left = balances(session, ctx.organization_id, [customer_id]).get(customer_id, {"paid": 0})["paid"] \
        - int(session.execute(waiting).scalar_one())
    if plan_id is not None:  # only requests on this plan come off what was paid for it
        left = min(left, _plan_paid(session, [plan_id])[plan_id]
                   - int(session.execute(waiting.where(RefundRequest.plan_id == plan_id)).scalar_one()))
    return max(0, left)


def _booking_refundable(session: Session, booking: Booking, skip_request: str | None = None) -> int:
    """What can still be given back for one service: what was paid for it (or else its price), less what was
    already given back for it and refunds of it waiting for approval."""
    by_kind = dict(session.execute(select(Payment.kind, func.coalesce(func.sum(Payment.amount_vnd), 0)).where(
        Payment.booking_id == booking.id, Payment.voided_at.is_(None)).group_by(Payment.kind)).all())
    paid = int(by_kind.get("payment", 0))
    base = paid if paid > 0 else (booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd)
    pending = session.execute(select(func.coalesce(func.sum(RefundRequest.amount_vnd), 0)).where(
        RefundRequest.booking_id == booking.id, RefundRequest.status == "pending",
        RefundRequest.id != (skip_request or ""))).scalar_one()
    return max(0, base - int(by_kind.get("refund", 0)) - int(pending))


def refund_options(session: Session, ctx: TenantContext, customer_id: str, branch_id: str | None = None) -> dict:
    """What a customer can be refunded for, to choose from when asking for a refund: the account as a whole, each
    plan or quote paid for, each service done (paid or charged), with the receipts behind them, what was already
    given back and what is waiting for approval."""
    if not _sees_refunds(session, ctx):
        raise Forbidden("Your role cannot see refunds", code="permission_denied")
    customer = _customer(session, ctx, customer_id)
    total = _refundable(session, ctx, customer.id, None)
    receipts = session.execute(select(Payment).where(
        Payment.customer_id == customer.id, Payment.voided_at.is_(None)).order_by(Payment.received_at.desc())
        .limit(300)).scalars().all()
    if branch_id is not None:
        receipts = [p for p in receipts if p.branch_id == branch_id]
    pending = session.execute(select(RefundRequest).where(RefundRequest.customer_id == customer.id,
                                                          RefundRequest.status == "pending")).scalars().all()

    def receipt_out(p: Payment) -> dict:
        return {"payment_id": p.id, "receipt_no": p.receipt_no, "kind": p.kind, "method": p.method,
                "amount_vnd": p.amount_vnd, "received_at": p.received_at, "purpose": p.purpose}

    options = []
    plan_ids = {p.plan_id for p in receipts if p.plan_id}
    plans = {p.id: p for p in session.execute(select(TreatmentPlan).where(
        TreatmentPlan.id.in_(plan_ids))).scalars()} if plan_ids else {}
    plan_paid = _plan_paid(session, list(plan_ids)) if plan_ids else {}
    for plan_id, plan in plans.items():
        own = [p for p in receipts if p.plan_id == plan_id]
        waiting = sum(r.amount_vnd for r in pending if r.plan_id == plan_id)
        options.append({"kind": "plan", "plan_id": plan_id, "booking_id": None,
                        "label": f"Kế hoạch / báo giá: {plan.title}",
                        "paid_vnd": sum(p.amount_vnd for p in own if p.kind == "payment"),
                        "refunded_vnd": sum(p.amount_vnd for p in own if p.kind == "refund"),
                        "pending_vnd": waiting,
                        "refundable_vnd": min(total, max(0, plan_paid.get(plan_id, 0) - waiting)),
                        "receipts": [receipt_out(p) for p in own]})
    bookings = session.execute(select(Booking, Service.name).join(Service, Service.id == Booking.service_id).where(
        Booking.customer_id == customer.id, Booking.status == "completed")
        .order_by(Booking.start_at.desc()).limit(100)).all()
    for b, service_name in bookings:
        if branch_id is not None and b.branch_id != branch_id:
            continue
        own = [p for p in receipts if p.booking_id == b.id]
        options.append({"kind": "booking", "plan_id": None, "booking_id": b.id,
                        "label": f"{service_name} · {b.start_at.astimezone(timeutil.zone(_tz(session, b.branch_id))):%d/%m/%Y}",
                        "charged_vnd": b.charged_vnd if b.charged_vnd is not None else b.price_vnd,
                        "paid_vnd": sum(p.amount_vnd for p in own if p.kind == "payment"),
                        "refunded_vnd": sum(p.amount_vnd for p in own if p.kind == "refund"),
                        "pending_vnd": sum(r.amount_vnd for r in pending if r.booking_id == b.id),
                        "refundable_vnd": min(total, _booking_refundable(session, b)),
                        "receipts": [receipt_out(p) for p in own]})
    loose = [p for p in receipts if not p.plan_id and not p.booking_id]
    return {"customer_id": customer.id, "full_name": customer.full_name, "refundable_vnd": total,
            "pending_vnd": sum(r.amount_vnd for r in pending),
            "account": {"kind": "account", "plan_id": None, "booking_id": None,
                        "label": "Tài khoản khách (tiền đặt cọc / trả trước chung)",
                        "paid_vnd": sum(p.amount_vnd for p in loose if p.kind == "payment"),
                        "refunded_vnd": sum(p.amount_vnd for p in loose if p.kind == "refund"),
                        "refundable_vnd": total, "receipts": [receipt_out(p) for p in loose]},
            "options": [o for o in options if o["refundable_vnd"] > 0 or o["refunded_vnd"] or o["pending_vnd"]]}


def _tz(session: Session, branch_id: str) -> str:
    branch = session.get(Branch, branch_id)
    return branch.timezone if branch else "Asia/Ho_Chi_Minh"


def request_refund(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str, amount_vnd: int,
                   method: str, reason: str | None, plan_id: str | None = None,
                   reference: str | None = None, booking_id: str | None = None) -> RefundRequest:
    """Ask to give money back. Nothing moves until someone approves (see approve_refund)."""
    ctx = permissions.require(session, ctx, "refunds.request")
    if method not in PAYMENT_METHODS:
        raise InvalidRequest("Unknown payment method", code="invalid_method")
    _money(amount_vnd)
    load_branch(session, ctx, branch_id)
    _customer(session, ctx, customer_id)
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why the money is given back", code="refund_reason_required")
    if plan_id is not None:
        plan = _plan(session, ctx, plan_id)
        if plan.customer_id != customer_id:
            raise InvalidRequest("That plan belongs to another customer", code="plan_other_customer")
    if booking_id is not None:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.organization_id != ctx.organization_id or booking.customer_id != customer_id:
            raise NotFound("Booking not found", code="booking_not_found")
    refundable = _refundable(session, ctx, customer_id, plan_id)
    if amount_vnd > refundable:
        raise Conflict("Cannot refund more than was paid", code="refund_exceeds_paid",
                       details={"paid_vnd": refundable})
    if booking_id is not None:
        # Partial or full, but not more than the service chosen: paid for it (or its price), less earlier refunds.
        cap = _booking_refundable(session, booking)
        if amount_vnd > cap:
            raise Conflict("More than this service can be refunded", code="refund_exceeds_transaction",
                           details={"refundable_vnd": cap})
    request = RefundRequest(organization_id=ctx.organization_id, branch_id=branch_id, customer_id=customer_id,
                            plan_id=plan_id, booking_id=booking_id, method=method, amount_vnd=amount_vnd,
                            reason=reason,
                            reference=_clean(reference, 100), status="pending", requested_at=timeutil.now(),
                            requested_by_user_id=ctx.user_id)
    session.add(request)
    session.commit()
    return request


def _refund_request(session: Session, ctx: TenantContext, request_id: str) -> RefundRequest:
    request = session.get(RefundRequest, request_id)
    if request is None or request.organization_id != ctx.organization_id:
        raise NotFound("Refund request not found", code="refund_request_not_found")
    ctx.check_branch(request.branch_id)
    if request.status != "pending":
        raise Conflict("This request was already decided", code="refund_already_decided")
    return request


def approve_refund(session: Session, ctx: TenantContext, request_id: str, note: str | None = None) -> Payment:
    """Approve: the refund receipt (PC…) is made now, by the approver. Someone else than the person who
    asked, except the owner."""
    ctx = permissions.require(session, ctx, "refunds.approve")
    request = _refund_request(session, ctx, request_id)
    if request.requested_by_user_id == ctx.user_id and ctx.role != "owner":
        raise Forbidden("Someone else has to approve your own request", code="refund_self_approval")
    payment = record_payment(session, ctx, branch_id=request.branch_id, customer_id=request.customer_id,
                             amount_vnd=request.amount_vnd, method=request.method, kind="refund",
                             plan_id=request.plan_id, booking_id=request.booking_id, reference=request.reference,
                             note=request.reason, _approved=True)
    request.status = "approved"
    request.decided_at = timeutil.now()
    request.decided_by_user_id = ctx.user_id
    request.decision_note = _clean(note, 500)
    request.payment_id = payment.id
    session.commit()
    return payment


def reject_refund(session: Session, ctx: TenantContext, request_id: str, note: str | None) -> RefundRequest:
    """Refuse (approvers, with a reason) or withdraw (the person who asked)."""
    request = _refund_request(session, ctx, request_id)
    own = request.requested_by_user_id == ctx.user_id
    if not own:
        ctx = permissions.require(session, ctx, "refunds.reject")
    note = _clean(note, 500)
    if not own and not note:
        raise InvalidRequest("Say why the refund is refused", code="refund_reject_reason_required")
    request.status = "cancelled" if own else "rejected"
    request.decided_at = timeutil.now()
    request.decided_by_user_id = ctx.user_id
    request.decision_note = note
    session.commit()
    return request


def refund_requests(session: Session, ctx: TenantContext, branch_id: str, status: str | None = "pending",
                    customer_id: str | None = None) -> list[dict]:
    if not _sees_refunds(session, ctx):
        raise Forbidden("Your role cannot see refunds", code="permission_denied")
    load_branch(session, ctx, branch_id)
    q = select(RefundRequest).where(RefundRequest.branch_id == branch_id)
    if status:
        q = q.where(RefundRequest.status == status)
    if customer_id:
        q = q.where(RefundRequest.customer_id == customer_id)
    rows = session.execute(q.order_by(RefundRequest.requested_at.desc()).limit(200)).scalars().all()
    return refund_requests_out(session, ctx, rows)


def refund_requests_out(session: Session, ctx: TenantContext, rows: list[RefundRequest]) -> list[dict]:
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({r.customer_id for r in rows}))).all()) if rows else {}
    plans = dict(session.execute(select(TreatmentPlan.id, TreatmentPlan.title).where(
        TreatmentPlan.id.in_({r.plan_id for r in rows if r.plan_id}))).all()) if rows else {}
    receipts = dict(session.execute(select(Payment.id, Payment.receipt_no).where(
        Payment.id.in_({r.payment_id for r in rows if r.payment_id}))).all()) if rows else {}
    users = _user_names(session, {u for r in rows for u in (r.requested_by_user_id, r.decided_by_user_id)})
    return [{
        "id": r.id, "status": r.status, "customer_id": r.customer_id, "customer_name": customers.get(r.customer_id),
        "plan_id": r.plan_id, "plan_title": plans.get(r.plan_id), "booking_id": r.booking_id, "method": r.method,
        "amount_vnd": r.amount_vnd,
        "reason": r.reason, "reference": r.reference, "requested_at": r.requested_at,
        "requested_by": users.get(r.requested_by_user_id), "decided_at": r.decided_at,
        "decided_by": users.get(r.decided_by_user_id), "decision_note": r.decision_note,
        "payment_id": r.payment_id, "receipt_no": receipts.get(r.payment_id),
        "can_approve": r.status == "pending" and permissions.has(session, ctx, "refunds.approve")
                       and (r.requested_by_user_id != ctx.user_id or ctx.role == "owner"),
        "own": r.requested_by_user_id == ctx.user_id,
    } for r in rows]


# ------------------------------------------------------------------ customer account and debts


def customer_account(session: Session, ctx: TenantContext, customer_id: str) -> dict:
    """Everything owed and paid by one customer: plans, work done, receipts, balance."""
    ctx = _require_viewer(session, ctx)
    customer = _customer(session, ctx, customer_id)
    _check_sees(session, ctx, customer.id)
    branch_tz = "Asia/Ho_Chi_Minh"
    plans = session.execute(select(TreatmentPlan).where(TreatmentPlan.customer_id == customer.id)
                            .order_by(TreatmentPlan.created_at.desc())).scalars().all()
    if plans:
        branch_tz = session.get(Branch, plans[0].branch_id).timezone
    today = timeutil.local_today(branch_tz)
    data = _plans_for(session, plans, today)
    figures = balances(session, ctx.organization_id, [customer.id]).get(customer.id, {"charged": 0, "paid": 0, "balance": 0})

    services = dict(session.execute(select(Service.id, Service.name)
                                    .where(Service.organization_id == ctx.organization_id)).all())
    bookings = session.execute(select(Booking).where(Booking.customer_id == customer.id, Booking.status == "completed",
                                                     Booking.id.not_in(_linked_bookings()))
                               .order_by(Booking.start_at.desc()).limit(100)).scalars().all()
    names = _employee_names(session, {b.employee_id for b in bookings})
    history = [{"type": "visit", "at": b.start_at, "description": services.get(b.service_id),
                "employee_name": names.get(b.employee_id),
                "amount_vnd": b.charged_vnd if b.charged_vnd is not None else b.price_vnd, "booking_id": b.id}
               for b in bookings]
    plan_titles = {p.id: p.title for p in plans}
    for p in plans:
        for item in data[p.id]["items"]:
            if item.status == "done":
                history.append({"type": "plan_work", "at": item.done_at,
                                "description": f"{services.get(item.service_id)}"
                                               + (f" · răng {item.tooth}" if item.tooth else ""),
                                "plan_title": plan_titles[p.id], "amount_vnd": item.amount_vnd,
                                "booking_id": item.booking_id})
    payments = session.execute(select(Payment).where(Payment.customer_id == customer.id)
                               .order_by(Payment.received_at.desc()).limit(200)).scalars().all()
    for row in payments_out(session, payments):
        history.append({"type": row["kind"], "at": row["received_at"], **row})
    history.sort(key=lambda r: r["at"], reverse=True)
    overdue = sum(d["figures"]["overdue_vnd"] for d in data.values())
    hide_phone = not permissions.has(session, ctx, "customers.contact")
    return {
        "customer": {"id": customer.id, "full_name": customer.full_name,
                     "phone": None if hide_phone else customer.phone},
        "charged_vnd": figures["charged"], "paid_vnd": figures["paid"], "balance_vnd": figures["balance"],
        "overdue_vnd": overdue,
        "plans": [plan_out(session, p, data[p.id]) for p in plans],
        "refund_requests": refund_requests_out(session, ctx, session.execute(
            select(RefundRequest).where(RefundRequest.customer_id == customer.id, RefundRequest.status == "pending")
            .order_by(RefundRequest.requested_at)).scalars().all()) if _sees_refunds(session, ctx) else [],
        "history": history[:200],
    }


def debts(session: Session, ctx: TenantContext, branch_id: str) -> dict:
    """Customers who owe money (or have paid in advance) and have dealt with this branch."""
    if not can_see_debts(session, ctx):
        raise Forbidden("Your role cannot see receivables", code="permission_denied")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    ids = set(session.execute(select(Booking.customer_id).where(Booking.branch_id == branch_id,
                                                                Booking.status == "completed")).scalars())
    ids |= set(session.execute(select(TreatmentPlan.customer_id).where(TreatmentPlan.branch_id == branch_id)).scalars())
    ids |= set(session.execute(select(Payment.customer_id).where(Payment.branch_id == branch_id)).scalars())
    figures = balances(session, ctx.organization_id, list(ids))
    plans = session.execute(select(TreatmentPlan).where(TreatmentPlan.customer_id.in_(ids),
                                                        TreatmentPlan.status.in_(("accepted", "completed")))
                            ).scalars().all() if ids else []
    plan_data = _plans_for(session, plans, today)
    per_customer: dict[str, dict] = defaultdict(lambda: {"overdue_vnd": 0, "next_due": None, "plans": 0})
    for p in plans:
        f = plan_data[p.id]["figures"]
        row = per_customer[p.customer_id]
        row["overdue_vnd"] += f["overdue_vnd"]
        row["plans"] += 1
        if f["next_due"] and (row["next_due"] is None or f["next_due"]["day"] < row["next_due"]["day"]):
            row["next_due"] = f["next_due"]
    last_paid = dict(session.execute(select(Payment.customer_id, func.max(Payment.received_at)).where(
        Payment.customer_id.in_(ids), Payment.kind == "payment", Payment.voided_at.is_(None))
        .group_by(Payment.customer_id)).all()) if ids else {}
    customers = {c.id: c for c in session.execute(select(Customer).where(Customer.id.in_(ids))).scalars()} if ids else {}
    owing, credit = [], []
    for cid, f in figures.items():
        extra = per_customer.get(cid, {"overdue_vnd": 0, "next_due": None, "plans": 0})
        row = {"customer_id": cid, "full_name": customers[cid].full_name, "phone": customers[cid].phone,
               "charged_vnd": f["charged"], "paid_vnd": f["paid"],
               "balance_vnd": f["balance"], "overdue_vnd": min(extra["overdue_vnd"], max(f["balance"], 0)),
               "next_due": extra["next_due"], "open_plans": extra["plans"], "last_payment_at": last_paid.get(cid)}
        if f["balance"] > 0:
            owing.append(row)
        elif f["balance"] < 0:
            credit.append(row)
    owing.sort(key=lambda r: (-r["overdue_vnd"], -r["balance_vnd"]))
    credit.sort(key=lambda r: r["balance_vnd"])
    return {
        "owing": owing, "credit": credit,
        "owed_vnd": sum(r["balance_vnd"] for r in owing),
        "overdue_vnd": sum(r["overdue_vnd"] for r in owing),
        "overdue_customers": len([r for r in owing if r["overdue_vnd"] > 0]),
        "credit_vnd": -sum(r["balance_vnd"] for r in credit),
    }


# ------------------------------------------------------------------ cash drawer


def _open_payments(session: Session, branch_id: str) -> list[Payment]:
    return session.execute(select(Payment).where(Payment.branch_id == branch_id, Payment.cash_closing_id.is_(None),
                                                 Payment.voided_at.is_(None))
                           .order_by(Payment.received_at)).scalars().all()


def _open_expenses(session: Session, branch_id: str) -> list[Expense]:
    """Cash paid out of the drawer (phase 2 expenses) since the last closing."""
    return session.execute(select(Expense).where(Expense.branch_id == branch_id, Expense.method == "cash",
                                                 Expense.cash_closing_id.is_(None), Expense.voided_at.is_(None))
                           .order_by(Expense.paid_at)).scalars().all()


def _last_closing(session: Session, branch_id: str) -> CashClosing | None:
    return session.execute(select(CashClosing).where(CashClosing.branch_id == branch_id)
                           .order_by(CashClosing.closed_at.desc()).limit(1)).scalar_one_or_none()


def _drawer_figures(payments: list[Payment], expenses: list[Expense], last: CashClosing | None) -> dict:
    cash_in = sum(p.amount_vnd for p in payments if p.method == "cash" and p.kind == "payment")
    cash_out = sum(p.amount_vnd for p in payments if p.method == "cash" and p.kind == "refund")
    cash_expenses = sum(e.amount_vnd for e in expenses)
    opening = last.kept_cash_vnd if last else 0
    return {
        "opening_cash_vnd": opening, "cash_in_vnd": cash_in, "cash_out_vnd": cash_out,
        "cash_expenses_vnd": cash_expenses, "expense_count": len(expenses),
        "expected_cash_vnd": opening + cash_in - cash_out - cash_expenses,
        "transfer_vnd": sum(_signed(p) for p in payments if p.method == "bank_transfer"),
        "card_vnd": sum(_signed(p) for p in payments if p.method == "card"),
        "ewallet_vnd": sum(_signed(p) for p in payments if p.method == "ewallet"),
        "payment_count": len(payments),
        "unconfirmed_count": len([p for p in payments if p.method != "cash" and p.confirmed_at is None]),
    }


def drawer(session: Session, ctx: TenantContext, branch_id: str) -> dict:
    """What should be in the drawer now: opening cash + cash taken − cash refunded − cash expenses since
    the last closing."""
    ctx = permissions.require(session, ctx, "payments.view")
    load_branch(session, ctx, branch_id)
    last = _last_closing(session, branch_id)
    payments = _open_payments(session, branch_id)
    expenses = _open_expenses(session, branch_id)
    users = _user_names(session, {e.recorded_by_user_id for e in expenses})
    return {**_drawer_figures(payments, expenses, last), "since": last.closed_at if last else None,
            "payments": payments_out(session, payments),
            "expenses": [{"id": e.id, "voucher_no": e.voucher_no, "description": e.description,
                          "category": e.category, "amount_vnd": e.amount_vnd, "paid_at": e.paid_at,
                          "recorded_by": users.get(e.recorded_by_user_id)} for e in expenses],
            "last_closing": closing_out(session, last) if last else None}


def close_drawer(session: Session, ctx: TenantContext, branch_id: str, *, counted_cash_vnd: int, kept_cash_vnd: int,
                 payment_count: int, note: str | None = None, expense_count: int | None = None) -> CashClosing:
    """Count the drawer. ``payment_count`` is what the person saw: if a receipt came in meanwhile, they
    recount. A difference needs a note. Receipts in a closed drawer can no longer be cancelled."""
    ctx = permissions.require(session, ctx, "payments.close_drawer")
    load_branch(session, ctx, branch_id)
    _money(counted_cash_vnd, positive=False)
    _money(kept_cash_vnd, positive=False)
    if kept_cash_vnd > counted_cash_vnd:
        raise InvalidRequest("Cannot keep more than was counted", code="kept_more_than_counted")
    last = _last_closing(session, branch_id)
    payments = _open_payments(session, branch_id)
    expenses = _open_expenses(session, branch_id)
    if len(payments) != payment_count or (expense_count is not None and len(expenses) != expense_count):
        raise Conflict("Receipts changed while counting; check again", code="drawer_changed",
                       details={"payment_count": len(payments), "expense_count": len(expenses)})
    figures = _drawer_figures(payments, expenses, last)
    figures.pop("expense_count")
    note = _clean(note, 500)
    if counted_cash_vnd != figures["expected_cash_vnd"] and not note:
        raise InvalidRequest("Explain the difference", code="closing_note_required",
                             details={"difference_vnd": counted_cash_vnd - figures["expected_cash_vnd"]})
    closing = CashClosing(organization_id=ctx.organization_id, branch_id=branch_id, closed_at=timeutil.now(),
                          closed_by_user_id=ctx.user_id, period_start=last.closed_at if last else None,
                          counted_cash_vnd=counted_cash_vnd, kept_cash_vnd=kept_cash_vnd, note=note,
                          **{k: v for k, v in figures.items()})
    session.add(closing)
    session.flush()
    for p in payments:
        p.cash_closing_id = closing.id
    for e in expenses:
        e.cash_closing_id = closing.id
    session.commit()
    return closing


def closing_out(session: Session, c: CashClosing) -> dict:
    by = _user_names(session, {c.closed_by_user_id})
    return {
        "id": c.id, "closed_at": c.closed_at, "closed_by": by.get(c.closed_by_user_id), "period_start": c.period_start,
        "opening_cash_vnd": c.opening_cash_vnd, "cash_in_vnd": c.cash_in_vnd, "cash_out_vnd": c.cash_out_vnd,
        "cash_expenses_vnd": c.cash_expenses_vnd,
        "expected_cash_vnd": c.expected_cash_vnd, "counted_cash_vnd": c.counted_cash_vnd,
        "difference_vnd": c.difference_vnd, "kept_cash_vnd": c.kept_cash_vnd,
        "handed_over_vnd": c.counted_cash_vnd - c.kept_cash_vnd, "transfer_vnd": c.transfer_vnd,
        "card_vnd": c.card_vnd, "ewallet_vnd": c.ewallet_vnd, "payment_count": c.payment_count,
        "unconfirmed_count": c.unconfirmed_count, "note": c.note,
    }


def closings(session: Session, ctx: TenantContext, branch_id: str, limit: int = 30) -> list[dict]:
    ctx = permissions.require(session, ctx, "payments.view")
    load_branch(session, ctx, branch_id)
    rows = session.execute(select(CashClosing).where(CashClosing.branch_id == branch_id)
                           .order_by(CashClosing.closed_at.desc()).limit(limit)).scalars().all()
    return [closing_out(session, c) for c in rows]


# ------------------------------------------------------------------ daily report facts


def report_facts(session: Session, branch: Branch, day: date) -> dict:
    """Money lines of the evening report: collected today, overdue debts, a drawer left open."""
    start, end = timeutil.range_bounds(day, day, branch.timezone)
    live = session.execute(select(Payment).where(Payment.branch_id == branch.id, Payment.voided_at.is_(None),
                                                 Payment.received_at >= start, Payment.received_at < end)).scalars().all()
    by_method = {m: sum(_signed(p) for p in live if p.method == m) for m in PAYMENT_METHODS}
    oldest_open = session.execute(select(func.min(Payment.received_at)).where(
        Payment.branch_id == branch.id, Payment.cash_closing_id.is_(None), Payment.voided_at.is_(None),
        Payment.method == "cash")).scalar_one()
    closings_today = session.execute(select(CashClosing).where(CashClosing.branch_id == branch.id,
                                                               CashClosing.closed_at >= start,
                                                               CashClosing.closed_at < end)).scalars().all()
    ids = set(session.execute(select(TreatmentPlan.customer_id).where(
        TreatmentPlan.branch_id == branch.id, TreatmentPlan.status.in_(("accepted", "completed")))).scalars())
    overdue_customers, overdue_vnd = 0, 0
    if ids:
        plans = session.execute(select(TreatmentPlan).where(TreatmentPlan.customer_id.in_(ids),
                                                            TreatmentPlan.status.in_(("accepted", "completed")))
                                ).scalars().all()
        data = _plans_for(session, plans, day)
        per: dict[str, int] = defaultdict(int)
        for p in plans:
            per[p.customer_id] += data[p.id]["figures"]["overdue_vnd"]
        owed = balances(session, branch.organization_id, list(per))
        for cid, amount in per.items():
            amount = min(amount, max(owed.get(cid, {"balance": 0})["balance"], 0))
            if amount > 0:
                overdue_customers += 1
                overdue_vnd += amount
    return {
        "collected_vnd": sum(by_method.values()), "collected_by_method": by_method,
        # ISO text: the facts are stored as JSON.
        "drawer_open_since": oldest_open.astimezone(timeutil.zone(branch.timezone)).date().isoformat()
        if oldest_open is not None and oldest_open < start else None,
        "drawer_difference_vnd": sum(c.difference_vnd for c in closings_today),
        "overdue_customers": overdue_customers, "overdue_vnd": overdue_vnd,
    }
