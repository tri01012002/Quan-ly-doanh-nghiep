"""E-invoices: settings and certificate, invoices for a customer who asks, the summary of the day for those
who do not (Nghị định 123/2020, Điều 9 khoản 4 điểm n as amended by Nghị định 70/2025: a clinic with
software that records each visit and receipt makes one invoice at the end of the day for the services of
people who took no invoice), numbering, signing, sending, replacement and adjustment.

What gets billed is the work done: a completed booking that is not part of a treatment plan, or a plan line
marked done (as in the profit page). Each line remembers the work it bills, so nothing is billed twice.
"""

from __future__ import annotations

import base64
import logging
import html
import math
import re
import secrets
from collections import defaultdict
from datetime import date, timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    Customer,
    Invoice,
    InvoiceLine,
    InvoiceSendAttempt,
    InvoiceSeries,
    InvoiceSetting,
    Service,
    TreatmentPlan,
    TreatmentPlanItem,
)
from spa.models.catalog import VAT_GROUP
from spa.models.invoice import AUTO_ISSUE, GATEWAYS, VAT_RATES
from spa.services import customers as customer_records, permissions
from spa.services import einvoice_xml
from spa.services.finance import amount_in_words
from spa.tenancy import TenantContext, load_branch

logger = logging.getLogger(__name__)

