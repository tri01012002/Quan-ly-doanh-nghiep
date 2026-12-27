"""Accounting integration (Điều 3, test cases TC-003-01..09).

What goes to the accounting software: customers (đối tượng), services (hàng hóa, dịch vụ), receipts and refunds
(phiếu thu / chi, with their journal entry) and issued invoices (with their revenue and output VAT entry).

How it is sent:
1. **Queue.** A sync run reads the CRM records from the connection's start day and builds what would be sent,
   through the field mapping. A record is queued (a new ``SyncItem`` revision) only when that differs from what
   was queued last, so running the sync again records nothing twice, and a record changed later (a void, a
   replacement invoice) goes again as its next revision. A required field that is empty, or a value in the wrong
   format, holds the record back ("blocked") with the reason; the CRM record itself is never changed.
2. **Send.** Queued items go customers and services first, then receipts and invoices. Each is sent with its
   idempotency key (the CRM record), so the accounting software updates the same entry if a retry follows a
   timeout: sent exactly once. When the API cannot be reached, the item stays queued, the attempt is logged and
   it is retried later (1, 2, 4… minutes, at most an hour apart); "Đồng bộ ngay" retries at once.
3. **Approved tax figures are never overwritten.** A change to a transaction dated in a tax period whose figures
   were approved is held back ("tax_period_approved") until the owner reopens the period with a reason; the
   correction otherwise goes in the current period (a replacement / adjustment invoice, a refund).

The reconciliation compares the CRM, what was sent and what the accounting software holds (totals, tax,
discount, state), lists what is missing, held back, failed, different or only on one side, and never fixes
anything by itself. From any journal entry the trace leads back to the CRM record, its sync history and the
later corrections.

The built-in provider is "sandbox": a test accounting software kept in ``accounting_ledger``, with a switch to
simulate an outage and a tool to change an entry on the accounting side (to try the reconciliation). A real
software (MISA, Fast, Bravo…) plugs in behind ``_post`` with the same contract.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    AccountingConnection,
    Branch,
    Customer,
    DocumentCounter,
    Invoice,
    InvoiceLine,
    InvoiceSetting,
    LedgerRecord,
    Payment,
    Service,
    SyncAttempt,
    SyncItem,
    TaxPeriod,
)
from spa.services import permissions
from spa.tenancy import TenantContext

VIEWERS = ("owner", "manager", "accountant")
OPERATORS = ("owner", "accountant")
ORDER = ("customer", "service", "payment", "invoice")  # references first
ENTITY_LABELS = {"customer": "Khách hàng", "service": "Dịch vụ", "payment": "Phiếu thu / chi", "invoice": "Hóa đơn"}
STATUS_LABELS = {"pending": "Chờ gửi", "sent": "Đã đồng bộ", "failed": "Lỗi, sẽ thử lại", "blocked": "Bị giữ lại",
                 "superseded": "Đã có bản mới hơn"}
LOCK_MINUTES = 5
MAX_BACKOFF_MINUTES = 60

# CRM fields each record offers, with their label.
SOURCE_FIELDS = {
    "customer": {"id": "Mã định danh CRM", "code": "Mã khách", "full_name": "Tên khách", "phone": "Điện thoại",
                 "email": "Email", "date_of_birth": "Ngày sinh", "created_day": "Ngày tạo"},
    "service": {"id": "Mã định danh CRM", "code": "Mã dịch vụ", "name": "Tên dịch vụ", "category": "Nhóm",
                "price_vnd": "Đơn giá", "vat_rate": "Thuế suất", "currency": "Loại tiền"},
    "payment": {"id": "Mã giao dịch CRM", "receipt_no": "Số phiếu", "day": "Ngày chứng từ", "kind": "Loại phiếu",
                "method": "Hình thức", "amount_vnd": "Số tiền", "currency": "Loại tiền", "customer_code": "Mã khách",
                "customer_name": "Tên khách", "reference": "Mã giao dịch ngân hàng", "state": "Trạng thái",
                "lines": "Bút toán"},
    "invoice": {"id": "Mã hóa đơn CRM", "number": "Ký hiệu - số", "issue_day": "Ngày hóa đơn", "kind": "Loại hóa đơn",
                "related_number": "Hóa đơn gốc", "customer_code": "Mã khách", "buyer_name": "Người mua",
                "buyer_tax_code": "MST người mua", "subtotal_vnd": "Tiền hàng", "discount_vnd": "Chiết khấu",
                "vat_vnd": "Tiền thuế", "total_vnd": "Tổng tiền", "currency": "Loại tiền",
                "authority_code": "Mã cơ quan thuế", "state": "Trạng thái", "lines": "Bút toán"},
}
# Fields that identify the record: always mapped and required.
IDENTITY = {"customer": "id", "service": "id", "payment": "id", "invoice": "id"}
DEFAULT_MAP = {
    "customer": [("id", "MaDoiTuongCRM", True), ("code", "MaKH", True), ("full_name", "TenKH", True),
                 ("phone", "DienThoai", False), ("email", "Email", False)],
    "service": [("id", "MaHangCRM", True), ("code", "MaHang", True), ("name", "TenHang", True),
                ("vat_rate", "ThueSuat", True), ("price_vnd", "DonGia", False), ("currency", "LoaiTien", True)],
    "payment": [("id", "MaGiaoDichCRM", True), ("receipt_no", "SoChungTu", True), ("day", "NgayChungTu", True),
                ("customer_code", "MaKH", True), ("kind", "LoaiPhieu", True), ("method", "HinhThuc", True),
                ("amount_vnd", "SoTien", True), ("currency", "LoaiTien", True), ("reference", "MaThamChieu", False),
                ("state", "TrangThai", True), ("lines", "ButToan", True)],
    "invoice": [("id", "MaHoaDonCRM", True), ("number", "SoHoaDon", True), ("issue_day", "NgayHoaDon", True),
                ("kind", "LoaiHoaDon", True), ("related_number", "HoaDonGoc", False), ("customer_code", "MaKH", False),
                ("buyer_tax_code", "MSTNguoiMua", False), ("subtotal_vnd", "TienHang", True),
                ("discount_vnd", "ChietKhau", True), ("vat_vnd", "TienThue", True), ("total_vnd", "TongTien", True),
                ("currency", "LoaiTien", True), ("authority_code", "MaCQT", False), ("state", "TrangThai", True),
                ("lines", "ButToan", True)],
}
# Amount fields the reconciliation compares, and the document number used to spot duplicates.
COMPARED = {"payment": ("amount_vnd", "state"), "invoice": ("subtotal_vnd", "discount_vnd", "vat_vnd", "total_vnd", "state")}
DOC_NUMBER = {"payment": "receipt_no", "invoice": "number"}
DATE_FIELDS = {"day", "issue_day", "created_day", "date_of_birth"}
AMOUNT_FIELDS = {"price_vnd", "amount_vnd", "subtotal_vnd", "discount_vnd", "vat_vnd", "total_vnd"}
FORMATS = {
    "currency": (re.compile(r"^[A-Z]{3}$"), "mã tiền tệ 3 chữ in hoa (VND)"),
    "email": (re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$"), "email"),
    "buyer_tax_code": (re.compile(r"^(\d{10}(-\d{3})?|\d{12})$"), "mã số thuế 10, 10-3 hoặc 12 số"),
    "phone": (re.compile(r"^\+?\d{9,15}$"), "số điện thoại"),
}
REMOTE_PREFIX = {"customer": "DT", "service": "VT", "payment": "BT", "invoice": "BT"}
CASH_ACCOUNT = {"cash": "1111"}  # anything else goes through the bank (1121)
TARGET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")


class AccountingUnavailable(Exception):
    """The accounting API could not be reached (or timed out)."""


class AccountingRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- connection and mapping

def _connection(session: Session, organization_id: str, *, create: bool = True) -> AccountingConnection | None:
    conn = session.execute(select(AccountingConnection).where(
        AccountingConnection.organization_id == organization_id)).scalar_one_or_none()
    if conn is None and create:
        conn = AccountingConnection(organization_id=organization_id, provider="sandbox", enabled=True,
                                    simulate_outage=False, start_day=_org_today(session, organization_id) - timedelta(days=30))
        session.add(conn)
        session.flush()
    return conn


def _org_tz(session: Session, organization_id: str) -> str:
    tz = session.execute(select(Branch.timezone).where(Branch.organization_id == organization_id)
                         .order_by(Branch.created_at)).scalars().first()
    return tz or "Asia/Ho_Chi_Minh"


def _org_today(session: Session, organization_id: str) -> date:
    return timeutil.local_today(_org_tz(session, organization_id))


def field_map(conn: AccountingConnection) -> dict[str, list[dict]]:
    if conn.field_map_json:
        return json.loads(conn.field_map_json)
    return {e: [{"source": s, "target": t, "required": r} for s, t, r in rows] for e, rows in DEFAULT_MAP.items()}


def _require_viewer(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "accounting.view")
    if ctx.branch_ids is not None:
        raise Forbidden("Accounting covers the whole company", code="accounting_whole_company_only")


def _require_operator(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "accounting.operate")
    if ctx.branch_ids is not None:
        raise Forbidden("Accounting covers the whole company", code="accounting_whole_company_only")


def connection_out(session: Session, ctx: TenantContext) -> dict:
    _require_viewer(session, ctx)
    conn = _connection(session, ctx.organization_id)
    session.commit()
    counts = dict(session.execute(select(SyncItem.status, func.count()).where(
        SyncItem.organization_id == ctx.organization_id).group_by(SyncItem.status)).all())
    return {
        "provider": conn.provider, "provider_label": "Phần mềm kế toán thử (sandbox)", "is_test": True,
        "enabled": conn.enabled, "start_day": conn.start_day, "simulate_outage": conn.simulate_outage,
        "last_run_at": conn.last_run_at, "counts": {s: counts.get(s, 0) for s in STATUS_LABELS},
        "mapping": field_map(conn), "source_fields": SOURCE_FIELDS, "identity": IDENTITY,
        "entity_labels": ENTITY_LABELS, "status_labels": STATUS_LABELS,
        "can_operate": permissions.has(session, ctx, "accounting.operate"),
    }


def update_connection(session: Session, ctx: TenantContext, *, enabled: bool | None = None,
                      start_day: date | None = None, simulate_outage: bool | None = None) -> dict:
    _require_operator(session, ctx)
    conn = _connection(session, ctx.organization_id)
    if enabled is not None:
        conn.enabled = enabled
    if start_day is not None:
        if start_day > _org_today(session, ctx.organization_id):
            raise InvalidRequest("The start day cannot be in the future", code="accounting_start_future")
        conn.start_day = start_day
    if simulate_outage is not None:
        if conn.provider != "sandbox":
            raise InvalidRequest("Only the test connection can simulate an outage", code="outage_test_only")
        conn.simulate_outage = simulate_outage
    conn.updated_at = timeutil.now()
    session.commit()
    return connection_out(session, ctx)


def set_mapping(session: Session, ctx: TenantContext, mapping: dict[str, list[dict]]) -> dict:
    """Owner / accountant: which CRM field goes to which accounting field, and which must be filled."""
    _require_operator(session, ctx)
    conn = _connection(session, ctx.organization_id)
    current = field_map(conn)
    for entity, rows in mapping.items():
        if entity not in SOURCE_FIELDS:
            raise InvalidRequest("Unknown record type", code="mapping_entity")
        clean, targets = [], set()
        for row in rows:
            source, target = row.get("source"), (row.get("target") or "").strip()
            if source not in SOURCE_FIELDS[entity]:
                raise InvalidRequest("Unknown CRM field", code="mapping_source", details={"source": source})
            if not TARGET_RE.match(target):
                raise InvalidRequest("Accounting field names: letters, digits, _ (max 40)", code="mapping_target",
                                     details={"target": target})
            if target in targets:
                raise InvalidRequest("Two CRM fields go to the same accounting field", code="mapping_target_duplicate",
                                     details={"target": target})
            targets.add(target)
            clean.append({"source": source, "target": target, "required": bool(row.get("required"))})
        identity = next((r for r in clean if r["source"] == IDENTITY[entity]), None)
        if identity is None:
            raise InvalidRequest("The CRM identifier must stay mapped", code="mapping_identity_required",
                                 details={"entity": entity})
        identity["required"] = True
        current[entity] = clean
    conn.field_map_json = json.dumps(current, ensure_ascii=False)
    conn.updated_at = timeutil.now()
    session.commit()
    return connection_out(session, ctx)


def reset_mapping(session: Session, ctx: TenantContext) -> dict:
    _require_operator(session, ctx)
    conn = _connection(session, ctx.organization_id)
    conn.field_map_json = None
    conn.updated_at = timeutil.now()
    session.commit()
    return connection_out(session, ctx)


# --------------------------------------------------------------------------- reading CRM records

def _local_day(value: datetime, tz: str) -> date:
    return value.astimezone(timeutil.zone(tz)).date()


def _payment_lines(kind: str, method: str, amount: int, voided: bool) -> list[dict]:
    if voided:
        return []
    money = CASH_ACCOUNT.get(method, "1121")
    if kind == "refund":
        return [{"account": "131", "debit": amount, "credit": 0, "memo": "Hoàn tiền khách"},
                {"account": money, "debit": 0, "credit": amount, "memo": "Chi trả khách"}]
    return [{"account": money, "debit": amount, "credit": 0, "memo": "Thu tiền khách"},
            {"account": "131", "debit": 0, "credit": amount, "memo": "Giảm công nợ khách"}]


def _invoice_lines(subtotal: int, vat: int, total: int) -> list[dict]:
    lines = [{"account": "131", "debit": total, "credit": 0, "memo": "Phải thu khách theo hóa đơn"},
             {"account": "5113", "debit": 0, "credit": subtotal, "memo": "Doanh thu cung cấp dịch vụ"}]
    if vat:
        lines.append({"account": "33311", "debit": 0, "credit": vat, "memo": "Thuế GTGT đầu ra"})
    if total < 0:  # an adjustment that lowers the amount: the same entry, reversed
        lines = [{**ln, "debit": -ln["credit"], "credit": -ln["debit"]} for ln in lines]
    return lines


def invoice_number(invoice: Invoice) -> str | None:
    return f"{invoice.symbol}-{invoice.number:07d}" if invoice.symbol and invoice.number else None


def _raw_records(session: Session, conn: AccountingConnection, entity: str, *, source_id: str | None = None,
                 start: date | None = None, end: date | None = None) -> list[dict]:
    """The CRM records of one type, as plain values (before mapping)."""
    org = conn.organization_id
    tz = _org_tz(session, org)
    start = start or conn.start_day
    out = []
    if entity == "customer":
        q = select(Customer).where(Customer.organization_id == org, Customer.deleted_at.is_(None))
        if source_id:
            q = select(Customer).where(Customer.organization_id == org, Customer.id == source_id)
        for c in session.execute(q.order_by(Customer.created_at)).scalars():
            out.append({"_ref": c.code or c.id[:8], "_day": None, "_link": f"#/customers/{c.id}",
                        "id": c.id, "code": c.code, "full_name": c.full_name, "phone": c.phone, "email": c.email,
                        "date_of_birth": c.date_of_birth, "created_day": _local_day(c.created_at, tz)})
    elif entity == "service":
        q = select(Service).where(Service.organization_id == org)
        q = q.where(Service.id == source_id) if source_id else q.where(Service.is_active.is_(True))
        setting = session.execute(select(InvoiceSetting).where(InvoiceSetting.organization_id == org)).scalar_one_or_none()
        from spa.services.invoices import vat_rate_for  # noqa: PLC0415

        for s in session.execute(q.order_by(Service.code)).scalars():
            rate = vat_rate_for(s, setting) if setting is not None else (s.vat_rate or None)
            out.append({"_ref": s.code, "_day": None, "_link": f"#/settings/services", "id": s.id, "code": s.code,
                        "name": s.name, "category": s.category, "price_vnd": s.price_vnd, "vat_rate": rate,
                        "currency": "VND"})
    elif entity == "payment":
        q = select(Payment, Customer).join(Customer, Customer.id == Payment.customer_id).where(Payment.organization_id == org)
        if source_id:
            q = q.where(Payment.id == source_id)
        else:
            s, _ = timeutil.day_bounds(start, tz)
            q = q.where(Payment.received_at >= s)
            if end:
                _, e = timeutil.day_bounds(end, tz)
                q = q.where(Payment.received_at < e)
        for p, c in session.execute(q.order_by(Payment.received_at, Payment.receipt_no)).all():
            voided = p.voided_at is not None
            out.append({"_ref": p.receipt_no, "_day": _local_day(p.received_at, tz), "_link": f"#/cashier/{c.id}",
                        "id": p.id, "receipt_no": p.receipt_no, "day": _local_day(p.received_at, tz), "kind": p.kind,
                        "method": p.method, "amount_vnd": p.amount_vnd, "currency": "VND", "customer_code": c.code,
                        "customer_name": c.full_name, "reference": p.reference,
                        "state": "void" if voided else "valid",
                        "lines": _payment_lines(p.kind, p.method, p.amount_vnd, voided)})
    elif entity == "invoice":
        q = select(Invoice).where(Invoice.organization_id == org, Invoice.status.in_(("coded", "replaced")))
        if source_id:
            q = select(Invoice).where(Invoice.organization_id == org, Invoice.id == source_id)
        else:
            q = q.where(Invoice.issue_day >= start)
            if end:
                q = q.where(Invoice.issue_day <= end)
        for inv in session.execute(q.order_by(Invoice.issue_day, Invoice.number)).scalars():
            discount = session.execute(select(func.coalesce(func.sum(InvoiceLine.discount_vnd), 0)).where(
                InvoiceLine.invoice_id == inv.id)).scalar_one()
            related = session.get(Invoice, inv.related_invoice_id) if inv.related_invoice_id else None
            customer = session.get(Customer, inv.customer_id) if inv.customer_id else None
            out.append({"_ref": invoice_number(inv) or inv.id[:8], "_day": inv.issue_day, "_link": f"#/invoices/{inv.id}",
                        "id": inv.id, "number": invoice_number(inv), "issue_day": inv.issue_day, "kind": inv.kind,
                        "related_number": invoice_number(related) if related else None,
                        "customer_code": customer.code if customer else None, "buyer_name": inv.buyer_name,
                        "buyer_tax_code": inv.buyer_tax_code, "subtotal_vnd": inv.subtotal_vnd,
                        "discount_vnd": int(discount), "vat_vnd": inv.vat_vnd, "total_vnd": inv.total_vnd,
                        "currency": "VND", "authority_code": inv.authority_code,
                        "state": "replaced" if inv.status == "replaced" else "valid",
                        # The replacement carries the whole amount: the replaced one no longer counts.
                        "lines": [] if inv.status == "replaced"
                        else _invoice_lines(inv.subtotal_vnd, inv.vat_vnd, inv.total_vnd)})
    return out


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def build_payload(raw: dict, rows: list[dict]) -> tuple[dict, list[dict]]:
    """Mapped payload (accounting field -> value) and the problems: required fields left empty, wrong formats."""
    payload, problems = {}, []
    for row in rows:
        source, target = row["source"], row["target"]
        value = raw.get(source)
        empty = value is None or value == ""  # an empty journal (a void receipt) is still a value
        if empty:
            if row.get("required"):
                problems.append({"field": source, "target": target, "code": "missing_required"})
            payload[target] = None
            continue
        if source in DATE_FIELDS and not isinstance(value, date):
            problems.append({"field": source, "target": target, "code": "invalid_format", "expected": "ngày YYYY-MM-DD"})
        elif source in AMOUNT_FIELDS and not isinstance(value, int):
            problems.append({"field": source, "target": target, "code": "invalid_format", "expected": "số nguyên (đồng)"})
        elif source in FORMATS and not FORMATS[source][0].match(str(value)):
            problems.append({"field": source, "target": target, "code": "invalid_format", "expected": FORMATS[source][1]})
        payload[target] = _json_value(value)
    return payload, problems


def _hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _problem_text(entity: str, problems: list[dict]) -> str:
    parts = []
    for p in problems:
        label = SOURCE_FIELDS[entity].get(p["field"], p["field"])
        if p["code"] == "missing_required":
            parts.append(f"thiếu {label} ({p['target']})")
        else:
            parts.append(f"{label} ({p['target']}) sai định dạng, cần {p['expected']}")
    return "; ".join(parts)


# --------------------------------------------------------------------------- tax periods (lock)

def approved_period_for(session: Session, organization_id: str, day: date | None) -> TaxPeriod | None:
    if day is None:
        return None
    keys = (f"{day.year}-{day.month:02d}", f"{day.year}-Q{(day.month - 1) // 3 + 1}")
    return session.execute(select(TaxPeriod).where(
        TaxPeriod.organization_id == organization_id, TaxPeriod.period.in_(keys),
        TaxPeriod.status == "approved")).scalars().first()


# --------------------------------------------------------------------------- queue

def _latest(session: Session, organization_id: str, entity: str, source_id: str) -> SyncItem | None:
    return session.execute(select(SyncItem).where(
        SyncItem.organization_id == organization_id, SyncItem.entity == entity, SyncItem.source_id == source_id)
        .order_by(SyncItem.revision.desc()).limit(1)).scalar_one_or_none()


def _queue_one(session: Session, conn: AccountingConnection, entity: str, raw: dict, rows: list[dict], *,
               force: bool = False) -> SyncItem | None:
    payload, problems = build_payload(raw, rows)
    digest = _hash(payload)
    org = conn.organization_id
    latest = _latest(session, org, entity, raw["id"])
    if latest is not None and latest.payload_hash == digest and not force:
        if latest.status == "blocked" and not problems and latest.last_error_code == "tax_period_approved" \
                and approved_period_for(session, org, raw["_day"]) is None:
            latest.status, latest.last_error_code, latest.last_error = "pending", None, None  # the period was reopened
        return None
    item = SyncItem(organization_id=org, entity=entity, source_id=raw["id"], source_ref=raw["_ref"],
                    source_day=raw["_day"], revision=(latest.revision + 1) if latest else 1,
                    payload_json=json.dumps(payload, ensure_ascii=False), payload_hash=digest, status="pending",
                    attempts=0)
    # Something already in the books changes: not over figures of an approved tax period.
    in_books = latest is not None and session.execute(select(SyncItem.id).where(
        SyncItem.organization_id == org, SyncItem.entity == entity, SyncItem.source_id == raw["id"],
        SyncItem.status == "sent").limit(1)).first() is not None
    locked = approved_period_for(session, org, raw["_day"]) if in_books else None
    if problems:
        item.status, item.last_error_code, item.last_error = "blocked", problems[0]["code"], _problem_text(entity, problems)[:500]
    elif locked is not None:
        item.status, item.last_error_code = "blocked", "tax_period_approved"
        item.last_error = (f"Thuộc kỳ thuế {locked.period} đã duyệt: không ghi đè số đã duyệt. Điều chỉnh ở kỳ hiện tại "
                           f"hoặc nhờ chủ spa mở lại kỳ có lý do.")
    try:
        with session.begin_nested():
            session.add(item)
            if latest is not None and latest.status in ("pending", "failed", "blocked"):
                latest.status = "superseded"
    except IntegrityError:  # another run queued this revision a moment ago
        return None
    return item


def queue_changes(session: Session, organization_id: str) -> dict:
    """Queue every record whose payload changed since it was last queued. Returns how many per type."""
    conn = _connection(session, organization_id)
    mapping = field_map(conn)
    queued = {}
    for entity in ORDER:
        n = 0
        for raw in _raw_records(session, conn, entity):
            if entity == "customer" and not _customer_needed(session, conn, raw):
                continue
            if _queue_one(session, conn, entity, raw, mapping[entity]) is not None:
                n += 1
        queued[entity] = n
    session.commit()
    return queued


def _customer_needed(session: Session, conn: AccountingConnection, raw: dict) -> bool:
    """Customers go when they have a receipt or an invoice in the books (or were already sent)."""
    if _latest(session, conn.organization_id, "customer", raw["id"]) is not None:
        return True
    tz = _org_tz(session, conn.organization_id)
    s, _ = timeutil.day_bounds(conn.start_day, tz)
    paid = session.execute(select(Payment.id).where(Payment.customer_id == raw["id"], Payment.received_at >= s).limit(1)).first()
    billed = session.execute(select(Invoice.id).where(
        Invoice.customer_id == raw["id"], Invoice.status.in_(("coded", "replaced")),
        Invoice.issue_day >= conn.start_day).limit(1)).first()
    return bool(paid or billed)


# --------------------------------------------------------------------------- the accounting software (sandbox)

def _next_remote(session: Session, organization_id: str, entity: str) -> str:
    prefix = REMOTE_PREFIX[entity]
    counter = session.execute(select(DocumentCounter).where(
        DocumentCounter.organization_id == organization_id, DocumentCounter.doc_type == f"ledger_{prefix}",
        DocumentCounter.year == 0).with_for_update()).scalar_one_or_none()
    if counter is None:
        counter = DocumentCounter(organization_id=organization_id, doc_type=f"ledger_{prefix}", year=0, last_number=0)
        session.add(counter)
    counter.last_number += 1
    return f"{prefix}{counter.last_number:06d}"


def _target(rows: list[dict], source: str) -> str | None:
    return next((r["target"] for r in rows if r["source"] == source), None)


def _post(session: Session, conn: AccountingConnection, item: SyncItem, rows: list[dict]) -> str:
    """Send one item. Same idempotency key = same entry: a retry, or a run at the same time, never adds one."""
    if conn.simulate_outage:
        raise AccountingUnavailable("Không kết nối được phần mềm kế toán (mô phỏng mất kết nối)")
    payload = json.loads(item.payload_json)
    org = conn.organization_id
    # The accounting software refuses an entry for a customer it does not know.
    if item.entity in ("payment", "invoice"):
        code_field = _target(rows, "customer_code")
        code = payload.get(code_field) if code_field else None
        if code:
            customer_rows = field_map(conn)["customer"]
            code_target = _target(customer_rows, "code")
            known = any(json.loads(r.payload_json).get(code_target) == code for r in session.execute(
                select(LedgerRecord).where(LedgerRecord.organization_id == org, LedgerRecord.entity == "customer")).scalars())
            if not known:
                raise AccountingRefused("missing_reference", f"Khách {code} chưa có trong phần mềm kế toán")
    key = f"{item.entity}:{item.source_id}"
    record = session.execute(select(LedgerRecord).where(
        LedgerRecord.organization_id == org, LedgerRecord.external_key == key)).scalar_one_or_none()
    lines_field = _target(rows, "lines")
    lines = payload.get(lines_field) if lines_field else None
    now = timeutil.now()
    entry = {"revision": item.revision, "at": now.isoformat(), "payload": payload}
    if record is None:
        record = LedgerRecord(organization_id=org, entity=item.entity, external_key=key,
                              remote_id=_next_remote(session, org, item.entity), revision=item.revision,
                              payload_json=item.payload_json, lines_json=json.dumps(lines, ensure_ascii=False) if lines is not None else None,
                              history_json=json.dumps([entry], ensure_ascii=False), created_at=now, updated_at=now)
        session.add(record)
        session.flush()
    elif item.revision > record.revision:
        record.revision = item.revision
        record.payload_json = item.payload_json
        record.lines_json = json.dumps(lines, ensure_ascii=False) if lines is not None else None
        record.history_json = json.dumps(json.loads(record.history_json) + [entry], ensure_ascii=False)
        record.updated_at = now
    return record.remote_id


def _backoff(attempts: int) -> timedelta:
    return timedelta(minutes=min(2 ** max(attempts - 1, 0), MAX_BACKOFF_MINUTES))


def _acquire(session: Session, conn: AccountingConnection) -> bool:
    now = timeutil.now()
    taken = session.execute(update(AccountingConnection).where(
        AccountingConnection.id == conn.id,
        (AccountingConnection.sync_lock_until.is_(None)) | (AccountingConnection.sync_lock_until < now))
        .values(sync_lock_until=now + timedelta(minutes=LOCK_MINUTES)).execution_options(synchronize_session=False))
    session.commit()
    return taken.rowcount == 1


def send_queue(session: Session, organization_id: str, *, force: bool = False) -> dict:
    conn = _connection(session, organization_id)
    mapping = field_map(conn)
    now = timeutil.now()
    sent = failed = 0
    rank = {e: i for i, e in enumerate(ORDER)}
    items = session.execute(select(SyncItem).where(
        SyncItem.organization_id == organization_id, SyncItem.status.in_(("pending", "failed")))
        .order_by(SyncItem.created_at)).scalars().all()
    items.sort(key=lambda i: (rank[i.entity], i.created_at, i.source_ref))
    for item in items:
        if not force and item.next_attempt_at is not None and item.next_attempt_at > now:
            continue
        item.attempts += 1
        try:
            with session.begin_nested():
                remote = _post(session, conn, item, mapping[item.entity])
        except (AccountingUnavailable, AccountingRefused) as err:
            code = err.code if isinstance(err, AccountingRefused) else "connection_failed"
            item.status, item.last_error_code, item.last_error = "failed", code, str(err)[:500]
            item.next_attempt_at = now + _backoff(item.attempts)
            session.add(SyncAttempt(item_id=item.id, attempt=item.attempts, at=now, ok=False, error_code=code, message=str(err)[:500]))
            failed += 1
            continue
        item.status, item.remote_id, item.sent_at = "sent", remote, now
        item.last_error_code = item.last_error = item.next_attempt_at = None
        session.add(SyncAttempt(item_id=item.id, attempt=item.attempts, at=now, ok=True, message=f"Đã ghi {remote}"))
        sent += 1
    session.commit()
    return {"sent": sent, "failed": failed}


def run(session: Session, organization_id: str, *, force: bool = False) -> dict:
    """Queue what changed, then send. A second run while one is going does nothing (``busy``)."""
    conn = _connection(session, organization_id)
    session.commit()
    if not conn.enabled:
        return {"busy": False, "disabled": True, "queued": {}, "sent": 0, "failed": 0}
    if not _acquire(session, conn):
        return {"busy": True, "queued": {}, "sent": 0, "failed": 0}
    try:
        queued = queue_changes(session, organization_id)
        result = send_queue(session, organization_id, force=force)
    finally:
        session.rollback()
        session.execute(update(AccountingConnection).where(AccountingConnection.id == conn.id)
                        .values(sync_lock_until=None, last_run_at=timeutil.now())
                        .execution_options(synchronize_session=False))
        session.commit()
        session.expire(conn)
    return {"busy": False, "queued": queued, **result}


def run_now(session: Session, ctx: TenantContext) -> dict:
    _require_operator(session, ctx)
    return run(session, ctx.organization_id, force=True)


def run_due(session: Session) -> int:
    """Background job: every enabled connection, retries only when their time has come."""
    from spa.services import automation  # noqa: PLC0415

    total = 0
    for org in session.execute(select(AccountingConnection.organization_id).where(
            AccountingConnection.enabled.is_(True))).scalars().all():
        if not automation.enabled(session, org, "accounting_sync"):
            continue
        total += run(session, org)["sent"]
    return total


def resend(session: Session, ctx: TenantContext, item_id: str) -> dict:
    """Send a record again as a new revision (after fixing a difference on the accounting side). Held back if its
    tax period was approved."""
    _require_operator(session, ctx)
    item = session.get(SyncItem, item_id)
    if item is None or item.organization_id != ctx.organization_id:
        raise NotFound("Sync item not found", code="sync_item_not_found")
    conn = _connection(session, ctx.organization_id)
    raws = _raw_records(session, conn, item.entity, source_id=item.source_id)
    if not raws:
        raise NotFound("The CRM record is gone", code="sync_source_missing")
    latest = _latest(session, ctx.organization_id, item.entity, item.source_id)
    if latest.status in ("pending", "failed"):
        raise Conflict("Already waiting to be sent", code="sync_already_queued")
    new = _queue_one(session, conn, item.entity, raws[0], field_map(conn)[item.entity], force=True)
    session.commit()
    if new is not None and new.status == "pending":
        send_queue(session, ctx.organization_id, force=True)
    return item_out(session, session.get(SyncItem, new.id) if new else latest, with_attempts=True)


# --------------------------------------------------------------------------- reading the queue

def item_out(session: Session, item: SyncItem, *, with_attempts: bool = False) -> dict:
    out = {"id": item.id, "entity": item.entity, "entity_label": ENTITY_LABELS[item.entity], "source_id": item.source_id,
           "source_ref": item.source_ref, "source_day": item.source_day, "revision": item.revision,
           "status": item.status, "status_label": STATUS_LABELS[item.status], "attempts": item.attempts,
           "next_attempt_at": item.next_attempt_at, "error_code": item.last_error_code, "error": item.last_error,
           "remote_id": item.remote_id, "created_at": item.created_at, "sent_at": item.sent_at,
           "payload": json.loads(item.payload_json)}
    if with_attempts:
        out["attempts_log"] = [{"at": a.at, "ok": a.ok, "error_code": a.error_code, "message": a.message}
                               for a in session.execute(select(SyncAttempt).where(SyncAttempt.item_id == item.id)
                                                        .order_by(SyncAttempt.attempt)).scalars()]
    return out


def queue(session: Session, ctx: TenantContext, *, status: str | None = None, entity: str | None = None,
          limit: int = 200) -> list[dict]:
    _require_viewer(session, ctx)
    q = select(SyncItem).where(SyncItem.organization_id == ctx.organization_id)
    if status == "problems":
        q = q.where(SyncItem.status.in_(("failed", "blocked")))
    elif status:
        q = q.where(SyncItem.status == status)
    else:
        q = q.where(SyncItem.status != "superseded")
    if entity:
        q = q.where(SyncItem.entity == entity)
    items = session.execute(q.order_by(SyncItem.created_at.desc(), SyncItem.source_ref).limit(max(1, min(limit, 500)))).scalars()
    return [item_out(session, i) for i in items]


def item_detail(session: Session, ctx: TenantContext, item_id: str) -> dict:
    _require_viewer(session, ctx)
    item = session.get(SyncItem, item_id)
    if item is None or item.organization_id != ctx.organization_id:
        raise NotFound("Sync item not found", code="sync_item_not_found")
    return item_out(session, item, with_attempts=True)


def preview(session: Session, ctx: TenantContext, entity: str, source_id: str | None = None) -> dict:
    """Field by field: CRM value, accounting field, value sent, and what is missing or malformed (TC-003-04)."""
    _require_viewer(session, ctx)
    if entity not in SOURCE_FIELDS:
        raise InvalidRequest("Unknown record type", code="mapping_entity")
    conn = _connection(session, ctx.organization_id)
    session.commit()
    raws = _raw_records(session, conn, entity, source_id=source_id) if source_id else _raw_records(session, conn, entity)
    if not raws:
        raise NotFound("No record of this type to preview", code="preview_empty")
    raw = raws[-1] if not source_id else raws[0]
    rows = field_map(conn)[entity]
    payload, problems = build_payload(raw, rows)
    flagged = {p["field"]: p for p in problems}
    return {"entity": entity, "source_ref": raw["_ref"], "source_id": raw["id"], "fields": [
        {"source": r["source"], "label": SOURCE_FIELDS[entity][r["source"]], "target": r["target"],
         "required": r["required"], "crm_value": _json_value(raw.get(r["source"])), "sent_value": payload.get(r["target"]),
         "problem": flagged.get(r["source"], {}).get("code")} for r in rows],
        "problems": _problem_text(entity, problems) if problems else None}


# --------------------------------------------------------------------------- reconciliation

def reconcile(session: Session, ctx: TenantContext, *, start: date, end: date) -> dict:
    """CRM ↔ sent ↔ accounting for receipts and invoices of the period (TC-003-02, 07). Reports only."""
    _require_viewer(session, ctx)
    if end < start or (end - start).days > 366:
        raise InvalidRequest("Pick up to one year, start before end", code="report_range")
    conn = _connection(session, ctx.organization_id)
    session.commit()
    mapping = field_map(conn)
    org = ctx.organization_id
    issues, matched, checked = [], 0, 0
    seen_keys = set()
    for entity in ("payment", "invoice"):
        rows = mapping[entity]
        for raw in _raw_records(session, conn, entity, start=start, end=end):
            checked += 1
            key = f"{entity}:{raw['id']}"
            seen_keys.add(key)
            payload, problems = build_payload(raw, rows)
            latest = _latest(session, org, entity, raw["id"])
            record = session.execute(select(LedgerRecord).where(
                LedgerRecord.organization_id == org, LedgerRecord.external_key == key)).scalar_one_or_none()
            base = {"entity": entity, "entity_label": ENTITY_LABELS[entity], "source_ref": raw["_ref"],
                    "source_id": raw["id"], "day": raw["_day"], "link": raw["_link"],
                    "remote_id": record.remote_id if record else None, "item_id": latest.id if latest else None}
            if problems:
                issues.append({**base, "kind": "invalid", "label": "Thiếu / sai định dạng",
                               "detail": _problem_text(entity, problems)})
                continue
            if latest is None:
                issues.append({**base, "kind": "not_synced", "label": "Chưa đồng bộ",
                               "detail": "Chưa từng gửi sang phần mềm kế toán"})
                continue
            if latest.status in ("pending", "failed", "blocked"):
                issues.append({**base, "kind": latest.status, "label": STATUS_LABELS[latest.status],
                               "detail": latest.last_error or "Đang chờ lần đồng bộ tới"})
                if record is None:
                    continue
            if record is None:
                issues.append({**base, "kind": "missing_remote", "label": "Thiếu bên kế toán",
                               "detail": "Đã gửi nhưng phần mềm kế toán không có bút toán"})
                continue
            remote = json.loads(record.payload_json)
            diffs = []
            for field in COMPARED[entity]:
                target = _target(rows, field)
                if target is None:
                    continue
                crm_value, acc_value = payload.get(target), remote.get(target)
                if crm_value != acc_value:
                    diffs.append({"field": field, "label": SOURCE_FIELDS[entity][field], "target": target,
                                  "crm": crm_value, "accounting": acc_value,
                                  "delta": (acc_value - crm_value) if isinstance(crm_value, int) and isinstance(acc_value, int) else None})
            if diffs:
                sent_payload = json.loads(latest.payload_json) if latest.status == "sent" else None
                changed_side = "accounting" if sent_payload == payload else "crm"
                locked = approved_period_for(session, org, raw["_day"])
                issues.append({**base, "kind": "mismatch", "label": "Lệch số liệu", "diffs": diffs,
                               "changed_side": changed_side, "locked_period": locked.period if locked else None,
                               "detail": "; ".join(f"{d['label']}: CRM {d['crm']} ≠ kế toán {d['accounting']}" for d in diffs)
                               + (" (sửa bên phần mềm kế toán)" if changed_side == "accounting" else " (CRM đã đổi sau lần gửi)")
                               + (f". Kỳ thuế {locked.period} đã duyệt: không tự ghi đè." if locked else "")})
            elif latest.status == "sent":
                matched += 1
    # Only on the accounting side, or twice under one document number.
    numbers: dict[tuple[str, str], list[str]] = {}
    for record in session.execute(select(LedgerRecord).where(
            LedgerRecord.organization_id == org, LedgerRecord.entity.in_(("payment", "invoice")))).scalars():
        rows = mapping[record.entity]
        payload = json.loads(record.payload_json)
        day_field = _target(rows, "day" if record.entity == "payment" else "issue_day")
        try:
            day = date.fromisoformat(payload.get(day_field)) if day_field and payload.get(day_field) else None
        except ValueError:
            day = None
        if day is None or not (start <= day <= end):
            continue
        number = payload.get(_target(rows, DOC_NUMBER[record.entity]) or "")
        numbers.setdefault((record.entity, str(number)), []).append(record.remote_id)
        entity, source_id = record.external_key.split(":", 1)
        if record.external_key not in seen_keys and not _raw_records(session, conn, entity, source_id=source_id):
            issues.append({"entity": entity, "entity_label": ENTITY_LABELS[entity], "source_ref": str(number),
                           "source_id": source_id, "day": day, "link": None, "remote_id": record.remote_id,
                           "item_id": None, "kind": "orphan", "label": "Chỉ có bên kế toán",
                           "detail": "Bút toán không còn giao dịch CRM tương ứng"})
    for (entity, number), remotes in numbers.items():
        if len(remotes) > 1:
            issues.append({"entity": entity, "entity_label": ENTITY_LABELS[entity], "source_ref": number,
                           "source_id": None, "day": None, "link": None, "remote_id": ", ".join(remotes),
                           "item_id": None, "kind": "duplicate", "label": "Trùng bên kế toán",
                           "detail": f"{len(remotes)} bút toán cùng số {number}"})
    by_kind: dict[str, int] = {}
    for i in issues:
        by_kind[i["kind"]] = by_kind.get(i["kind"], 0) + 1
    return {"start": start, "end": end, "checked": checked, "matched": matched, "issues": issues, "by_kind": by_kind}


def reconcile_csv(session: Session, ctx: TenantContext, *, start: date, end: date) -> str:
    report = reconcile(session, ctx, start=start, end=end)
    out = io.StringIO()
    out.write("﻿")
    w = csv.writer(out)
    w.writerow(["Loại", "Chứng từ CRM", "Ngày", "Vấn đề", "Chi tiết", "Bút toán kế toán"])
    for i in report["issues"]:
        w.writerow([i["entity_label"], i["source_ref"], i["day"] or "", i["label"], i["detail"], i["remote_id"] or ""])
    return out.getvalue()


# --------------------------------------------------------------------------- ledger and trace

def _record_out(record: LedgerRecord) -> dict:
    return {"remote_id": record.remote_id, "entity": record.entity, "entity_label": ENTITY_LABELS[record.entity],
            "revision": record.revision, "payload": json.loads(record.payload_json),
            "lines": json.loads(record.lines_json) if record.lines_json else None,
            "created_at": record.created_at, "updated_at": record.updated_at}


def ledger(session: Session, ctx: TenantContext, *, entity: str | None = None, q: str | None = None,
           limit: int = 200) -> list[dict]:
    _require_viewer(session, ctx)
    query = select(LedgerRecord).where(LedgerRecord.organization_id == ctx.organization_id)
    if entity:
        query = query.where(LedgerRecord.entity == entity)
    rows = session.execute(query.order_by(LedgerRecord.updated_at.desc())).scalars().all()
    term = (q or "").strip().lower()
    out = []
    for r in rows:
        item = _record_out(r)
        if term and term not in r.remote_id.lower() and term not in json.dumps(item["payload"], ensure_ascii=False).lower():
            continue
        out.append(item)
        if len(out) >= max(1, min(limit, 500)):
            break
    return out


def trace(session: Session, ctx: TenantContext, remote_id: str) -> dict:
    """From a journal entry back to the CRM record, its sync history and its later corrections (TC-003-09)."""
    _require_viewer(session, ctx)
    record = session.execute(select(LedgerRecord).where(
        LedgerRecord.organization_id == ctx.organization_id,
        func.upper(LedgerRecord.remote_id) == remote_id.strip().upper())).scalar_one_or_none()
    if record is None:
        raise NotFound("No such entry in the accounting software", code="ledger_entry_not_found")
    entity, source_id = record.external_key.split(":", 1)
    conn = _connection(session, ctx.organization_id)
    raws = _raw_records(session, conn, entity, source_id=source_id)
    source = None
    if raws:
        raw = raws[0]
        source = {"entity": entity, "id": raw["id"], "ref": raw["_ref"], "day": raw["_day"], "link": raw["_link"],
                  "values": {SOURCE_FIELDS[entity][k]: _json_value(v) for k, v in raw.items()
                             if not k.startswith("_") and k != "lines" and k in SOURCE_FIELDS[entity]}}
    items = session.execute(select(SyncItem).where(
        SyncItem.organization_id == ctx.organization_id, SyncItem.entity == entity, SyncItem.source_id == source_id)
        .order_by(SyncItem.revision)).scalars().all()
    corrections = []
    if entity == "payment":
        p = session.get(Payment, source_id)
        if p is not None and p.voided_at is not None:
            corrections.append({"kind": "void", "label": "Phiếu bị hủy", "at": p.voided_at, "detail": p.void_reason})
    elif entity == "invoice":
        inv = session.get(Invoice, source_id)
        if inv is not None:
            if inv.related_invoice_id:
                original = session.get(Invoice, inv.related_invoice_id)
                corrections.append({"kind": "corrects", "label": f"{'Thay thế' if inv.kind == 'replacement' else 'Điều chỉnh'} hóa đơn",
                                    "ref": invoice_number(original), "link": f"#/invoices/{original.id}",
                                    "detail": inv.correction_reason})
            for later in session.execute(select(Invoice).where(Invoice.related_invoice_id == inv.id)
                                         .order_by(Invoice.created_at)).scalars():
                corrections.append({"kind": later.kind, "label": "Bị thay thế bởi" if later.kind == "replacement" else "Được điều chỉnh bởi",
                                    "ref": invoice_number(later) or "(bản nháp)", "link": f"#/invoices/{later.id}",
                                    "status": later.status, "detail": later.correction_reason})
    return {"entry": {**_record_out(record), "history": json.loads(record.history_json)}, "source": source,
            "sync": [item_out(session, i, with_attempts=True) for i in items], "corrections": corrections}


# --------------------------------------------------------------------------- test tools (sandbox only)

def sandbox_edit(session: Session, ctx: TenantContext, remote_id: str, *, field: str, value) -> dict:
    """Owner, test connection only: change an entry on the accounting side, as an accountant would by hand there,
    to try the reconciliation (TC-003-07). Never touches the CRM."""
    ctx = permissions.require(session, ctx, "accounting.sandbox")
    conn = _connection(session, ctx.organization_id)
    if conn.provider != "sandbox":
        raise Forbidden("Only on the test accounting software", code="sandbox_only")
    record = session.execute(select(LedgerRecord).where(
        LedgerRecord.organization_id == ctx.organization_id, LedgerRecord.remote_id == remote_id)).scalar_one_or_none()
    if record is None:
        raise NotFound("No such entry", code="ledger_entry_not_found")
    payload = json.loads(record.payload_json)
    if field not in payload:
        raise InvalidRequest("No such field on this entry", code="sandbox_field")
    payload[field] = value
    record.payload_json = json.dumps(payload, ensure_ascii=False)
    record.history_json = json.dumps(json.loads(record.history_json) + [
        {"revision": record.revision, "at": timeutil.now().isoformat(), "edited_in_accounting": {field: value}}],
        ensure_ascii=False)
    record.updated_at = timeutil.now()
    session.commit()
    return _record_out(record)
