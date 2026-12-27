"""Money going out: expenses (phiếu chi), monthly fixed costs, suppliers and what is owed to them.

Owed to a supplier = goods received (not voided) + lab work received − payments to them (expenses in the
"supplier" category). Cash expenses come out of the front-desk drawer and are counted at closing.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Branch, Expense, GoodsReceipt, LabOrder, PayrollPeriod, RecurringExpense, Supplier, User
from spa.models.finance import PAYMENT_METHODS
from spa.models.inventory import EXPENSE_CATEGORIES, SUPPLIER_KINDS
from spa.services import commissions, periods, permissions
from spa.services.finance import _next_number
from spa.tenancy import TenantContext, load_branch

SPENDERS = ("owner", "manager", "accountant")
# The front desk may pay small things in cash from the drawer (water, parking, a courier).
PETTY_ROLES = ("receptionist",)
PETTY_LIMIT_VND = 1_000_000
PETTY_CATEGORIES = ("supplies", "utilities", "maintenance", "other")
VIEWERS = ("owner", "manager", "accountant", "receptionist")
SUPPLIER_EDITORS = ("owner", "manager", "accountant")
VOIDERS = ("owner", "manager", "accountant")


def _clean(text: str | None, limit: int) -> str | None:
    text = (text or "").strip()
    return text[:limit] or None


def _money(value: int | None) -> int:
    if value is None or not 1 <= value <= commissions.MAX_AMOUNT:
        raise InvalidRequest("Amount out of range", code="invalid_amount")
    return value


# ------------------------------------------------------------------ suppliers


def _supplier(session: Session, ctx: TenantContext, supplier_id: str | None) -> Supplier | None:
    if supplier_id is None:
        return None
    supplier = session.get(Supplier, supplier_id)
    if supplier is None or supplier.organization_id != ctx.organization_id:
        raise NotFound("Supplier not found", code="supplier_not_found")
    return supplier


def create_supplier(session: Session, ctx: TenantContext, *, name: str, kind: str = "material", phone: str | None = None,
                    tax_code: str | None = None, address: str | None = None, note: str | None = None) -> Supplier:
    ctx = permissions.require(session, ctx, "suppliers.add")
    if kind not in SUPPLIER_KINDS:
        raise InvalidRequest("Unknown supplier kind", code="invalid_supplier_kind")
    name = _clean(name, 200)
    if not name:
        raise InvalidRequest("The supplier needs a name", code="supplier_name")
    # SQLite's lower() leaves Vietnamese letters alone: compare in Python.
    existing = session.execute(select(Supplier.name).where(Supplier.organization_id == ctx.organization_id)).scalars()
    if any(n.casefold() == name.casefold() for n in existing):
        raise Conflict("A supplier with this name exists", code="supplier_exists")
    supplier = Supplier(organization_id=ctx.organization_id, name=name, kind=kind, phone=_clean(phone, 32),
                        tax_code=_clean(tax_code, 20), address=_clean(address, 500), note=_clean(note, 500))
    session.add(supplier)
    session.commit()
    return supplier


def update_supplier(session: Session, ctx: TenantContext, supplier_id: str, **fields) -> Supplier:
    ctx = permissions.require(session, ctx, "suppliers.edit")
    supplier = _supplier(session, ctx, supplier_id)
    for key, limit in (("phone", 32), ("tax_code", 20), ("address", 500), ("note", 500)):
        if key in fields:
            setattr(supplier, key, _clean(fields[key], limit))
    if fields.get("name") is not None:
        name = _clean(fields["name"], 200)
        if not name:
            raise InvalidRequest("The supplier needs a name", code="supplier_name")
        supplier.name = name
    if fields.get("kind") is not None:
        if fields["kind"] not in SUPPLIER_KINDS:
            raise InvalidRequest("Unknown supplier kind", code="invalid_supplier_kind")
        supplier.kind = fields["kind"]
    if fields.get("is_active") is not None:
        supplier.is_active = fields["is_active"]
    session.commit()
    return supplier


def supplier_balances(session: Session, organization_id: str) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(lambda: {"bought_vnd": 0, "paid_vnd": 0})
    for sid, total in session.execute(select(GoodsReceipt.supplier_id, func.sum(GoodsReceipt.total_vnd)).where(
            GoodsReceipt.organization_id == organization_id, GoodsReceipt.voided_at.is_(None))
            .group_by(GoodsReceipt.supplier_id)):
        out[sid]["bought_vnd"] += int(total or 0)
    for sid, total in session.execute(select(LabOrder.supplier_id, func.sum(LabOrder.cost_vnd)).where(
            LabOrder.organization_id == organization_id, LabOrder.received_at.is_not(None),
            LabOrder.status != "cancelled")
            .group_by(LabOrder.supplier_id)):
        out[sid]["bought_vnd"] += int(total or 0)
    for sid, total in session.execute(select(Expense.supplier_id, func.sum(Expense.amount_vnd)).where(
            Expense.organization_id == organization_id, Expense.voided_at.is_(None), Expense.category == "supplier",
            Expense.supplier_id.is_not(None)).group_by(Expense.supplier_id)):
        out[sid]["paid_vnd"] += int(total or 0)
    for row in out.values():
        row["owed_vnd"] = row["bought_vnd"] - row["paid_vnd"]
    return dict(out)


def list_suppliers(session: Session, ctx: TenantContext, *, include_inactive: bool = False) -> list[dict]:
    ctx = permissions.require(session, ctx, "suppliers.view")
    query = select(Supplier).where(Supplier.organization_id == ctx.organization_id).order_by(Supplier.name)
    if not include_inactive:
        query = query.where(Supplier.is_active.is_(True))
    balances = supplier_balances(session, ctx.organization_id)
    show_money = permissions.has(session, ctx, "expenses.view")
    rows = []
    for s in session.execute(query).scalars():
        b = balances.get(s.id, {"bought_vnd": 0, "paid_vnd": 0, "owed_vnd": 0})
        rows.append({"id": s.id, "name": s.name, "kind": s.kind, "phone": s.phone, "tax_code": s.tax_code,
                     "address": s.address, "note": s.note, "is_active": s.is_active,
                     **(b if show_money else {})})
    return rows


def supplier_statement(session: Session, ctx: TenantContext, supplier_id: str) -> dict:
    """Everything bought from and paid to one supplier, newest first."""
    ctx = permissions.require(session, ctx, "expenses.view")
    supplier = _supplier(session, ctx, supplier_id)
    entries = []
    for g in session.execute(select(GoodsReceipt).where(GoodsReceipt.supplier_id == supplier.id)).scalars():
        entries.append({"type": "goods", "id": g.id, "at": g.received_at, "ref": g.receipt_no, "invoice_no": g.invoice_no,
                        "amount_vnd": g.total_vnd, "voided": g.voided_at is not None})
    # Work that came back is owed, even if it was later sent back for a remake (the remake is a new order).
    for lab in session.execute(select(LabOrder).where(LabOrder.supplier_id == supplier.id,
                                                      LabOrder.received_at.is_not(None))).scalars():
        entries.append({"type": "lab", "id": lab.id, "at": lab.received_at or lab.sent_at, "ref": lab.description,
                        "amount_vnd": lab.cost_vnd, "voided": False})
    for e in session.execute(select(Expense).where(Expense.supplier_id == supplier.id,
                                                   Expense.category == "supplier")).scalars():
        entries.append({"type": "payment", "id": e.id, "at": e.paid_at, "ref": e.voucher_no, "amount_vnd": e.amount_vnd,
                        "method": e.method, "voided": e.voided_at is not None})
    entries.sort(key=lambda r: r["at"], reverse=True)
    balance = supplier_balances(session, ctx.organization_id).get(supplier.id, {"bought_vnd": 0, "paid_vnd": 0, "owed_vnd": 0})
    return {"supplier": {"id": supplier.id, "name": supplier.name, "kind": supplier.kind, "phone": supplier.phone},
            **balance, "entries": entries}


# ------------------------------------------------------------------ expenses


def record_expense(session: Session, ctx: TenantContext, *, branch_id: str, category: str, description: str,
                   amount_vnd: int, method: str, supplier_id: str | None = None, recurring_id: str | None = None,
                   period: str | None = None, paid_on: date | None = None, reference: str | None = None,
                   vat_vnd: int = 0, confirm_duplicate: bool = False) -> Expense:
    """Record money paid out. The front desk may pay small costs in cash; everything else is the owner,
    a manager or the accountant. Cash is today's (it leaves the drawer now); transfers can be entered later.
    A salary voucher for a month whose payroll expense is already recorded needs ``confirm_duplicate``."""
    ctx = permissions.require(session, ctx, "expenses.add")
    if not permissions.has(session, ctx, "expenses.large"):
        if method != "cash" or category not in PETTY_CATEGORIES or amount_vnd > PETTY_LIMIT_VND:
            raise Forbidden("The front desk only pays small costs in cash", code="petty_cash_only",
                            details={"limit_vnd": PETTY_LIMIT_VND})
    if category not in EXPENSE_CATEGORIES:
        raise InvalidRequest("Unknown category", code="invalid_category")
    if method not in PAYMENT_METHODS:
        raise InvalidRequest("Unknown payment method", code="invalid_method")
    _money(amount_vnd)
    description = _clean(description, 500)
    if not description:
        raise InvalidRequest("Say what the money was for", code="expense_description")
    branch = load_branch(session, ctx, branch_id)
    supplier = _supplier(session, ctx, supplier_id)
    if category == "supplier" and supplier is None:
        raise InvalidRequest("Choose the supplier being paid", code="supplier_required")
    if recurring_id is not None:
        recurring = session.get(RecurringExpense, recurring_id)
        if recurring is None or recurring.organization_id != ctx.organization_id or recurring.branch_id != branch_id:
            raise NotFound("Fixed cost not found", code="recurring_not_found")
    now = timeutil.now()
    today = timeutil.local_today(branch.timezone)
    if paid_on is not None and paid_on > today:
        raise InvalidRequest("Cannot record a payment in the future", code="expense_future")
    if method == "cash" and paid_on is not None and paid_on != today:
        raise InvalidRequest("Cash leaves the drawer today; record past cash as a count difference",
                             code="cash_expense_today")
    paid_at = now if paid_on in (None, today) else datetime.combine(
        paid_on, time(12), timeutil.zone(branch.timezone)).astimezone(timeutil.zone("UTC"))
    day = paid_on or today
    periods.ensure_open(session, ctx.organization_id, day, branch.timezone, "expense")
    period = period or f"{day.year:04d}-{day.month:02d}"
    if len(period) != 7 or period[4] != "-":
        raise InvalidRequest("Period is YYYY-MM", code="invalid_period")
    if category == "salary" and not confirm_duplicate:
        recorded = session.execute(select(Expense).join(PayrollPeriod, PayrollPeriod.expense_id == Expense.id).where(
            PayrollPeriod.branch_id == branch_id, PayrollPeriod.month == period,
            Expense.voided_at.is_(None))).scalar_one_or_none()
        if recorded is not None:
            raise Conflict("The payroll expense of this month is already recorded", code="salary_already_recorded",
                           details={"voucher_no": recorded.voucher_no, "amount_vnd": recorded.amount_vnd})
    if vat_vnd and (vat_vnd < 0 or vat_vnd >= amount_vnd):
        raise InvalidRequest("VAT must be part of the amount", code="invalid_vat_amount")
    if vat_vnd and category == "supplier":
        # Paying a supplier: the VAT is on the goods receipt already.
        raise InvalidRequest("Enter VAT on the goods receipt, not on the payment", code="vat_on_receipt")
    expense = Expense(
        organization_id=ctx.organization_id, branch_id=branch_id, category=category, description=description,
        amount_vnd=amount_vnd, vat_vnd=vat_vnd or 0, method=method, paid_at=paid_at, period=period,
        supplier_id=supplier.id if supplier else None, recurring_id=recurring_id, reference=_clean(reference, 100),
        recorded_by_user_id=ctx.user_id,
        voucher_no=_next_number(session, ctx.organization_id, "PC", day.year),
    )
    session.add(expense)
    session.commit()
    return expense


def _expense(session: Session, ctx: TenantContext, expense_id: str) -> Expense:
    expense = session.get(Expense, expense_id)
    if expense is None or expense.organization_id != ctx.organization_id:
        raise NotFound("Expense not found", code="expense_not_found")
    ctx.check_branch(expense.branch_id)
    return expense


def void_expense(session: Session, ctx: TenantContext, expense_id: str, reason: str | None) -> Expense:
    ctx = permissions.require(session, ctx, "expenses.void")
    expense = _expense(session, ctx, expense_id)
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why the voucher is cancelled", code="void_reason_required")
    if expense.voided_at is not None:
        raise Conflict("Already cancelled", code="expense_voided")
    periods.ensure_open_at(session, expense.branch_id, expense.paid_at, "expense")
    if expense.cash_closing_id is not None:
        raise Conflict("The drawer with this cash is closed", code="expense_in_closed_drawer")
    expense.voided_at = timeutil.now()
    expense.voided_by_user_id = ctx.user_id
    expense.void_reason = reason
    session.commit()
    return expense


def expenses_out(session: Session, rows: list[Expense]) -> list[dict]:
    users = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({u for e in rows for u in (e.recorded_by_user_id, e.voided_by_user_id) if u}))).all()) if rows else {}
    suppliers = dict(session.execute(select(Supplier.id, Supplier.name).where(
        Supplier.id.in_({e.supplier_id for e in rows if e.supplier_id}))).all()) if rows else {}
    return [{
        "id": e.id, "voucher_no": e.voucher_no, "category": e.category, "description": e.description,
        "amount_vnd": e.amount_vnd, "vat_vnd": e.vat_vnd, "method": e.method, "paid_at": e.paid_at, "period": e.period,
        "supplier_id": e.supplier_id, "supplier_name": suppliers.get(e.supplier_id), "recurring_id": e.recurring_id,
        "reference": e.reference, "recorded_by": users.get(e.recorded_by_user_id), "closed": e.cash_closing_id is not None,
        "voided_at": e.voided_at, "voided_by": users.get(e.voided_by_user_id), "void_reason": e.void_reason,
    } for e in rows]


def list_expenses(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date,
                  category: str | None = None) -> dict:
    ctx = permissions.require(session, ctx, "expenses.view")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(Expense).where(Expense.branch_id == branch_id, Expense.paid_at >= start, Expense.paid_at < end)
    if category:
        query = query.where(Expense.category == category)
    if not permissions.has(session, ctx, "expenses.large"):  # whoever only pays small costs sees their own
        query = query.where(Expense.recorded_by_user_id == ctx.user_id)
    rows = session.execute(query.order_by(Expense.paid_at.desc())).scalars().all()
    live = [e for e in rows if e.voided_at is None]
    by_category: dict[str, int] = defaultdict(int)
    for e in live:
        by_category[e.category] += e.amount_vnd
    return {
        "total_vnd": sum(e.amount_vnd for e in live),
        "costs_vnd": sum(e.amount_vnd for e in live if e.category != "supplier"),
        "supplier_payments_vnd": by_category.get("supplier", 0),
        "by_category": dict(by_category), "expenses": expenses_out(session, rows),
    }


# ------------------------------------------------------------------ fixed monthly costs


def create_recurring(session: Session, ctx: TenantContext, *, branch_id: str, name: str, category: str, amount_vnd: int,
                     day_of_month: int, method: str = "bank_transfer", supplier_id: str | None = None) -> RecurringExpense:
    ctx = permissions.require(session, ctx, "expenses.recurring")
    load_branch(session, ctx, branch_id)
    if category not in EXPENSE_CATEGORIES or category == "supplier":
        raise InvalidRequest("Unknown category", code="invalid_category")
    if not 1 <= day_of_month <= 28:
        raise InvalidRequest("Day 1 to 28", code="invalid_day_of_month")
    _money(amount_vnd)
    _supplier(session, ctx, supplier_id)
    name = _clean(name, 200)
    if not name:
        raise InvalidRequest("The fixed cost needs a name", code="expense_description")
    row = RecurringExpense(organization_id=ctx.organization_id, branch_id=branch_id, name=name, category=category,
                           amount_vnd=amount_vnd, day_of_month=day_of_month, method=method, supplier_id=supplier_id)
    session.add(row)
    session.commit()
    return row


def update_recurring(session: Session, ctx: TenantContext, recurring_id: str, **fields) -> RecurringExpense:
    ctx = permissions.require(session, ctx, "expenses.recurring")
    row = session.get(RecurringExpense, recurring_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Fixed cost not found", code="recurring_not_found")
    ctx.check_branch(row.branch_id)
    if fields.get("amount_vnd") is not None:
        row.amount_vnd = _money(fields["amount_vnd"])
    if fields.get("day_of_month") is not None:
        if not 1 <= fields["day_of_month"] <= 28:
            raise InvalidRequest("Day 1 to 28", code="invalid_day_of_month")
        row.day_of_month = fields["day_of_month"]
    if fields.get("name") is not None:
        row.name = _clean(fields["name"], 200) or row.name
    if fields.get("is_active") is not None:
        row.is_active = fields["is_active"]
    if fields.get("method") in PAYMENT_METHODS:
        row.method = fields["method"]
    session.commit()
    return row


def recurring_status(session: Session, ctx: TenantContext, branch_id: str, month: str | None = None) -> list[dict]:
    """Fixed costs of a month and whether each was paid (an expense linked to it for that month)."""
    ctx = permissions.require(session, ctx, "expenses.view")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    month = month or f"{today.year:04d}-{today.month:02d}"
    year, mon = int(month[:4]), int(month[5:7])
    rows = session.execute(select(RecurringExpense).where(RecurringExpense.branch_id == branch_id)
                           .order_by(RecurringExpense.day_of_month)).scalars().all()
    paid = {}
    if rows:
        for e in session.execute(select(Expense).where(Expense.recurring_id.in_([r.id for r in rows]),
                                                       Expense.period == month, Expense.voided_at.is_(None))).scalars():
            paid[e.recurring_id] = e
    out = []
    for r in rows:
        if not r.is_active and r.id not in paid:
            continue
        due = date(year, mon, r.day_of_month)
        e = paid.get(r.id)
        out.append({"id": r.id, "name": r.name, "category": r.category, "amount_vnd": r.amount_vnd, "method": r.method,
                    "day_of_month": r.day_of_month, "due_day": due, "is_active": r.is_active, "supplier_id": r.supplier_id,
                    "paid": e is not None, "expense_id": e.id if e else None,
                    "paid_amount_vnd": e.amount_vnd if e else None,
                    "overdue": e is None and due < today, "due_soon": e is None and today <= due <= date.fromordinal(today.toordinal() + 3)})
    return out


# ------------------------------------------------------------------ daily report


def report_facts(session: Session, branch: Branch, day: date) -> dict:
    start, end = timeutil.range_bounds(day, day, branch.timezone)
    rows = session.execute(select(Expense).where(Expense.branch_id == branch.id, Expense.voided_at.is_(None),
                                                 Expense.paid_at >= start, Expense.paid_at < end)).scalars().all()
    by_category: dict[str, int] = defaultdict(int)
    for e in rows:
        by_category[e.category] += e.amount_vnd
    month = f"{day.year:04d}-{day.month:02d}"
    recurring = session.execute(select(RecurringExpense).where(RecurringExpense.branch_id == branch.id,
                                                               RecurringExpense.is_active.is_(True))).scalars().all()
    paid_ids = {rid for (rid,) in session.execute(select(Expense.recurring_id).where(
        Expense.branch_id == branch.id, Expense.period == month, Expense.voided_at.is_(None),
        Expense.recurring_id.is_not(None)))}
    due = [r.name for r in recurring if r.id not in paid_ids and r.day_of_month <= min(day.day + 3, 28)]
    return {"expenses_vnd": sum(by_category.values()), "expenses_by_category": dict(by_category),
            "fixed_costs_due": due}