ISSUERS = ("owner", "manager", "accountant", "receptionist")
CORRECTORS = ("owner", "manager", "accountant")
ISSUED = ("signed", "sent", "coded")
TAX_CODE = re.compile(r"^(\d{10}(-\d{3})?|\d{12})$")
ID_NUMBER = re.compile(r"^\d{12}$")
LETTERS = re.compile(r"^[A-Z]{2}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
NO_INVOICE_BUYER = "Người mua không lấy hóa đơn"
STATUS_TEXT = {"draft": "Nháp", "signed": "Đã ký, chờ gửi cơ quan thuế", "sent": "Đã gửi, chờ cấp mã",
               "coded": "Đã có mã cơ quan thuế", "rejected": "Cơ quan thuế từ chối", "replaced": "Đã bị thay thế"}
KIND_TEXT = {"normal": "Hóa đơn", "summary": "Hóa đơn tổng cuối ngày", "replacement": "Hóa đơn thay thế",
             "adjustment": "Hóa đơn điều chỉnh"}
SETTING_FIELDS = ("legal_name", "tax_code", "address", "phone", "email", "bank_account", "bank_name",
                  "series_letters", "prices_include_vat", "vat_dental", "vat_spa", "vat_aesthetic", "vat_other",
                  "cit_rate", "gateway", "start_day", "api_url", "auto_issue", "auto_summary", "auto_summary_time")
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
API_URL = re.compile(r"^(https://[^\s/]+|http://(localhost|127\.0\.0\.1)(:\d+)?)(/\S*)?$")


def _clean(text: str | None, limit: int) -> str | None:
    text = (text or "").strip()
    return text[:limit] or None


# ------------------------------------------------------------------ settings and certificate


def _settings(session: Session, organization_id: str) -> InvoiceSetting | None:
    return session.execute(select(InvoiceSetting).where(
        InvoiceSetting.organization_id == organization_id)).scalar_one_or_none()


def _require_settings(session: Session, organization_id: str) -> InvoiceSetting:
    setting = _settings(session, organization_id)
    if setting is None:
        raise Conflict("Set up the seller details for invoices first", code="invoice_settings_missing")
    return setting


def settings_out(setting: InvoiceSetting | None, today: date | None = None) -> dict:
    if setting is None:
        return {"configured": False, "can_sign": False, "warnings": ["Chưa nhập thông tin người bán."]}
    warnings = []
    now = timeutil.now()
    has_cert = bool(setting.certificate_p12)
    expired = has_cert and setting.certificate_not_after is not None and setting.certificate_not_after <= now
    if not has_cert:
        warnings.append("Chưa có chứng thư số để ký hóa đơn.")
    elif expired:
        warnings.append("Chứng thư số đã hết hạn: hóa đơn không ký được.")
    elif setting.certificate_not_after and (setting.certificate_not_after - now).days <= 30:
        warnings.append(f"Chứng thư số hết hạn sau {(setting.certificate_not_after - now).days} ngày.")
    if setting.certificate_is_test:
        warnings.append("Đang dùng chứng thư THỬ: hóa đơn ký ra không có giá trị pháp lý.")
    if setting.gateway == "demo":
        warnings.append("Đang gửi giả lập: mã cơ quan thuế là mã thử, hóa đơn chưa được gửi thật.")
    elif setting.gateway == "sandbox":
        warnings.append("Đang gửi nhà cung cấp hóa đơn THỬ (sandbox): kiểm tra dữ liệu và từ chối như thật, "
                        "nhưng mã cấp ra là mã thử, hóa đơn chưa được gửi cơ quan thuế.")
    elif setting.gateway == "manual":
        warnings.append("Gửi thủ công: tải XML đã ký và gửi qua dịch vụ truyền nhận (T-VAN), rồi ghi lại mã cơ quan thuế.")
    elif setting.gateway == "api":
        warnings.append("Gửi tự động qua kết nối trực tiếp." if setting.api_url
                        else "Chưa nhập địa chỉ kết nối: hóa đơn ký xong sẽ nằm chờ gửi.")
    if setting.auto_issue != "off" and not (has_cert and not expired):
        warnings.append("Đang bật tự xuất hóa đơn nhưng chưa ký được: hóa đơn sẽ không tự ra cho tới khi có chứng thư số.")
    return {
        "configured": True, "has_api_token": bool(setting.api_token), "can_sign": has_cert and not expired,
        **{k: getattr(setting, k) for k in SETTING_FIELDS if k != "start_day"},
        "start_day": setting.start_day,
        "symbol_now": _symbol(setting, today or timeutil.now().date()),
        "certificate": None if not has_cert else {
            "subject": setting.certificate_subject, "issuer": setting.certificate_issuer,
            "serial": setting.certificate_serial, "not_after": setting.certificate_not_after,
            "is_test": setting.certificate_is_test},
        "warnings": warnings,
    }


def get_settings(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "invoices.view")
    return settings_out(_settings(session, ctx.organization_id))


def _check_rate(value: str, field: str) -> str:
    if value not in VAT_RATES:
        raise InvalidRequest(f"{field} must be one of {VAT_RATES}", code="invalid_vat_rate")
    return value


def save_settings(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "invoices.configure")
    setting = _settings(session, ctx.organization_id)
    if setting is None:
        missing = [k for k in ("legal_name", "tax_code", "address") if not fields.get(k)]
        if missing:
            raise InvalidRequest("Legal name, tax code and address are required", code="invoice_seller_required")
        setting = InvoiceSetting(organization_id=ctx.organization_id, legal_name="", tax_code="", address="",
                                 start_day=timeutil.now().date())
        session.add(setting)
    for key, value in fields.items():
        if key not in SETTING_FIELDS or value is None:
            continue
        if key in ("legal_name", "address"):
            value = _clean(value, 400)
            if not value:
                raise InvalidRequest("Legal name and address are required", code="invoice_seller_required")
        elif key == "tax_code":
            value = value.strip()
            if not TAX_CODE.match(value):
                raise InvalidRequest("Tax code: 10 digits, 10-3 digits or 12 digits", code="invalid_tax_code")
        elif key == "email" and value and not EMAIL.match(value.strip()):
            raise InvalidRequest("Invalid email", code="invalid_email")
        elif key == "series_letters":
            value = value.strip().upper()
            if not LETTERS.match(value):
                raise InvalidRequest("Two letters A-Z", code="invalid_series")
        elif key.startswith("vat_"):
            _check_rate(value, key)
        elif key == "cit_rate" and not 0 <= int(value) <= 50:
            raise InvalidRequest("0 to 50", code="invalid_cit_rate")
        elif key == "gateway" and value not in GATEWAYS:
            raise InvalidRequest(f"gateway must be one of {GATEWAYS}", code="invalid_gateway")
        elif key == "auto_issue" and value not in AUTO_ISSUE:
            raise InvalidRequest(f"auto_issue must be one of {AUTO_ISSUE}", code="invalid_auto_issue")
        elif key == "auto_summary_time" and not HHMM.match(value):
            raise InvalidRequest("A time like 21:30", code="invalid_time")
        elif key == "api_url":
            value = value.strip() or None
            if value and (len(value) > 300 or not API_URL.match(value)):
                raise InvalidRequest("An https:// address", code="invalid_api_url")
        elif isinstance(value, str):
            value = _clean(value, 200)
        setattr(setting, key, value)
    if fields.get("api_token"):
        setting.api_token = fields["api_token"].strip()
    setting.updated_at = timeutil.now()
    session.commit()
    return settings_out(setting)


def _store_certificate(setting: InvoiceSetting, p12: str, password: str | None, is_test: bool) -> list[str]:
    try:
        signer = einvoice_xml.load_signer(p12, password)
    except einvoice_xml.CertificateError as exc:
        raise InvalidRequest(str(exc), code="certificate_unreadable") from exc
    now = timeutil.now()
    if signer.not_after <= now:
        raise InvalidRequest("The certificate has expired", code="certificate_expired")
    codes = signer.tax_codes()
    if codes and setting.tax_code not in codes:
        raise InvalidRequest("The certificate belongs to another tax code", code="certificate_other_company",
                             details={"tax_codes": sorted(codes)})
    setting.certificate_p12 = p12
    setting.certificate_password = password
    setting.certificate_subject = signer.subject[:500]
    setting.certificate_issuer = signer.issuer[:500]
    setting.certificate_serial = signer.serial[:80]
    setting.certificate_not_after = signer.not_after
    setting.certificate_is_test = is_test
    setting.updated_at = now
    return [] if codes else ["Chứng thư không ghi mã số thuế: kiểm tra đúng là chứng thư của công ty."]


def set_certificate(session: Session, ctx: TenantContext, *, p12_base64: str, password: str | None) -> dict:
    ctx = permissions.require(session, ctx, "invoices.configure")
    setting = _require_settings(session, ctx.organization_id)
    try:
        base64.b64decode(p12_base64, validate=True)
    except ValueError as exc:
        raise InvalidRequest("Not a certificate file", code="certificate_unreadable") from exc
    notes = _store_certificate(setting, p12_base64, password, is_test=False)
    session.commit()
    return {**settings_out(setting), "notes": notes}


def make_test_certificate(session: Session, ctx: TenantContext) -> dict:
    """A self-signed certificate for trying the whole flow before the company buys a real one."""
    ctx = permissions.require(session, ctx, "invoices.configure")
    setting = _require_settings(session, ctx.organization_id)
    password = secrets.token_urlsafe(16)
    _store_certificate(setting, einvoice_xml.test_certificate(setting.tax_code, setting.legal_name, password),
                       password, is_test=True)
    session.commit()
    return settings_out(setting)


def remove_certificate(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "invoices.configure")
    setting = _require_settings(session, ctx.organization_id)
    for key in ("certificate_p12", "certificate_password", "certificate_subject", "certificate_issuer",
                "certificate_serial", "certificate_not_after"):
        setattr(setting, key, None)
    setting.certificate_is_test = False
    session.commit()
    return settings_out(setting)


# ------------------------------------------------------------------ money on a line


def vat_rate_for(service: Service | None, setting: InvoiceSetting) -> str:
    if service is not None and service.vat_rate:
        return service.vat_rate
    category = service.category if service is not None else "other"
    category = VAT_GROUP.get(category, category)
    return getattr(setting, f"vat_{category}", None) or setting.vat_other


def split(list_amount: int, amount: int, quantity: int, rate: str, include_vat: bool) -> dict:
    """The charged amount (and the list amount before discount) into what the invoice shows: unit price
    and discount before tax, the amount before tax and the tax. Works for negative amounts (adjustments)."""
    sign = -1 if amount < 0 else 1
    amount, list_amount = abs(amount), abs(list_amount)
    quantity = max(quantity, 1)
    if rate.isdigit() and rate != "0":
        r = int(rate)
        if include_vat:
            net = (amount * 100 * 2 + (100 + r)) // ((100 + r) * 2)  # rounded half up
            tax = amount - net
            list_net = (list_amount * 100 * 2 + (100 + r)) // ((100 + r) * 2)
        else:
            net, list_net = amount, list_amount
            tax = (net * r * 2 + 100) // 200
    else:
        net, tax, list_net = amount, 0, list_amount
    unit = math.ceil(max(list_net, net) / quantity)
    discount = unit * quantity - net
    return {"unit_price_vnd": sign * unit, "discount_vnd": sign * discount, "net_vnd": sign * net,
            "tax_vnd": sign * tax}


# ------------------------------------------------------------------ work to bill


def _billed(session: Session, organization_id: str) -> tuple[set[str], set[str]]:
    rows = session.execute(select(InvoiceLine.booking_id, InvoiceLine.plan_item_id).join(
        Invoice, Invoice.id == InvoiceLine.invoice_id).where(
        Invoice.organization_id == organization_id, Invoice.status != "replaced",
        Invoice.kind.in_(("normal", "summary", "replacement")))).all()
    # A line done in a visit is known by the visit: the visit may have been billed before it was tied to the line,
    # and a line undone and done again in another visit is new work.
    return {b for b, _ in rows if b}, {i for b, i in rows if i and not b}


def _work(session: Session, branch: Branch, setting: InvoiceSetting, *, start=None, end=None,
          customer_id: str | None = None) -> list[dict]:
    """Work done and not billed yet, from the day invoicing started here."""
    tz = branch.timezone
    first, _ = timeutil.day_bounds(setting.start_day, tz)
    start = max(start, first) if start else first
    billed_bookings, billed_items = _billed(session, branch.organization_id)
    linked = {b for (b,) in session.execute(select(TreatmentPlanItem.booking_id).where(
        TreatmentPlanItem.booking_id.is_not(None)))}
    q = select(Booking).where(Booking.branch_id == branch.id, Booking.status == "completed",
                              Booking.start_at >= start)
    if end:
        q = q.where(Booking.start_at < end)
    if customer_id:
        q = q.where(Booking.customer_id == customer_id)
    rows = []
    for b in session.execute(q).scalars():
        if b.id in linked or b.id in billed_bookings:
            continue
        amount = b.charged_vnd if b.charged_vnd is not None else b.price_vnd
        if amount <= 0:
            continue
        rows.append({"key": f"b:{b.id}", "booking_id": b.id, "plan_item_id": None, "service_id": b.service_id,
                     "customer_id": b.customer_id, "at": b.start_at, "quantity": 1, "description": None,
                     "list_amount_vnd": max(b.price_vnd, amount), "amount_vnd": amount})
    q = select(TreatmentPlanItem, TreatmentPlan).join(TreatmentPlan, TreatmentPlan.id == TreatmentPlanItem.plan_id).where(
        TreatmentPlan.branch_id == branch.id, TreatmentPlanItem.status == "done", TreatmentPlanItem.done_at >= start)
    if end:
        q = q.where(TreatmentPlanItem.done_at < end)
    if customer_id:
        q = q.where(TreatmentPlan.customer_id == customer_id)
    for item, plan in session.execute(q).all():
        if item.id in billed_items or item.booking_id in billed_bookings or item.amount_vnd <= 0:
            continue
        rows.append({"key": f"i:{item.id}", "booking_id": item.booking_id, "plan_item_id": item.id,
                     "service_id": item.service_id, "customer_id": plan.customer_id, "at": item.done_at,
                     "quantity": item.quantity, "description": item.description or (f"Răng {item.tooth}" if item.tooth else None),
                     "list_amount_vnd": item.unit_price_vnd * item.quantity, "amount_vnd": item.amount_vnd})
    services = {s.id: s for s in session.execute(select(Service).where(
        Service.id.in_({r["service_id"] for r in rows}))).scalars()} if rows else {}
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_({r["customer_id"] for r in rows}))).all()) if rows else {}
    for r in rows:
        service = services.get(r["service_id"])
        r["name"] = service.name + (f" ({r['description']})" if r["description"] else "") if service else "Dịch vụ"
        r["code"] = service.code if service else None
        r["vat_rate"] = vat_rate_for(service, setting)
        r["customer_name"] = customers.get(r["customer_id"])
        r["work_day"] = r["at"].astimezone(timeutil.zone(tz)).date()
    rows.sort(key=lambda r: r["at"])
    return rows


