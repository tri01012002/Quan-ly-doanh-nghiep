"""E-invoices that make themselves: drafted, numbered, signed with the company's certificate and sent, with nobody
pressing a button and no invoice provider in between.

When (Cấu hình > Hóa đơn & thuế):
* ``paid``: as soon as the work is done and the customer owes nothing;
* ``completed``: as soon as the work is done, paid or not;
* and, if turned on, one summary invoice each evening for whatever nobody took an invoice for.

Taking a payment or finishing a visit calls ``after_change`` at once; the background worker goes over everything again,
so nothing is missed if that call failed. A failure never blocks the payment: it is logged, and the owner and the
accountants are told once a day. One run at a time per spa (a lease on the settings row), and work already on an
invoice is never offered again, so nothing is invoiced twice.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import DomainError, InvalidRequest, NotFound
from spa.models import (
    Branch, Customer, CustomerInvoiceProfile, Invoice, InvoiceLine, InvoiceSetting, Membership, Payment,
    TreatmentPlanItem,
)
from spa.services import automation, finance, invoices, permissions
from spa.services import customers as customer_records
from spa.tenancy import TenantContext

logger = logging.getLogger(__name__)
KEY = "auto_invoices"
LEASE = timedelta(seconds=90)


def _owner(session: Session, organization_id: str) -> TenantContext | None:
    """Automatic invoices are signed on the owner's behalf: it is the company's certificate."""
    user_id = session.execute(select(Membership.user_id).where(
        Membership.organization_id == organization_id, Membership.role == "owner",
        Membership.status == "active")).scalars().first()
    return TenantContext(user_id=user_id, organization_id=organization_id, role="owner") if user_id else None


def _claim(session: Session, setting: InvoiceSetting) -> bool:
    now = timeutil.now()
    changed = session.execute(update(InvoiceSetting).where(
        InvoiceSetting.id == setting.id,
        or_(InvoiceSetting.auto_lock_until.is_(None), InvoiceSetting.auto_lock_until < now))
        .values(auto_lock_until=now + LEASE).execution_options(synchronize_session=False)).rowcount
    session.commit()
    return changed == 1


def _release(session: Session, setting_id: str) -> None:
    session.rollback()
    session.execute(update(InvoiceSetting).where(InvoiceSetting.id == setting_id).values(auto_lock_until=None)
                    .execution_options(synchronize_session=False))
    session.commit()


def _ready(session: Session, organization_id: str) -> InvoiceSetting | None:
    setting = invoices._settings(session, organization_id)
    if setting is None or (setting.auto_issue == "off" and not setting.auto_summary):
        return None
    return setting if automation.enabled(session, organization_id, KEY) else None


def _failed(session: Session, organization_id: str, branch: Branch, event: str, message: str,
            customer_id: str | None = None) -> None:
    today = timeutil.local_today(branch.timezone)
    if automation.once(session, organization_id, KEY, f"failed:{event}:{today}", status="failed", detail=message,
                       customer_id=customer_id):
        automation.notify(session, organization_id,
                          automation.people(session, organization_id, ("owner", "accountant", "chief_accountant"), branch.id),
                          "Chưa tự xuất được hóa đơn", message)
    session.commit()


def _issue(session: Session, ctx: TenantContext, branch: Branch, make, event: str, customer_id: str | None = None) -> Invoice | None:
    """Draft with ``make`` then number and sign. If signing fails the draft is removed, so the work goes back to the
    list instead of sitting in a draft nobody knows about."""
    draft_id = None
    try:
        draft = make()
        draft_id = draft.id
        draft.is_auto = True
        session.commit()
        invoice = invoices.issue(session, ctx, draft_id)
    except Exception as exc:
        session.rollback()
        left = session.get(Invoice, draft_id) if draft_id else None
        if left is not None and left.status == "draft":
            invoices.delete_draft(session, ctx, draft_id)
        if not isinstance(exc, DomainError):
            logger.exception("automatic invoice failed")
        _failed(session, ctx.organization_id, branch, event, f"{getattr(exc, 'code', 'lỗi hệ thống')}: {exc}"[:480], customer_id)
        return None
    automation.once(session, ctx.organization_id, KEY, f"issued:{invoice.id}", customer_id=customer_id,
                    status="failed" if invoice.status == "rejected" else "done",
                    detail=f"Hóa đơn {invoice.symbol}-{invoice.number}: {invoices.STATUS_TEXT[invoice.status]}")
    session.commit()
    return invoice


def held_customers(session: Session, organization_id: str) -> set[str]:
    return set(session.execute(select(CustomerInvoiceProfile.customer_id).where(
        CustomerInvoiceProfile.organization_id == organization_id,
        CustomerInvoiceProfile.auto_invoice.is_(False))).scalars())


def _customers(session: Session, ctx: TenantContext, setting: InvoiceSetting, branch: Branch,
               customer_id: str | None) -> list[Invoice]:
    rows = invoices._work(session, branch, setting, customer_id=customer_id)
    by_customer: dict[str, list[dict]] = {}
    for r in rows:
        by_customer.setdefault(r["customer_id"], []).append(r)
    held = held_customers(session, ctx.organization_id)
    owing = finance.balances(session, ctx.organization_id, list(by_customer)) if by_customer else {}
    made = []
    for cid, work in by_customer.items():
        if cid in held or (setting.auto_issue == "paid" and owing.get(cid, {"balance": 0})["balance"] > 0):
            continue
        profile = session.get(CustomerInvoiceProfile, cid)
        buyer = {k: getattr(profile, k) for k in ("buyer_name", "buyer_company", "buyer_tax_code", "buyer_address",
                                                  "buyer_email") if getattr(profile, k)} if profile else {}
        invoice = _issue(session, ctx, branch, lambda: invoices.create_for_customer(
            session, ctx, branch_id=branch.id, customer_id=cid, work_keys=[w["key"] for w in work], **buyer),
            f"customer:{cid}", cid)
        if invoice is not None:
            made.append(invoice)
    return made


def _summaries(session: Session, ctx: TenantContext, setting: InvoiceSetting, branch: Branch) -> list[Invoice]:
    """Yesterday and before at any time, today once the hour set has come."""
    local = timeutil.now().astimezone(timeutil.zone(branch.timezone))
    held = held_customers(session, ctx.organization_id)
    days = sorted({r["work_day"] for r in invoices._work(session, branch, setting) if r["customer_id"] not in held})
    made = []
    for day in days:
        if day > local.date() or (day == local.date() and local.strftime("%H:%M") < setting.auto_summary_time):
            continue
        invoice = _issue(session, ctx, branch, lambda: invoices.create_day_summary(
            session, ctx, branch_id=branch.id, day=day, exclude_customers=held), f"summary:{branch.id}:{day}")
        if invoice is not None:
            made.append(invoice)
    return made


def _run(session: Session, organization_id: str, *, branch_id: str | None = None, customer_id: str | None = None,
         summaries: bool = True) -> list[Invoice]:
    setting = _ready(session, organization_id)
    ctx = _owner(session, organization_id)
    if setting is None or ctx is None:
        return []
    branches = [b for b in session.execute(select(Branch).where(
        Branch.organization_id == organization_id, Branch.is_active.is_(True))).scalars()
        if branch_id in (None, b.id)]
    if not invoices.settings_out(setting)["can_sign"]:
        if branches and any(invoices._work(session, b, setting, customer_id=customer_id) for b in branches):
            _failed(session, organization_id, branches[0], "certificate",
                    "Chưa có chứng thư số còn hạn để ký: vào Cấu hình → Hóa đơn & thuế.")
        return []
    setting_id = setting.id
    if not _claim(session, setting):
        return []  # another run is on it, and the next pass picks up what is left
    made: list[Invoice] = []
    try:
        for branch in branches:
            if setting.auto_issue != "off":
                made += _customers(session, ctx, setting, branch, customer_id)
            if summaries and setting.auto_summary:
                made += _summaries(session, ctx, setting, branch)
    finally:
        _release(session, setting_id)
    return made


def after_change(session: Session, organization_id: str, branch_id: str, customer_id: str) -> list[str]:
    """Called right after money came in or work was done. Never raises: the payment stands whatever happens here."""
    try:
        return [i.id for i in _run(session, organization_id, branch_id=branch_id, customer_id=customer_id, summaries=False)]
    except Exception:
        session.rollback()
        logger.exception("automatic invoicing after a payment or visit failed")
        return []


def run_organization(session: Session, organization_id: str) -> dict[str, int]:
    before = timeutil.now()
    made = _run(session, organization_id)
    invoices.transmit_due(session, organization_id)
    from spa.models import AutomationRun  # noqa: PLC0415

    failed = len(session.execute(select(AutomationRun.id).where(
        AutomationRun.organization_id == organization_id, AutomationRun.key == KEY, AutomationRun.status == "failed",
        AutomationRun.created_at >= before)).all())
    return {"issued": len(made), "failed": failed}


def run_due(session: Session) -> dict[str, int]:
    """Background job: every spa that turned automatic invoicing on, and signed invoices waiting to be sent."""
    total = {"issued": 0, "failed": 0}
    for org in session.execute(select(InvoiceSetting.organization_id)).scalars().all():
        for k, v in run_organization(session, org).items():
            total[k] += v
    return total


# --------------------------------------------------------------------------- what a customer wants on every invoice


def _customer(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or \
            not customer_records.can_serve(session, ctx, customer.id):
        raise NotFound("Customer not found", code="customer_not_yours")
    return customer


def _may_edit(session: Session, ctx: TenantContext) -> None:
    if not permissions.has(session, ctx, "payments.collect"):
        permissions.require(session, ctx, "invoices.edit")


PROFILE = ("buyer_name", "buyer_company", "buyer_tax_code", "buyer_address", "buyer_email", "auto_invoice")


def get_profile(session: Session, ctx: TenantContext, customer_id: str) -> dict:
    _may_edit(session, ctx)
    customer = _customer(session, ctx, customer_id)
    profile = session.get(CustomerInvoiceProfile, customer.id)
    setting = invoices._settings(session, ctx.organization_id)
    out = {k: getattr(profile, k) if profile else None for k in PROFILE}
    out["auto_invoice"] = profile.auto_invoice if profile else True
    out["auto_issue"] = setting.auto_issue if setting and automation.enabled(session, ctx.organization_id, KEY) else "off"
    return out


def save_profile(session: Session, ctx: TenantContext, customer_id: str, **fields) -> dict:
    _may_edit(session, ctx)
    customer = _customer(session, ctx, customer_id)
    checked = Invoice(payment_method="TM/CK")  # never saved: runs the same checks as a real buyer
    invoices._buyer(checked, {k: fields.get(k) or "" for k in PROFILE if k != "auto_invoice"})
    if checked.buyer_company and not checked.buyer_tax_code:
        raise InvalidRequest("A company buyer needs its tax code", code="buyer_tax_code_required")
    profile = session.get(CustomerInvoiceProfile, customer.id)
    if profile is None:
        profile = CustomerInvoiceProfile(customer_id=customer.id, organization_id=ctx.organization_id)
        session.add(profile)
    for key in PROFILE:
        setattr(profile, key, bool(fields.get(key, True)) if key == "auto_invoice" else getattr(checked, key))
    profile.updated_at = timeutil.now()
    session.commit()
    return get_profile(session, ctx, customer_id)


def for_payment(session: Session, payment: Payment) -> dict | None:
    """The invoice that bills what this payment paid for, for the receipt."""
    q = select(Invoice).join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id).where(
        Invoice.organization_id == payment.organization_id, Invoice.status != "replaced",
        Invoice.kind.in_(("normal", "summary", "replacement")))
    if payment.booking_id:
        q = q.where(InvoiceLine.booking_id == payment.booking_id)
    elif payment.plan_id:
        q = q.where(InvoiceLine.plan_item_id.in_(select(TreatmentPlanItem.id).where(
            TreatmentPlanItem.plan_id == payment.plan_id)))
    else:
        q = q.where(Invoice.customer_id == payment.customer_id, Invoice.created_at >= payment.received_at)
    invoice = session.execute(q.order_by(Invoice.created_at.desc())).scalars().first()
    if invoice is None:
        return None
    return {"id": invoice.id, "status": invoice.status, "status_text": invoices.STATUS_TEXT[invoice.status],
            "number_text": f"{invoice.template}{invoice.symbol}-{invoice.number:08d}" if invoice.number else None,
            "lookup_code": invoice.lookup_code if invoice.status in invoices.ISSUED else None, "is_auto": invoice.is_auto}