def _work_out(rows: list[dict]) -> list[dict]:
    return [{k: r[k] for k in ("key", "name", "code", "customer_id", "customer_name", "work_day", "quantity",
                               "list_amount_vnd", "amount_vnd", "vat_rate")} for r in rows]


def _shown(session: Session, ctx: TenantContext, customer_id: str | None, ids: list[str | None]) -> set[str]:
    """Customers whose rows may be listed: one's own, plus the one opened at the desk by who takes the money."""
    if customer_id and customer_records.can_serve(session, ctx, customer_id):
        return {customer_id}
    return customer_records.visible_ids(session, ctx, [i for i in ids if i])


def unbilled(session: Session, ctx: TenantContext, branch_id: str, *, customer_id: str | None = None,
             day: date | None = None) -> dict:
    ctx = permissions.require(session, ctx, "invoices.view")
    branch = load_branch(session, ctx, branch_id)
    setting = _require_settings(session, ctx.organization_id)
    start = end = None
    if day:
        start, end = timeutil.day_bounds(day, branch.timezone)
    rows = _work(session, branch, setting, start=start, end=end, customer_id=customer_id)
    by_day: dict[date, dict] = defaultdict(lambda: {"count": 0, "amount_vnd": 0})
    for r in rows:
        by_day[r["work_day"]]["count"] += 1
        by_day[r["work_day"]]["amount_vnd"] += r["amount_vnd"]
    seen = _shown(session, ctx, customer_id, [r["customer_id"] for r in rows])  # the sums count everybody
    return {"work": _work_out([r for r in rows if r["customer_id"] in seen]), "amount_vnd": sum(r["amount_vnd"] for r in rows),
            "days": [{"day": d, **v} for d, v in sorted(by_day.items())]}


# ------------------------------------------------------------------ drafts


def _lines_from(invoice: Invoice, rows: list[dict], setting: InvoiceSetting) -> list[InvoiceLine]:
    lines = []
    for n, r in enumerate(rows, start=1):
        figures = split(r["list_amount_vnd"], r["amount_vnd"], r["quantity"], r["vat_rate"], setting.prices_include_vat)
        lines.append(InvoiceLine(invoice_id=invoice.id, position=n, service_id=r.get("service_id"), code=r.get("code"),
                                 name=r["name"][:500], unit=r.get("unit") or "Lần", quantity=r["quantity"],
                                 list_amount_vnd=r["list_amount_vnd"], amount_vnd=r["amount_vnd"],
                                 vat_rate=r["vat_rate"], booking_id=r.get("booking_id"),
                                 plan_item_id=r.get("plan_item_id"), work_day=r.get("work_day"), **figures))
    return lines


def _totals(invoice: Invoice, lines: list[InvoiceLine]) -> None:
    invoice.subtotal_vnd = sum(line.net_vnd for line in lines)
    invoice.vat_vnd = sum(line.tax_vnd for line in lines)
    invoice.total_vnd = invoice.subtotal_vnd + invoice.vat_vnd


def _buyer(invoice: Invoice, fields: dict) -> None:
    for key, limit in (("buyer_name", 200), ("buyer_company", 400), ("buyer_address", 400), ("buyer_phone", 32),
                       ("note", 500), ("payment_method", 32)):
        if key in fields and fields[key] is not None:
            setattr(invoice, key, _clean(fields[key], limit))
    if fields.get("buyer_email") is not None:
        email = fields["buyer_email"].strip()
        if email and not EMAIL.match(email):
            raise InvalidRequest("Invalid email", code="invalid_email")
        invoice.buyer_email = email or None
    if fields.get("buyer_tax_code") is not None:
        code = fields["buyer_tax_code"].strip()
        if code and not TAX_CODE.match(code):
            raise InvalidRequest("Tax code: 10 digits, 10-3 digits or 12 digits", code="invalid_tax_code")
        invoice.buyer_tax_code = code or None
    if fields.get("buyer_id_number") is not None:
        number = fields["buyer_id_number"].strip()
        if number and not ID_NUMBER.match(number):
            raise InvalidRequest("Citizen ID: 12 digits", code="invalid_id_number")
        invoice.buyer_id_number = number or None
    invoice.payment_method = invoice.payment_method or "TM/CK"
    if invoice.buyer_tax_code and not invoice.buyer_company:
        raise InvalidRequest("A buyer with a tax code needs the company name", code="buyer_company_required")
    if invoice.buyer_company and not invoice.buyer_address:
        raise InvalidRequest("A company buyer needs its address", code="buyer_address_required")


def _new_invoice(session: Session, ctx: TenantContext, branch: Branch, kind: str, **extra) -> Invoice:
    invoice = Invoice(organization_id=ctx.organization_id, branch_id=branch.id, kind=kind, status="draft",
                      lookup_code=secrets.token_hex(8).upper(), created_by_user_id=ctx.user_id, **extra)
    session.add(invoice)
    session.flush()
    return invoice


def create_for_customer(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str,
                        work_keys: list[str], **buyer) -> Invoice:
    """An invoice the customer asked for, for work of theirs not billed yet."""
    ctx = permissions.require(session, ctx, "invoices.create")
    branch = load_branch(session, ctx, branch_id)
    setting = _require_settings(session, ctx.organization_id)
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or \
            not customer_records.can_serve(session, ctx, customer.id):
        raise NotFound("Customer not found", code="customer_not_yours")
    available = {r["key"]: r for r in _work(session, branch, setting, customer_id=customer_id)}
    if not work_keys:
        raise InvalidRequest("Choose the work to bill", code="invoice_no_work")
    missing = [k for k in work_keys if k not in available]
    if missing:
        raise Conflict("Some work is already billed or not done", code="work_already_billed",
                       details={"keys": missing})
    invoice = _new_invoice(session, ctx, branch, "normal", customer_id=customer.id)
    buyer.setdefault("buyer_name", customer.full_name)
    if buyer.get("buyer_email") is None and customer.email:
        buyer["buyer_email"] = customer.email
    _buyer(invoice, buyer)
    rows = sorted((available[k] for k in work_keys), key=lambda r: r["at"])
    lines = _lines_from(invoice, rows, setting)
    session.add_all(lines)
    _totals(invoice, lines)
    session.commit()
    return invoice


def create_day_summary(session: Session, ctx: TenantContext, *, branch_id: str, day: date,
                       exclude_customers: set[str] | None = None) -> Invoice:
    """End of the day: one invoice for the services of everyone who took no invoice."""
    ctx = permissions.require(session, ctx, "invoices.create")
    branch = load_branch(session, ctx, branch_id)
    setting = _require_settings(session, ctx.organization_id)
    if day > timeutil.local_today(branch.timezone):
        raise InvalidRequest("That day has not come yet", code="summary_future_day")
    start, end = timeutil.day_bounds(day, branch.timezone)
    rows = [r for r in _work(session, branch, setting, start=start, end=end)
            if r["customer_id"] not in (exclude_customers or ())]
    if not rows:
        raise Conflict("Nothing left to bill for that day", code="summary_nothing")
    invoice = _new_invoice(session, ctx, branch, "summary", summary_day=day, buyer_name=NO_INVOICE_BUYER)
    lines = _lines_from(invoice, rows, setting)
    session.add_all(lines)
    _totals(invoice, lines)
    session.commit()
    return invoice


def _invoice(session: Session, ctx: TenantContext, invoice_id: str) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None or invoice.organization_id != ctx.organization_id:
        raise NotFound("Invoice not found")
    ctx.check_branch(invoice.branch_id)
    if invoice.customer_id and not customer_records.can_serve(session, ctx, invoice.customer_id):
        raise NotFound("Invoice not found")  # a colleague's customer
    return invoice


def _lines(session: Session, invoice_id: str) -> list[InvoiceLine]:
    return session.execute(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice_id)
                           .order_by(InvoiceLine.position)).scalars().all()


def update_draft(session: Session, ctx: TenantContext, invoice_id: str, *, remove_lines: list[str] | None = None,
                 line_amounts: dict[str, int] | None = None, **buyer) -> Invoice:
    """Buyer details of a draft (or of an invoice the tax authority rejected); drop lines of a draft; amounts
    of a replacement or adjustment draft."""
    ctx = permissions.require(session, ctx, "invoices.edit")
    invoice = _invoice(session, ctx, invoice_id)
    if invoice.status not in ("draft", "rejected"):
        raise Conflict("Only a draft can be changed; fix an issued invoice by replacing or adjusting it",
                       code="invoice_not_draft")
    if invoice.kind == "summary" and buyer:
        raise InvalidRequest("A summary invoice has no buyer", code="summary_no_buyer")
    _buyer(invoice, buyer)
    lines = _lines(session, invoice.id)
    if (remove_lines or line_amounts) and invoice.status != "draft":
        raise Conflict("Lines of a numbered invoice cannot change", code="invoice_not_draft")
    if remove_lines:
        keep = [line for line in lines if line.id not in set(remove_lines)]
        if not keep:
            raise InvalidRequest("An invoice needs at least one line", code="invoice_no_work")
        for line in lines:
            if line.id in set(remove_lines):
                session.delete(line)
        for n, line in enumerate(keep, start=1):
            line.position = n
        lines = keep
    if line_amounts:
        if invoice.kind not in ("replacement", "adjustment"):
            raise Conflict("Amounts come from the work done; correct the work instead", code="invoice_amount_fixed")
        setting = _require_settings(session, ctx.organization_id)
        for line in lines:
            if line.id in line_amounts:
                value = int(line_amounts[line.id])
                if invoice.kind == "replacement" and value <= 0:
                    raise InvalidRequest("Amount must be above zero", code="invalid_amount")
                line.amount_vnd = value
                line.list_amount_vnd = value if invoice.kind == "adjustment" else max(line.list_amount_vnd, value)
                for k, v in split(line.list_amount_vnd, value, line.quantity, line.vat_rate,
                                  setting.prices_include_vat).items():
                    setattr(line, k, v)
    _totals(invoice, lines)
    session.commit()
    return invoice


def delete_draft(session: Session, ctx: TenantContext, invoice_id: str) -> None:
    ctx = permissions.require(session, ctx, "invoices.edit")
    invoice = _invoice(session, ctx, invoice_id)
    if invoice.status != "draft":
        raise Conflict("An issued invoice is never deleted: replace or adjust it", code="invoice_not_draft")
    session.delete(invoice)
    session.commit()


# ------------------------------------------------------------------ corrections


def _correctable(session: Session, ctx: TenantContext, invoice_id: str) -> Invoice:
    ctx = permissions.require(session, ctx, "invoices.correct")
    original = _invoice(session, ctx, invoice_id)
    if original.status not in ISSUED:
        raise Conflict("Only an issued invoice can be replaced or adjusted", code="invoice_not_issued")
    pending = session.execute(select(Invoice.id).where(Invoice.related_invoice_id == original.id,
                                                       Invoice.status == "draft")).first()
    if pending:
        raise Conflict("A correction of this invoice is already being drafted", code="correction_pending")
    return original


def _agreement(original: Invoice, reason: str | None, agreement: str | None) -> tuple[str, str | None]:
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say what is wrong", code="correction_reason_required")
    agreement = _clean(agreement, 500)
    if original.buyer_tax_code and not agreement:
        # A business buyer and the seller agree in writing on the mistake before it is corrected.
        raise InvalidRequest("Record the written agreement with the buyer", code="agreement_required")
    return reason, agreement


def replace(session: Session, ctx: TenantContext, invoice_id: str, *, reason: str, agreement_note: str | None) -> Invoice:
    """A replacement draft: a copy of the invoice to correct (buyer, lines, amounts), then issue it."""
    original = _correctable(session, ctx, invoice_id)
    if original.kind == "adjustment":
        raise Conflict("An adjustment invoice is corrected by another adjustment", code="adjustment_not_replaceable")
    reason, agreement = _agreement(original, reason, agreement_note)
    branch = session.get(Branch, original.branch_id)
    copy = _new_invoice(session, ctx, branch, "replacement", related_invoice_id=original.id,
                        correction_reason=reason, agreement_note=agreement, customer_id=original.customer_id,
                        summary_day=original.summary_day)
    for key in ("buyer_name", "buyer_company", "buyer_tax_code", "buyer_id_number", "buyer_address", "buyer_email",
                "buyer_phone", "payment_method", "note"):
        setattr(copy, key, getattr(original, key))
    lines = []
    for line in _lines(session, original.id):
        lines.append(InvoiceLine(**{c.key: getattr(line, c.key) for c in InvoiceLine.__table__.columns
                                    if c.key not in ("id", "invoice_id")}, invoice_id=copy.id))
    session.add_all(lines)
    _totals(copy, lines)
    session.commit()
    return copy


def adjust(session: Session, ctx: TenantContext, invoice_id: str, *, reason: str, agreement_note: str | None,
           lines: list[dict]) -> Invoice:
    """An adjustment: only the difference, positive to increase, negative to decrease (ghi dấu âm)."""
    original = _correctable(session, ctx, invoice_id)
    reason, agreement = _agreement(original, reason, agreement_note)
    if not lines:
        raise InvalidRequest("Add at least one line", code="invoice_no_work")
    setting = _require_settings(session, ctx.organization_id)
    branch = session.get(Branch, original.branch_id)
    adjustment = _new_invoice(session, ctx, branch, "adjustment", related_invoice_id=original.id,
                              correction_reason=reason, agreement_note=agreement, customer_id=original.customer_id)
    for key in ("buyer_name", "buyer_company", "buyer_tax_code", "buyer_id_number", "buyer_address", "buyer_email",
                "buyer_phone", "payment_method"):
        setattr(adjustment, key, getattr(original, key))
    rows = []
    for raw in lines:
        name = _clean(raw.get("name"), 500)
        amount = int(raw.get("amount_vnd") or 0)
        if not name or amount == 0:
            raise InvalidRequest("Each line needs a description and a non-zero amount", code="invalid_adjustment_line")
        rows.append({"name": f"Điều chỉnh {'tăng' if amount > 0 else 'giảm'}: {name}", "quantity": 1,
                     "list_amount_vnd": amount, "amount_vnd": amount, "unit": "Lần",
                     "vat_rate": _check_rate(raw.get("vat_rate") or "KCT", "vat_rate")})
    made = _lines_from(adjustment, rows, setting)
    session.add_all(made)
    _totals(adjustment, made)
    session.commit()
    return adjustment


# ------------------------------------------------------------------ issuing


def _symbol(setting: InvoiceSetting, day: date) -> str:
    return f"C{day.year % 100:02d}T{setting.series_letters}"


def _next(session: Session, organization_id: str, symbol: str) -> int:
    series = session.execute(select(InvoiceSeries).where(
        InvoiceSeries.organization_id == organization_id, InvoiceSeries.template == "1",
        InvoiceSeries.symbol == symbol).with_for_update()).scalar_one_or_none()
    if series is None:
        series = InvoiceSeries(organization_id=organization_id, template="1", symbol=symbol, last_number=0)
        session.add(series)
    series.last_number += 1
    return series.last_number


def _words(amount: int) -> str:
    if amount < 0:
        text = amount_in_words(-amount)
        return "Giảm " + text[0].lower() + text[1:]
    return amount_in_words(amount)


def _xml_input(session: Session, invoice: Invoice, setting: InvoiceSetting, lines: list[InvoiceLine]) -> dict:
    customer_code = None
    if invoice.customer_id:
        customer_code = invoice.customer_id[:8].upper()
    by_rate: dict[str, dict] = {}
    for line in lines:
        row = by_rate.setdefault(line.vat_rate, {"net_vnd": 0, "tax_vnd": 0})
        row["net_vnd"] += line.net_vnd
        row["tax_vnd"] += line.tax_vnd
    related = None
    if invoice.related_invoice_id:
        r = session.get(Invoice, invoice.related_invoice_id)
        related = {"template": r.template, "symbol": r.symbol, "number": r.number, "issue_day": r.issue_day.isoformat()}
    return {
        "template": invoice.template, "symbol": invoice.symbol, "number": invoice.number,
        "issue_day": invoice.issue_day.isoformat(), "payment_method": invoice.payment_method, "kind": invoice.kind,
        "related": related, "correction_reason": invoice.correction_reason,
        "seller": {k: getattr(setting, k) for k in ("legal_name", "tax_code", "address", "phone", "email",
                                                    "bank_account", "bank_name")},
        "buyer": {"name": invoice.buyer_name, "company": invoice.buyer_company, "tax_code": invoice.buyer_tax_code,
                  "address": invoice.buyer_address, "email": invoice.buyer_email, "phone": invoice.buyer_phone,
                  "id_number": invoice.buyer_id_number, "customer_code": customer_code},
        "lines": [{"position": line.position, "code": line.code, "name": line.name, "unit": line.unit,
                   "quantity": line.quantity, "unit_price_vnd": line.unit_price_vnd, "discount_vnd": line.discount_vnd,
                   "net_vnd": line.net_vnd, "vat_rate": line.vat_rate} for line in lines],
        "by_rate": by_rate, "subtotal_vnd": invoice.subtotal_vnd, "vat_vnd": invoice.vat_vnd,
        "total_vnd": invoice.total_vnd, "total_in_words": _words(invoice.total_vnd),
    }


def tax_code_valid(code: str) -> bool:
    """Check digit of a Vietnamese tax code (10 digits, optionally -NNN for a branch); 12-digit codes (personal
    identification numbers used as tax codes) have no check digit here."""
    digits = code.split("-")[0]
    if len(digits) == 12:
        return digits.isdigit()
    if len(digits) != 10 or not digits.isdigit():
        return False
    weights = (31, 29, 23, 19, 17, 13, 7, 5, 3)
    check = 10 - sum(int(d) * w for d, w in zip(digits[:9], weights)) % 11
    return check < 10 and check == int(digits[9])


def sandbox_check(invoice: Invoice, lines: list[InvoiceLine]) -> tuple[str, str] | None:
    """What the test provider refuses, as a real one would: (error code, reason), or None when accepted."""
    if invoice.buyer_tax_code and not tax_code_valid(invoice.buyer_tax_code):
        return ("ERR_BUYER_TAX_CODE", f"Mã số thuế người mua {invoice.buyer_tax_code} không hợp lệ (sai chữ số kiểm tra) "
                                      "hoặc không có trong danh bạ cơ quan thuế")
    if invoice.buyer_tax_code and not (invoice.buyer_company or "").strip():
        return ("ERR_BUYER_NAME", "Có mã số thuế người mua nhưng thiếu tên đơn vị mua")
    if sum(ln.net_vnd + ln.tax_vnd for ln in lines) != invoice.total_vnd:
        return ("ERR_TOTAL_MISMATCH", "Tổng tiền thanh toán khác tổng các dòng hàng")
    if any(not (ln.name or "").strip() for ln in lines):
        return ("ERR_LINE_NAME", "Có dòng hàng không có tên hàng hóa, dịch vụ")
    return None


def _attempt(session: Session, invoice: Invoice, user_id: str | None, gateway: str, outcome: str, *,
             error_code: str | None = None, message: str | None = None, authority_code: str | None = None) -> None:
    n = session.execute(select(func.count()).select_from(InvoiceSendAttempt).where(
        InvoiceSendAttempt.invoice_id == invoice.id)).scalar_one()
    session.add(InvoiceSendAttempt(invoice_id=invoice.id, attempt=n + 1, at=timeutil.now(), user_id=user_id,
                                   gateway=gateway, outcome=outcome, error_code=error_code,
                                   message=_clean(message, 500), authority_code=authority_code))


def _send(session: Session, invoice: Invoice, setting: InvoiceSetting, lines: list[InvoiceLine], user_id: str) -> None:
    """Hand the signed XML on. "demo" codes it at once; "sandbox" checks it like a provider and may refuse it with
    its error code (the invoice keeps its number, so sending again after a fix never issues a second invoice);
    with "manual" the XML is downloaded and sent through the company's transmission service, and the code typed
    back in. Every try is kept (send history)."""
    invoice.gateway = setting.gateway
    invoice.gateway_error_code = None
    invoice.next_send_at = timeutil.now() if setting.gateway == "api" else None  # sent by transmit(), after the commit
    if setting.gateway in ("demo", "sandbox"):
        accepted = session.execute(select(InvoiceSendAttempt).where(
            InvoiceSendAttempt.invoice_id == invoice.id,
            InvoiceSendAttempt.outcome.in_(("accepted", "already_accepted")))).scalars().first()
        refusal = sandbox_check(invoice, lines) if setting.gateway == "sandbox" and accepted is None else None
        if refusal is not None:
            invoice.status = "rejected"
            invoice.sent_at = timeutil.now()
            invoice.gateway_error_code, invoice.gateway_message = refusal[0], f"{refusal[0]}: {refusal[1]}"[:500]
            _attempt(session, invoice, user_id, setting.gateway, "rejected", error_code=refusal[0], message=refusal[1])
            return
        invoice.sent_at = invoice.coded_at = timeutil.now()
        invoice.status = "coded"
        if accepted is not None:  # the provider already has it: same code, nothing issued twice
            invoice.authority_code = accepted.authority_code
            _attempt(session, invoice, user_id, setting.gateway, "already_accepted", authority_code=accepted.authority_code,
                     message="Nhà cung cấp đã nhận hóa đơn này trước đó: trả lại mã cũ, không phát hành lại")
            return
        invoice.authority_code = "THU-" + secrets.token_hex(14).upper()
        invoice.gateway_message = "Mã giả lập: hóa đơn chưa được gửi cơ quan thuế."
        _attempt(session, invoice, user_id, setting.gateway, "accepted", authority_code=invoice.authority_code)


SEND_TIMEOUT_SECONDS = 20
MAX_SEND_ATTEMPTS = 12


def transmit(session: Session, invoice_id: str, client: httpx.Client | None = None) -> Invoice | None:
    """Gateway "api": post the signed XML and keep the answer. Outside any other transaction, because it waits on the
    network. The invoice's lookup code goes along as Idempotency-Key, so a repeat after a lost answer is the same
    invoice to the other side. Expected answer: {"status": "accepted" | "rejected" | "pending", "code",
    "error_code", "message"}. Anything else is tried again later, up to MAX_SEND_ATTEMPTS."""
    invoice = session.get(Invoice, invoice_id)
    setting = _settings(session, invoice.organization_id) if invoice else None
    if setting is None or invoice.gateway != "api" or invoice.status not in ("signed", "sent") or not setting.api_url:
        return invoice
    # Taken by this worker: another one skips it until the time below.
    invoice.next_send_at = timeutil.now() + timedelta(minutes=2)
    session.commit()
    headers = {"Content-Type": "application/xml; charset=utf-8", "Idempotency-Key": invoice.lookup_code}
    if setting.api_token:
        headers["Authorization"] = f"Bearer {setting.api_token}"
    outcome, answer, error = "error", {}, None
    try:
        response = (client or httpx).post(setting.api_url, content=invoice.xml.encode("utf-8"), headers=headers,
                                          timeout=SEND_TIMEOUT_SECONDS)
        answer = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        answer = answer if isinstance(answer, dict) else {}
        if answer.get("status") in ("accepted", "rejected", "pending"):
            outcome = answer["status"]
        else:
            error = f"HTTP {response.status_code}"
    except (httpx.HTTPError, ValueError) as exc:
        error = exc.__class__.__name__
    now = timeutil.now()
    code = str(answer.get("code") or "").strip()[:64]
    if outcome == "accepted" and not code:
        outcome, error = "error", "Được nhận nhưng không kèm mã"
    message = _clean(str(answer.get("message") or ""), 400) or error
    if outcome == "accepted":
        invoice.status, invoice.authority_code = "coded", code
        invoice.sent_at, invoice.coded_at, invoice.next_send_at = invoice.sent_at or now, now, None
        invoice.gateway_message = message
    elif outcome == "rejected":
        invoice.status, invoice.sent_at, invoice.next_send_at = "rejected", now, None
        invoice.gateway_error_code = str(answer.get("error_code") or "")[:48] or None
        invoice.gateway_message = message or "Bị từ chối"
        if invoice.kind == "replacement":
            original = session.get(Invoice, invoice.related_invoice_id)
            original.status = "coded" if original.authority_code else "signed"
    elif outcome == "pending":
        invoice.status, invoice.sent_at, invoice.next_send_at = "sent", invoice.sent_at or now, now + timedelta(minutes=5)
    _attempt(session, invoice, None, "api", outcome, error_code=invoice.gateway_error_code, message=message,
             authority_code=code or None)
    session.flush()
    if outcome == "error":
        tries = session.execute(select(func.count()).select_from(InvoiceSendAttempt).where(
            InvoiceSendAttempt.invoice_id == invoice.id, InvoiceSendAttempt.outcome == "error")).scalar_one()
        invoice.gateway_message = f"Chưa gửi được ({message}), đã thử {tries} lần."
        invoice.next_send_at = now + timedelta(minutes=min(360, 2 ** tries)) if tries < MAX_SEND_ATTEMPTS else None
    session.commit()
    return invoice


def transmit_due(session: Session, organization_id: str | None = None, client: httpx.Client | None = None) -> int:
    q = select(Invoice.id).where(Invoice.gateway == "api", Invoice.status.in_(("signed", "sent")),
                                 Invoice.next_send_at.is_not(None), Invoice.next_send_at <= timeutil.now())
    if organization_id:
        q = q.where(Invoice.organization_id == organization_id)
    ids = session.execute(q.order_by(Invoice.issue_day, Invoice.number).limit(50)).scalars().all()
    for invoice_id in ids:
        transmit(session, invoice_id, client)
    return len(ids)


def transmit_in_background(ids: list[str]) -> None:
    """After the answer to the cashier has gone out: a slow connection never holds up the till."""
    from spa.db import SessionLocal  # noqa: PLC0415

    for invoice_id in ids:
        try:
            with SessionLocal() as session:
                transmit(session, invoice_id)
        except Exception:
            logger.exception("sending an invoice failed")


def resend(session: Session, ctx: TenantContext, invoice_id: str) -> Invoice:
    """Send a signed invoice again now, after the connection was fixed."""
    ctx = permissions.require(session, ctx, "invoices.issue")
    invoice = _invoice(session, ctx, invoice_id)
    if invoice.gateway != "api" or invoice.status not in ("signed", "sent"):
        raise Conflict("Not waiting to be sent", code="invoice_not_waiting")
    return transmit(session, invoice.id)


def _check_still_true(session: Session, lines: list[InvoiceLine]) -> None:
    """The work may have been corrected or undone since the draft was made: what gets billed is the work done."""
    for line in lines:
        amount = None
        item = session.get(TreatmentPlanItem, line.plan_item_id) if line.plan_item_id else None
        if item is None and line.booking_id:
            item = session.execute(select(TreatmentPlanItem).where(
                TreatmentPlanItem.booking_id == line.booking_id)).scalars().first()
        if item is not None:
            amount = item.amount_vnd if item.status == "done" else None
        elif line.booking_id:
            booking = session.get(Booking, line.booking_id)
            if booking is not None and booking.status == "completed":
                amount = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
        else:
            continue  # not tied to work
        if amount != line.amount_vnd:
            raise Conflict(f"«{line.name}» đã đổi số tiền hoặc bị hủy sau khi lập nháp: xóa nháp này rồi lập lại",
                           code="invoice_draft_outdated", details={"line": line.name})


def issue(session: Session, ctx: TenantContext, invoice_id: str) -> Invoice:
    """Number (a draft), sign with the company certificate and send."""
    ctx = permissions.require(session, ctx, "invoices.issue")
    invoice = _invoice(session, ctx, invoice_id)
    if invoice.kind in ("replacement", "adjustment"):
        ctx = permissions.require(session, ctx, "invoices.correct")
    if invoice.status not in ("draft", "rejected"):
        raise Conflict("Already issued", code="invoice_already_issued")
    setting = _require_settings(session, ctx.organization_id)
    out = settings_out(setting)
    if not out["can_sign"]:
        raise Conflict("No valid certificate to sign with", code="certificate_missing")
    lines = _lines(session, invoice.id)
    if not lines:
        raise InvalidRequest("An invoice needs at least one line", code="invoice_no_work")
    if invoice.kind in ("normal", "replacement") and invoice.total_vnd <= 0:
        raise InvalidRequest("Total must be above zero", code="invalid_amount")
    if invoice.kind in ("normal", "summary") and invoice.number is None:
        _check_still_true(session, lines)
    if invoice.related_invoice_id:
        original = session.get(Invoice, invoice.related_invoice_id)
        if original.status not in ISSUED:
            raise Conflict("The invoice being corrected is no longer current", code="invoice_not_issued")
    branch = session.get(Branch, invoice.branch_id)
    today = timeutil.local_today(branch.timezone)
    if invoice.number is None:
        invoice.issue_day = today
        invoice.symbol = _symbol(setting, today)
        invoice.number = _next(session, ctx.organization_id, invoice.symbol)
    signer = einvoice_xml.load_signer(setting.certificate_p12, setting.certificate_password)
    invoice.xml = einvoice_xml.sign(einvoice_xml.build(_xml_input(session, invoice, setting, lines)), signer,
                                    timeutil.now())
    invoice.is_test = setting.certificate_is_test or setting.gateway in ("demo", "sandbox")
    invoice.status = "signed"
    invoice.signed_at = timeutil.now()
    invoice.signed_by_user_id = ctx.user_id
    invoice.gateway_message = None
    _send(session, invoice, setting, lines, ctx.user_id)
    if invoice.kind == "replacement" and invoice.status != "rejected":
        session.get(Invoice, invoice.related_invoice_id).status = "replaced"
    session.commit()
    return invoice


def record_authority(session: Session, ctx: TenantContext, invoice_id: str, *, code: str | None,
                     rejected_reason: str | None = None) -> Invoice:
    """Manual sending: type in the code the tax authority gave, or its reason for refusing."""
    ctx = permissions.require(session, ctx, "invoices.issue")
    invoice = _invoice(session, ctx, invoice_id)
    if invoice.status not in ("signed", "sent"):
        raise Conflict("Only an invoice waiting for its code", code="invoice_not_waiting")
    if rejected_reason:
        invoice.status = "rejected"
        invoice.gateway_message = _clean(rejected_reason, 500)
        _attempt(session, invoice, ctx.user_id, "manual", "rejected", message=rejected_reason)
        if invoice.kind == "replacement":
            original = session.get(Invoice, invoice.related_invoice_id)
            original.status = "coded" if original.authority_code else "signed"
    else:
        code = (code or "").strip().upper()
        if not re.match(r"^[A-Z0-9-]{10,64}$", code):
            raise InvalidRequest("The code from the tax authority, letters and digits", code="invalid_authority_code")
        invoice.authority_code = code
        invoice.status = "coded"
        _attempt(session, invoice, ctx.user_id, "manual", "accepted", authority_code=code)
        invoice.coded_at = timeutil.now()
        invoice.sent_at = invoice.sent_at or invoice.coded_at
    session.commit()
    return invoice


# ------------------------------------------------------------------ reading


def invoice_out(session: Session, invoice: Invoice, *, with_lines: bool = True) -> dict:
    out = {k: getattr(invoice, k) for k in (
        "id", "branch_id", "kind", "status", "related_invoice_id", "correction_reason", "agreement_note", "summary_day",
        "template", "symbol", "number", "issue_day", "customer_id", "buyer_name", "buyer_company", "buyer_tax_code",
        "buyer_id_number", "buyer_address", "buyer_email", "buyer_phone", "payment_method", "note", "subtotal_vnd",
        "vat_vnd", "total_vnd", "gateway", "is_test", "authority_code", "gateway_message", "lookup_code", "created_at",
        "signed_at", "coded_at", "gateway_error_code", "is_auto", "next_send_at")}
    out["status_text"] = STATUS_TEXT[invoice.status]
    out["kind_text"] = KIND_TEXT[invoice.kind]
    out["number_text"] = f"{invoice.template}{invoice.symbol}-{invoice.number:08d}" if invoice.number else None
    out["has_xml"] = bool(invoice.xml)
    if with_lines:
        out["lines"] = [{k: getattr(line, k) for k in (
            "id", "position", "code", "name", "unit", "quantity", "list_amount_vnd", "amount_vnd", "vat_rate",
            "unit_price_vnd", "discount_vnd", "net_vnd", "tax_vnd", "booking_id", "plan_item_id", "work_day")}
            for line in _lines(session, invoice.id)]
        if invoice.related_invoice_id:
            r = session.get(Invoice, invoice.related_invoice_id)
            out["related"] = invoice_out(session, r, with_lines=False)
        out["corrections"] = [invoice_out(session, c, with_lines=False) for c in session.execute(
            select(Invoice).where(Invoice.related_invoice_id == invoice.id).order_by(Invoice.created_at)).scalars()]
        out["send_history"] = [{k: getattr(a, k) for k in ("attempt", "at", "gateway", "outcome", "error_code", "message",
                                                           "authority_code")} for a in session.execute(
            select(InvoiceSendAttempt).where(InvoiceSendAttempt.invoice_id == invoice.id)
            .order_by(InvoiceSendAttempt.attempt)).scalars()]
    return out


def get_invoice(session: Session, ctx: TenantContext, invoice_id: str) -> dict:
    ctx = permissions.require(session, ctx, "invoices.view")
    return invoice_out(session, _invoice(session, ctx, invoice_id))


def list_invoices(session: Session, ctx: TenantContext, *, branch_id: str, month: str | None = None,
                  status: str | None = None, customer_id: str | None = None) -> dict:
    ctx = permissions.require(session, ctx, "invoices.view")
    branch = load_branch(session, ctx, branch_id)
    q = select(Invoice).where(Invoice.branch_id == branch.id)
    if customer_id:
        q = q.where(Invoice.customer_id == customer_id)
    if status == "waiting":
        q = q.where(Invoice.status.in_(("signed", "sent", "rejected")))
    elif status:
        q = q.where(Invoice.status == status)
    if month:
        if not re.match(r"^\d{4}-\d{2}$", month):
            raise InvalidRequest("Month must look like 2027-01", code="invalid_month")
        year, m = int(month[:4]), int(month[5:])
        first = date(year, m, 1)
        last = date(year + (m == 12), m % 12 + 1, 1)
        q = q.where(((Invoice.issue_day >= first) & (Invoice.issue_day < last)) | (Invoice.status == "draft"))
    rows = session.execute(q.order_by(Invoice.issue_day.desc().nulls_first(), Invoice.number.desc(),
                                      Invoice.created_at.desc())).scalars().all()
    seen = _shown(session, ctx, customer_id, [i.customer_id for i in rows])
    rows = [i for i in rows if i.customer_id is None or i.customer_id in seen]
    setting = _settings(session, ctx.organization_id)
    counts = dict(session.execute(select(Invoice.status, func.count()).where(
        Invoice.branch_id == branch.id).group_by(Invoice.status)).all())
    unbilled_rows = _work(session, branch, setting) if setting else []
    return {"settings": settings_out(setting),
            "unbilled": {"count": len(unbilled_rows), "amount_vnd": sum(r["amount_vnd"] for r in unbilled_rows)},
            "invoices": [invoice_out(session, i, with_lines=False) for i in rows],
            "waiting": counts.get("signed", 0) + counts.get("sent", 0), "rejected": counts.get("rejected", 0),
            "drafts": counts.get("draft", 0)}


def xml_document(session: Session, ctx: TenantContext, invoice_id: str) -> tuple[str, str]:
    ctx = permissions.require(session, ctx, "invoices.view")
    invoice = _invoice(session, ctx, invoice_id)
    if not invoice.xml:
        raise Conflict("Not signed yet", code="invoice_not_issued")
    return f"{invoice.template}{invoice.symbol}-{invoice.number:08d}.xml", invoice.xml


def verify_invoice(session: Session, ctx: TenantContext, invoice_id: str) -> dict:
    ctx = permissions.require(session, ctx, "invoices.view")
    invoice = _invoice(session, ctx, invoice_id)
    if not invoice.xml:
        raise Conflict("Not signed yet", code="invoice_not_issued")
    return einvoice_xml.verify(invoice.xml)


# ------------------------------------------------------------------ the page a customer sees


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def render_html(session: Session, invoice: Invoice) -> str:
    """The invoice as a printable page: the same for staff (print) and for the customer (lookup)."""
    setting = _settings(session, invoice.organization_id)
    e = html.escape
    lines = _lines(session, invoice.id)
    test_banner = ""
    if invoice.is_test or invoice.status in ("draft", "rejected"):
        label = ("BẢN NHÁP, CHƯA PHÁT HÀNH" if invoice.status == "draft" else "CƠ QUAN THUẾ TỪ CHỐI"
                 if invoice.status == "rejected" else "BẢN THỬ, KHÔNG CÓ GIÁ TRỊ PHÁP LÝ")
        test_banner = f'<div class="banner">{label}</div>'
    related = ""
    if invoice.related_invoice_id:
        r = session.get(Invoice, invoice.related_invoice_id)
        what = "thay thế" if invoice.kind == "replacement" else "điều chỉnh"
        related = (f'<p class="note">Hóa đơn này {what} cho hóa đơn mẫu số {e(r.template)}, ký hiệu {e(r.symbol or "")}, '
                   f'số {r.number or ""}, ngày {r.issue_day.strftime("%d/%m/%Y") if r.issue_day else ""}. '
                   f'Lý do: {e(invoice.correction_reason or "")}</p>')
    if invoice.kind == "summary" and invoice.summary_day:
        related += f'<p class="note">Tổng hợp dịch vụ ngày {invoice.summary_day.strftime("%d/%m/%Y")} của khách không lấy hóa đơn.</p>'
    rows = "".join(
        f"<tr><td>{line.position}</td><td>{e(line.name)}</td><td>{e(line.unit)}</td><td class='r'>{line.quantity}</td>"
        f"<td class='r'>{_vnd(line.unit_price_vnd)}</td><td class='r'>{_vnd(line.discount_vnd) if line.discount_vnd else ''}</td>"
        f"<td class='r'>{e(einvoice_xml.TAX_RATE_TEXT[line.vat_rate])}</td><td class='r'>{_vnd(line.net_vnd)}</td></tr>"
        for line in lines)
    by_rate: dict[str, list[int]] = {}
    for line in lines:
        by_rate.setdefault(line.vat_rate, [0, 0])
        by_rate[line.vat_rate][0] += line.net_vnd
        by_rate[line.vat_rate][1] += line.tax_vnd
    rate_rows = "".join(f"<tr><td colspan='6'>Thuế suất {e(einvoice_xml.TAX_RATE_TEXT[k])}: tiền chưa thuế {_vnd(v[0])}</td>"
                        f"<td colspan='2' class='r'>tiền thuế {_vnd(v[1])}</td></tr>" for k, v in by_rate.items())
    day = invoice.issue_day or timeutil.now().date()
    seller = setting
    buyer_rows = "".join(f"<div>{label}: <b>{e(value)}</b></div>" for label, value in (
        ("Họ tên người mua", invoice.buyer_name), ("Tên đơn vị", invoice.buyer_company),
        ("Mã số thuế", invoice.buyer_tax_code), ("Số CCCD", invoice.buyer_id_number),
        ("Địa chỉ", invoice.buyer_address), ("Hình thức thanh toán", invoice.payment_method)) if value)
    code = (f"<div>Mã của cơ quan thuế: <b>{e(invoice.authority_code)}</b></div>" if invoice.authority_code
            else "<div>Mã của cơ quan thuế: <i>chưa có</i></div>")
    signed = (f"<div class='sig'>Ký bởi: {e(seller.certificate_subject or '')}<br>Ngày ký: "
              f"{invoice.signed_at.astimezone(timeutil.zone('Asia/Ho_Chi_Minh')).strftime('%d/%m/%Y %H:%M')}</div>"
              if invoice.signed_at else "")
    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hóa đơn {e(invoice.symbol or '')} số {invoice.number or ''}</title><style>
body{{font-family:Arial,Helvetica,sans-serif;color:#111;margin:0;background:#f1f5f9}}
.page{{max-width:820px;margin:16px auto;background:#fff;padding:28px 32px;border:1px solid #cbd5e1}}
h1{{text-align:center;font-size:20px;margin:4px 0}} .center{{text-align:center}} .muted{{color:#475569;font-size:13px}}
.head{{display:flex;justify-content:space-between;gap:16px;font-size:13px}} .box{{margin-top:12px;font-size:14px;line-height:1.6}}
table{{width:100%;border-collapse:collapse;margin-top:12px;font-size:13px}} th,td{{border:1px solid #94a3b8;padding:4px 6px;vertical-align:top}}
th{{background:#f1f5f9}} .r{{text-align:right;white-space:nowrap}} .total td{{font-weight:bold}}
.banner{{border:2px solid #b91c1c;color:#b91c1c;text-align:center;font-weight:bold;padding:6px;margin-bottom:10px}}
.note{{font-size:13px;font-style:italic}} .sig{{border:1px solid #15803d;color:#15803d;padding:6px 10px;font-size:12px;display:inline-block;margin-top:12px}}
@media print{{body{{background:#fff}} .page{{border:0;margin:0}}}}
</style></head><body><div class="page">{test_banner}
<div class="head"><div>Mẫu số: <b>{e(invoice.template)}</b><br>Ký hiệu: <b>{e(invoice.symbol or '—')}</b><br>Số: <b>{invoice.number or '—'}</b></div>
<div class="center"><h1>HÓA ĐƠN GIÁ TRỊ GIA TĂNG</h1><div class="muted">(Bản thể hiện của hóa đơn điện tử)</div>
<div>Ngày {day.day:02d} tháng {day.month:02d} năm {day.year}</div></div><div class="r">{code}</div></div>
{related}
<div class="box"><div>Đơn vị bán: <b>{e(seller.legal_name)}</b></div><div>Mã số thuế: <b>{e(seller.tax_code)}</b></div>
<div>Địa chỉ: {e(seller.address)}</div>{f"<div>Điện thoại: {e(seller.phone)}</div>" if seller.phone else ""}
{f"<div>Số tài khoản: {e(seller.bank_account)} {e(seller.bank_name or '')}</div>" if seller.bank_account else ""}</div>
<div class="box">{buyer_rows}</div>
<table><thead><tr><th>STT</th><th>Tên hàng hóa, dịch vụ</th><th>ĐVT</th><th>SL</th><th>Đơn giá</th><th>Chiết khấu</th><th>Thuế suất</th><th>Thành tiền chưa thuế</th></tr></thead>
<tbody>{rows}{rate_rows}
<tr class="total"><td colspan="7">Cộng tiền chưa thuế</td><td class="r">{_vnd(invoice.subtotal_vnd)}</td></tr>
<tr class="total"><td colspan="7">Tiền thuế GTGT</td><td class="r">{_vnd(invoice.vat_vnd)}</td></tr>
<tr class="total"><td colspan="7">Tổng tiền thanh toán</td><td class="r">{_vnd(invoice.total_vnd)}</td></tr></tbody></table>
<p>Số tiền viết bằng chữ: <b>{e(_words(invoice.total_vnd))}</b></p>{signed}
<p class="muted">Mã tra cứu: {e(invoice.lookup_code)}</p></div></body></html>"""


def invoice_html(session: Session, ctx: TenantContext, invoice_id: str) -> str:
    ctx = permissions.require(session, ctx, "invoices.view")
    return render_html(session, _invoice(session, ctx, invoice_id))


def lookup(session: Session, code: str) -> Invoice:
    """The customer's lookup: only issued invoices, by the code printed on them."""
    code = (code or "").strip().upper()
    invoice = session.execute(select(Invoice).where(Invoice.lookup_code == code)).scalar_one_or_none() \
        if re.match(r"^[0-9A-F]{16}$", code) else None
    if invoice is None or invoice.status not in (*ISSUED, "replaced"):
        raise NotFound("Invoice not found")
    return invoice


# ------------------------------------------------------------------ evening report


def report_facts(session: Session, branch: Branch, day: date) -> dict:
    setting = _settings(session, branch.organization_id)
    if setting is None:
        return {}
    start, end = timeutil.day_bounds(day, branch.timezone)
    rows = _work(session, branch, setting, start=start, end=end)
    waiting = session.execute(select(func.count()).select_from(Invoice).where(
        Invoice.branch_id == branch.id, Invoice.status.in_(("signed", "sent")))).scalar_one()
    rejected = session.execute(select(func.count()).select_from(Invoice).where(
        Invoice.branch_id == branch.id, Invoice.status == "rejected")).scalar_one()
    return {"unbilled_count": len(rows), "unbilled_vnd": sum(r["amount_vnd"] for r in rows),
            "invoices_waiting": waiting, "invoices_rejected": rejected}
