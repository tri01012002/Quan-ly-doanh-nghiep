"""Help for the accountant: what in the books needs a look, a supplier's e-invoice read into an expense form, a bank
statement matched with the transfers waiting to be confirmed.

Every finding is a rule that can be explained, with the rows it is about and the screen to settle it on. Nothing is
corrected, confirmed or posted by itself. Uploaded files are read in memory and not kept. With the AI switched on for
accounting (ai_config) the model may pick a cost category from a description and comment on the totals; every number it
writes must be among the figures it was given.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import DomainError, InvalidRequest
from spa.models import (Branch, CashClosing, Company, Customer, Expense, GoodsReceipt, Invoice, Payment, RecurringExpense, Supplier, SyncItem,
                        TaxPeriod)
from spa.models.inventory import EXPENSE_CATEGORIES
from spa.services import ai_config, finance, permissions, tax
from spa.services.textsearch import fold
from spa.tenancy import TenantContext

logger = logging.getLogger("spa.ai")
TZ = "Asia/Ho_Chi_Minh"
MAX_FILE = 5 * 1024 * 1024
MAX_XML = 30 * 1024 * 1024
MAX_ROWS = 5000
BIG_CASH_VND = 5_000_000  # input VAT on purchases from this amount needs a payment that is not cash (VAT law, from 01/07/2025)
CATEGORY_LABELS = {"rent": "Thuê mặt bằng", "salary": "Lương", "utilities": "Điện, nước, mạng", "marketing": "Marketing", "supplies": "Vật dụng",
                   "equipment": "Thiết bị", "maintenance": "Sửa chữa", "tax": "Thuế, phí", "bank_fee": "Phí ngân hàng",
                   "supplier": "Trả nhà cung cấp", "other": "Khác"}


def vnd(amount) -> str:
    return f"{int(amount or 0):,}đ".replace(",", ".")


# --------------------------------------------------------------------------- the review


def _finding(key: str, severity: str, title: str, why: str, link: str, rows: list[dict], amount: int = 0, *, count: int | None = None) -> dict:
    """``rows``: [{"label", "value"}], the first ones only; ``count`` is of all."""
    return {"key": key, "severity": severity, "title": title, "why": why, "link": link, "amount_vnd": int(amount), "count": len(rows) if count is None else count,
            "rows": rows[:8]}


def _day(moment: datetime) -> str:
    return f"{moment.astimezone(timeutil.zone(TZ)):%d/%m}"


SEVERITY = {"high": 0, "medium": 1, "low": 2}


def _month(month: str | None) -> tuple[str, date, date]:
    month = month or f"{timeutil.local_today(TZ):%Y-%m}"
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise InvalidRequest("Month is YYYY-MM", code="invalid_period")
    first = date.fromisoformat(f"{month}-01")
    return month, first, (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


SCREENS = ("payments.view", "expenses.view", "invoices.view", "accounting.view", "tax.view", "debts.view")


def review(session: Session, ctx: TenantContext, month: str | None = None) -> dict:
    """The month's books, checked, with the AI's comment on what to do first when it is on."""
    found = checks(session, ctx, month)
    month, first, last = _month(month)
    return {"month": month, "start_day": first, "end_day": last, "findings": found,
            "counts": {s: sum(f["severity"] == s for f in found) for s in SEVERITY},
            "checked": [p for p in SCREENS if permissions.has(session, ctx, p)], "comment": _comment(session, ctx, found) if found else None}


def checks(session: Session, ctx: TenantContext, month: str | None = None) -> list[dict]:
    """Worst first. Each group of checks needs the permission of the screen it comes from."""
    ctx = permissions.require(session, ctx, "ai.accounting")
    month, first, last = _month(month)
    today = timeutil.local_today(TZ)
    start, end = timeutil.range_bounds(first, last, TZ)
    branches = {b.id: b.name for b in session.execute(select(Branch).where(
        Branch.organization_id == ctx.organization_id, Branch.is_active.is_(True), ctx.only(Branch.id))).scalars()}
    ids = list(branches)
    can = {p: permissions.has(session, ctx, p) for p in SCREENS}
    found: list[dict] = []
    if can["payments.view"]:
        found += _money_in(session, ids, start, end, min(last, today), branches)
    if can["expenses.view"]:
        found += _money_out(session, ids, start, end, month, first, today)
    if can["invoices.view"]:
        found += _invoices(session, ctx, ids, first, last)
    if can["accounting.view"]:
        found += _sync(session, ctx)
    if can["tax.view"]:
        found += _tax(session, ctx, month, last, today, unbilled=can["invoices.view"])
    if can["debts.view"]:
        found += _debts(session, ctx, branches)
    found.sort(key=lambda f: (SEVERITY[f["severity"]], -f["amount_vnd"]))
    return found


def _money_in(session: Session, ids: list[str], start, end, until: date, branches: dict) -> list[dict]:
    out = []
    rows = session.execute(select(Payment, Customer.full_name).join(Customer, Customer.id == Payment.customer_id).where(
        Payment.branch_id.in_(ids), Payment.voided_at.is_(None), Payment.received_at >= start, Payment.received_at < end)
        .order_by(Payment.received_at)).all()
    last, twins = {}, []
    for p, name in rows:
        key = (p.customer_id, p.amount_vnd, p.kind, p.method)
        if key in last and p.received_at - last[key].received_at <= timedelta(minutes=15):
            twins.append((p, name, last[key]))
        last[key] = p
    if twins:
        out.append(_finding("double_receipt", "high", "Hai phiếu thu giống nhau", "Cùng khách, cùng số tiền, cùng hình thức trong 15 phút: có thể ghi hai lần.",
                            "cashier?view=today", [{"label": f"{name} · {a.receipt_no} và {p.receipt_no}", "value": vnd(p.amount_vnd)} for p, name, a in twins],
                            sum(p.amount_vnd for p, _, _ in twins)))
    late = [(p, n) for p, n in rows if p.method != "cash" and p.kind == "payment" and p.confirmed_at is None
            and p.received_at < timeutil.now() - timedelta(days=2)]
    if late:
        out.append(_finding("unconfirmed", "high", "Chuyển khoản, thẻ chưa xác nhận đã về quá 2 ngày", "Tải sao kê lên ở mục Đối chiếu sao kê để tìm khoản khớp.",
                            "assistant?view=statement", [{"label": f"{n} · {p.receipt_no} · {_day(p.received_at)}", "value": vnd(p.amount_vnd)} for p, n in late],
                            sum(p.amount_vnd for p, _ in late)))
    refunds = sum(p.amount_vnd for p, _ in rows if p.kind == "refund")
    taken = sum(p.amount_vnd for p, _ in rows if p.kind == "payment")
    if taken and refunds / taken > 0.05:
        out.append(_finding("refunds", "medium", f"Hoàn tiền chiếm {round(refunds / taken * 100)}% tiền thu", "Trên 5% là cao: xem lý do hoàn của từng phiếu.",
                            "cashier?view=refunds", [{"label": f"{n} · {p.receipt_no}", "value": vnd(p.amount_vnd)} for p, n in rows if p.kind == "refund"], refunds))

    closings = session.execute(select(CashClosing).where(CashClosing.branch_id.in_(ids), CashClosing.closed_at >= start, CashClosing.closed_at < end)
                               .order_by(CashClosing.closed_at)).scalars().all()
    off = [c for c in closings if c.counted_cash_vnd != c.expected_cash_vnd]
    if off:
        gap = sum(abs(c.counted_cash_vnd - c.expected_cash_vnd) for c in off)
        out.append(_finding("cash_gap", "high" if gap >= 500_000 else "medium", "Két đếm lệch với sổ", "Tiền đếm được khác số phải có khi chốt két.",
                            "cashier?view=drawer", [{"label": f"{branches[c.branch_id]} · {_day(c.closed_at)}" + (f" · {c.note}" if c.note else ""),
                                                     "value": ("thừa " if c.counted_cash_vnd > c.expected_cash_vnd else "thiếu ") + vnd(abs(c.counted_cash_vnd - c.expected_cash_vnd))}
                                                    for c in off], gap))
    zone = timeutil.zone(TZ)
    closed = {(c.branch_id, c.closed_at.astimezone(zone).date()) for c in closings}
    cash_days = {(p.branch_id, p.received_at.astimezone(zone).date()) for p, _ in rows if p.method == "cash"}
    open_days = sorted((d, b) for b, d in cash_days if d < min(until, timeutil.local_today(TZ)) and not any((b, d + timedelta(days=n)) in closed for n in (0, 1)))
    if open_days:
        out.append(_finding("unclosed", "medium", "Ngày có thu tiền mặt mà chưa chốt két", "Chốt két hằng ngày thì mới biết lệch từ ngày nào.",
                            "cashier?view=drawer", [{"label": branches[b], "value": f"{d:%d/%m}"} for d, b in open_days]))
    return out


def _money_out(session: Session, ids: list[str], start, end, month: str, first: date, today: date) -> list[dict]:
    out = []
    rows = session.execute(select(Expense, Supplier.name).outerjoin(Supplier, Supplier.id == Expense.supplier_id).where(
        Expense.branch_id.in_(ids), Expense.voided_at.is_(None), Expense.paid_at >= start, Expense.paid_at < end).order_by(Expense.paid_at)).all()

    def line(e: Expense, supplier: str | None) -> dict:
        return {"label": f"{e.voucher_no} · {_day(e.paid_at)} · {supplier or e.description}"[:120], "value": vnd(e.amount_vnd)}

    twins, seen = [], defaultdict(list)
    for e, supplier in rows:
        who = e.supplier_id or fold(e.description)
        for other in seen[(e.branch_id, e.amount_vnd, who)]:
            if e.paid_at - other.paid_at <= timedelta(days=3) and not (e.recurring_id and e.recurring_id != other.recurring_id):
                twins.append((e, supplier))
                break
        seen[(e.branch_id, e.amount_vnd, who)].append(e)
    if twins:
        out.append(_finding("double_expense", "high", "Phiếu chi có thể bị ghi hai lần", "Cùng nơi nhận, cùng số tiền trong 3 ngày.", "stock?view=expenses",
                            [line(e, s) for e, s in twins], sum(e.amount_vnd for e, _ in twins)))
    same_ref = defaultdict(list)
    for e, supplier in rows:
        if e.reference and e.supplier_id and e.category != "supplier":
            same_ref[(e.supplier_id, fold(e.reference))].append((e, supplier))
    repeated = [x for group in same_ref.values() if len(group) > 1 for x in group[1:]]
    if repeated:
        out.append(_finding("same_invoice", "high", "Một số hóa đơn dùng cho nhiều phiếu chi", "Cùng nhà cung cấp, cùng số hóa đơn hoặc số tham chiếu.",
                            "stock?view=expenses", [line(e, s) for e, s in repeated], sum(e.amount_vnd for e, _ in repeated)))
    no_paper = [(e, s) for e, s in rows if e.amount_vnd >= 2_000_000 and not e.reference and e.category not in ("salary", "tax", "bank_fee", "supplier")]
    if no_paper:
        out.append(_finding("no_reference", "medium", "Chi từ 2 triệu mà không ghi số hóa đơn", "Không có hóa đơn thì chi phí khó được trừ khi quyết toán thuế.",
                            "stock?view=expenses", [line(e, s) for e, s in no_paper], sum(e.amount_vnd for e, _ in no_paper)))
    cash = [(e, s) for e, s in rows if e.method == "cash" and e.vat_vnd and e.amount_vnd >= BIG_CASH_VND]
    if cash:
        out.append(_finding("vat_cash", "medium", "Hóa đơn từ 5 triệu có VAT nhưng trả tiền mặt", "VAT đầu vào có thể không được khấu trừ. Hỏi lại cơ quan thuế về mức đang áp dụng.",
                            "stock?view=expenses", [line(e, s) for e, s in cash], sum(e.vat_vnd for e, _ in cash)))
    other = [(e, s) for e, s in rows if e.category == "other"]
    guessed = [(e, s, g) for e, s in other if (g := guess_category(f"{e.description} {s or ''}"))]
    if guessed:
        out.append(_finding("category", "low", "Khoản ghi Khác nhưng có vẻ thuộc loại chi rõ ràng", "Xếp đúng loại thì báo cáo lãi lỗ mới đúng.", "stock?view=expenses",
                            [{**line(e, s), "value": f"{vnd(e.amount_vnd)} → {CATEGORY_LABELS[g]}?"} for e, s, g in guessed], sum(e.amount_vnd for e, _, _ in guessed)))

    this = defaultdict(int)
    for e, _ in rows:
        this[e.category] += e.amount_vnd
    before_first = first
    for _ in range(3):
        before_first = (before_first - timedelta(days=1)).replace(day=1)
    history = dict(session.execute(select(Expense.category, func.sum(Expense.amount_vnd)).where(
        Expense.branch_id.in_(ids), Expense.voided_at.is_(None), Expense.period >= f"{before_first:%Y-%m}", Expense.period < month)
        .group_by(Expense.category)).all())
    months = session.execute(select(func.count(func.distinct(Expense.period))).where(
        Expense.branch_id.in_(ids), Expense.voided_at.is_(None), Expense.period >= f"{before_first:%Y-%m}", Expense.period < month)).scalar_one()
    if months >= 2:
        jumps = [(k, v, int(history[k]) // months) for k, v in this.items() if history.get(k) and v > 1.5 * history[k] / months and v - history[k] / months > 2_000_000]
        if jumps:
            out.append(_finding("jump", "medium", "Loại chi tăng vọt so với mấy tháng trước", "Cao hơn trung bình tháng trên 50%.", "stock?view=expenses",
                                [{"label": CATEGORY_LABELS[k], "value": f"{vnd(v)}, trung bình {vnd(avg)}"} for k, v, avg in jumps], sum(v - avg for _, v, avg in jumps)))
    paid = {r for (r,) in session.execute(select(Expense.recurring_id).where(Expense.recurring_id.is_not(None), Expense.period == month, Expense.voided_at.is_(None)))}
    due = [r for r in session.execute(select(RecurringExpense).where(RecurringExpense.branch_id.in_(ids), RecurringExpense.is_active.is_(True))).scalars()
           if r.id not in paid and first.replace(day=r.day_of_month) < today]
    if due:
        out.append(_finding("recurring", "medium", "Chi phí cố định tới hạn chưa ghi", "Chưa trả, hoặc đã trả mà quên lập phiếu chi.", "stock?view=expenses",
                            [{"label": f"{r.name} · hạn {r.day_of_month}/{first.month}", "value": vnd(r.amount_vnd)} for r in due], sum(r.amount_vnd for r in due)))
    return out


def _invoices(session: Session, ctx: TenantContext, ids: list[str], first: date, last: date) -> list[dict]:
    out = []
    rows = session.execute(select(Invoice).where(Invoice.organization_id == ctx.organization_id, or_(Invoice.branch_id.in_(ids), Invoice.branch_id.is_(None)),
                                                 Invoice.status.in_(("rejected", "signed", "sent", "draft")))).scalars().all()
    old = timeutil.now() - timedelta(days=1)
    for status, severity, title, why in (("rejected", "high", "Hóa đơn bị từ chối", "Sửa theo lý do rồi gửi lại, khách chưa có hóa đơn hợp lệ."),
                                         ("waiting", "high", "Hóa đơn đã ký hơn 1 ngày chưa có mã", "Chưa tới cơ quan thuế hoặc chưa nhận được mã."),
                                         ("draft", "low", "Hóa đơn nháp chưa phát hành quá 1 ngày", "Phát hành hoặc bỏ nháp.")):
        group = [i for i in rows if (i.status in ("signed", "sent") and (i.signed_at or i.created_at) < old if status == "waiting"
                                     else i.status == status and (status == "rejected" or i.created_at < old))]
        if group:
            out.append(_finding(f"invoice_{status}", severity, title, why, "invoices", [
                {"label": f"{i.symbol or ''} {i.number or 'chưa có số'} · {i.buyer_company or i.buyer_name or 'Khách lẻ'}".strip()
                 + (f" · {i.gateway_message}" if status == "rejected" and i.gateway_message else "")[:80], "value": vnd(i.total_vnd)} for i in group],
                sum(i.total_vnd for i in group)))
    return out


def _sync(session: Session, ctx: TenantContext) -> list[dict]:
    rows = session.execute(select(SyncItem).where(SyncItem.organization_id == ctx.organization_id, SyncItem.status.in_(("failed", "blocked")))
                           .order_by(SyncItem.created_at)).scalars().all()
    return [_finding("sync", "medium", "Chứng từ chưa sang được phần mềm kế toán", "Mở từng dòng để xem lỗi.", "accounting",
                     [{"label": i.source_ref, "value": (i.last_error or i.status)[:80]} for i in rows])] if rows else []


def _tax(session: Session, ctx: TenantContext, month: str, last: date, today: date, *, unbilled: bool) -> list[dict]:
    out = []
    try:
        figures = tax.vat(session, permissions.require(session, ctx, "tax.view"), month)
    except DomainError:
        return []
    if unbilled and figures["unbilled_vnd"]:
        out.append(_finding("unbilled", "high", "Dịch vụ đã làm chưa lập hóa đơn", "Lập hóa đơn từng khách hoặc hóa đơn tổng cuối ngày.", "invoices", [], figures["unbilled_vnd"], count=1))
    if last < today:
        quarter = f"{last.year}-Q{(last.month - 1) // 3 + 1}"
        done = session.execute(select(TaxPeriod.status).where(TaxPeriod.organization_id == ctx.organization_id, TaxPeriod.period.in_((month, quarter)))).scalars().all()
        if not any(s in ("checked", "approved") for s in done):
            due = (last + timedelta(days=1)).replace(day=20)
            out.append(_finding("tax_period", "high" if today > due - timedelta(days=5) else "medium", "Số liệu thuế của tháng chưa kiểm tra xong",
                                f"Kê khai VAT theo tháng: hạn {due:%d/%m/%Y}. Kê khai theo quý: hạn cuối tháng đầu của quý sau.", "accounting?view=tax",
                                [{"label": "VAT đầu ra", "value": vnd(figures["output_vat_vnd"])}, {"label": "VAT đầu vào được khấu trừ", "value": vnd(figures["deductible_input_vat_vnd"])},
                                 {"label": "VAT phải nộp", "value": vnd(figures["vat_payable_vnd"])}], figures["vat_payable_vnd"], count=1))
    return out


def _debts(session: Session, ctx: TenantContext, branches: dict) -> list[dict]:
    rows, seen = [], set()
    for bid in branches:
        for r in finance.debts(session, ctx, bid)["owing"]:
            if r["overdue_vnd"] > 0 and r["customer_id"] not in seen:
                seen.add(r["customer_id"])
                rows.append(r)
    rows.sort(key=lambda r: -r["overdue_vnd"])
    return [_finding("overdue", "medium", "Khách trễ hạn trả góp", "Nhắc khách hoặc đổi lịch trả trong kế hoạch.", "cashier?view=debts",
                     [{"label": r["full_name"], "value": vnd(r["overdue_vnd"])} for r in rows], sum(r["overdue_vnd"] for r in rows))] if rows else []


class _Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(description="Hai hoặc ba câu tiếng Việt: việc nào nên làm trước và vì sao")


def _comment(session: Session, ctx: TenantContext, found: list[dict]) -> str | None:
    llm = ai_config.llm_for(session, ctx.organization_id, "accounting")
    if llm is None:
        return None
    facts = json.dumps([{"viec": f["title"], "vi_sao": f["why"], "so_luong": f["count"], "tong_tien": vnd(f["amount_vnd"]), "muc": f["severity"]} for f in found],
                       ensure_ascii=False)  # titles and totals only: no names, no vouchers
    try:
        text = llm.generate_structured("Bạn giúp kế toán của phòng khám tại Việt Nam xếp thứ tự việc cần xử lý từ danh sách kiểm tra sổ. Chỉ dùng số có trong "
                                       "dữ liệu, không kết luận ai làm sai, không tư vấn né thuế.", facts, _Comment).comment
    except Exception as exc:  # noqa: BLE001 - the findings are the answer
        logger.warning("accounting comment failed: %s", type(exc).__name__)
        return None
    return ai_config.grounded(text, facts)


# --------------------------------------------------------------------------- the category of a cost

_CATEGORY_WORDS: tuple[tuple[str, str], ...] = (
    ("salary", r"\b(luong|thuong tet|tam ung luong|phu cap|bao hiem xa hoi|bhxh)\b"),
    ("rent", r"\b(thue (nha|mat bang|van phong|phong)|tien nha|mat bang)\b"),
    ("bank_fee", r"\b(phi (ngan hang|chuyen (tien|khoan)|quet the|pos|thuong nien)|phi the)\b"),
    ("tax", r"\b(nop thue|thue (gtgt|tndn|tncn|mon bai|khoan)|le phi|mon bai)\b"),
    ("marketing", r"\b(quang cao|facebook|tiktok|google ads|chay ads|\bads\b|to roi|bang ron|banner|marketing|kol|chup hinh|quay phim|in an)\b"),
    ("utilities", r"\b(tien (dien|nuoc|mang|rac)|dien luc|cap nuoc|internet|wifi|vnpt|viettel|fpt telecom|cuoc (dien thoai|di dong)|nuoc (binh|uong))\b"),
    ("maintenance", r"\b(sua (chua|may|dien|nuoc|ong|cua)|bao tri|bao duong|thay (bong|linh kien)|ve sinh may)\b"),
    ("equipment", r"\b(mua may|ghe nha khoa|may (lanh|tinh|in|chup|laser|scan)|thiet bi|ban ghe|tu lanh|noi hap)\b"),
    ("supplies", r"\b(van phong pham|khan|giay (in|ve sinh|a4)|gang tay|khau trang|nuoc (rua|lau)|tinh dau|bong bang|con y te|vat tu|do dung|ly giay)\b"),
)


def guess_category(text: str) -> str | None:
    q = fold(text or "")
    return next((key for key, pattern in _CATEGORY_WORDS if re.search(pattern, q)), None)


class _Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(description="Một trong các mã loại chi, hoặc 'none' nếu không rõ")


def suggest_category(session: Session, ctx: TenantContext, text: str) -> dict:
    """Rules first; the model only for what they do not know. Suggested, never filled in by itself."""
    ctx = permissions.require(session, ctx, "expenses.add")
    text = " ".join((text or "").split())[:500]
    found, used_ai = guess_category(text), False
    if found is None and len(text) >= 5 and permissions.has(session, ctx, "ai.accounting"):
        llm = ai_config.llm_for(session, ctx.organization_id, "accounting")
        if llm is not None:
            listing = "\n".join(f"{k}: {v}" for k, v in CATEGORY_LABELS.items() if k not in ("supplier", "salary"))
            try:
                pick = llm.generate_structured("Chọn loại chi phí hợp nhất với nội dung phiếu chi.\n" + listing, ai_config.scrub(text), _Pick).category
            except Exception as exc:  # noqa: BLE001
                logger.warning("category failed: %s", type(exc).__name__)
            else:
                found = pick if pick in EXPENSE_CATEGORIES and pick not in ("supplier", "salary", "other") else None
                used_ai = found is not None
    return {"category": found, "label": CATEGORY_LABELS.get(found), "used_ai": used_ai}


# --------------------------------------------------------------------------- a supplier's e-invoice (XML)


def _size(content: bytes) -> None:
    if not content:
        raise InvalidRequest("The file is empty", code="file_empty")
    if len(content) > MAX_FILE:
        raise InvalidRequest("The file is larger than 5 MB", code="file_too_large")


def _parse_xml(content: bytes) -> ElementTree.Element:
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", content, re.I) or b"\x00" in content:  # no entity expansion, no UTF-16 tricks
        raise InvalidRequest("Not an e-invoice XML file", code="einvoice_file")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise InvalidRequest("Not an e-invoice XML file", code="einvoice_file") from exc
    for el in root.iter():
        el.tag = el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
    return root


def _amount(text: str | None) -> int:
    try:
        return round(float((text or "0").strip() or 0))
    except ValueError:
        return 0


def read_einvoice(session: Session, ctx: TenantContext, content: bytes) -> dict:
    """An invoice received from a supplier (Decree 123/2020 layout: DLHDon) into the fields of an expense, with what does
    not add up. The signature is not checked here: look the invoice up on hoadondientu.gdt.gov.vn."""
    ctx = permissions.require(session, ctx, "ai.accounting")
    ctx = permissions.require(session, ctx, "expenses.view")
    _size(content)
    root = _parse_xml(content)
    data = root if root.tag == "DLHDon" else root.find(".//DLHDon")
    if data is None:
        raise InvalidRequest("Not an e-invoice XML file", code="einvoice_file")

    def text(path: str) -> str | None:
        value = data.findtext(path)
        return " ".join(value.split()) if value and value.strip() else None

    symbol, number = (text("TTChung/KHMSHDon") or "") + (text("TTChung/KHHDon") or ""), text("TTChung/SHDon")
    try:
        day = date.fromisoformat((text("TTChung/NLap") or "")[:10])
    except ValueError:
        day = None
    seller, tax_code = text("NDHDon/NBan/Ten"), text("NDHDon/NBan/MST")
    buyer_code = text("NDHDon/NMua/MST")
    net, vat, total = (_amount(text(f"NDHDon/TToan/{k}")) for k in ("TgTCThue", "TgTThue", "TgTTTBSo"))
    lines = [{"name": " ".join((h.findtext("THHDVu") or "").split())[:200], "amount_vnd": _amount(h.findtext("ThTien"))}
             for h in data.iterfind("NDHDon/DSHHDVu/HHDVu")][:50]
    if not number or not seller or total <= 0:
        raise InvalidRequest("The invoice has no number, seller or total", code="einvoice_incomplete")

    reference = f"{symbol} {number}".strip()
    supplier = session.execute(select(Supplier).where(Supplier.organization_id == ctx.organization_id, Supplier.tax_code == tax_code)
                               .limit(1)).scalar_one_or_none() if tax_code else None
    problems = []
    ours = {c.tax_code for c in session.execute(select(Company).where(Company.organization_id == ctx.organization_id)).scalars() if c.tax_code}
    if not buyer_code:
        problems.append("Hóa đơn không ghi mã số thuế người mua: khó tính vào chi phí được trừ.")
    elif ours and buyer_code not in ours:
        problems.append(f"Mã số thuế người mua ({buyer_code}) không phải của công ty.")
    if net and abs(net + vat - total) > 10:
        problems.append(f"Tiền hàng {vnd(net)} cộng thuế {vnd(vat)} không bằng tổng {vnd(total)}.")
    if day and day > timeutil.local_today(TZ):
        problems.append("Ngày lập hóa đơn ở tương lai.")
    if supplier is not None:
        plain = fold(number).lstrip("0")
        used = [e.voucher_no for e in session.execute(select(Expense).where(Expense.organization_id == ctx.organization_id, Expense.supplier_id == supplier.id,
                                                                           Expense.voided_at.is_(None), Expense.reference.is_not(None))).scalars()
                if fold(e.reference).split()[-1].lstrip("0") == plain]
        used += [g.receipt_no for g in session.execute(select(GoodsReceipt).where(GoodsReceipt.organization_id == ctx.organization_id, GoodsReceipt.supplier_id == supplier.id,
                                                                                 GoodsReceipt.voided_at.is_(None), GoodsReceipt.invoice_no.is_not(None))).scalars()
                 if fold(g.invoice_no).split()[-1].lstrip("0") == plain]
        if used:
            problems.append(f"Hóa đơn này đã được ghi ở {', '.join(used[:3])}.")
    what = "; ".join(x["name"] for x in lines[:3] if x["name"]) or "Hàng hóa, dịch vụ"
    return {
        "seller": seller, "seller_tax_code": tax_code, "supplier_id": supplier.id if supplier else None, "reference": reference[:100], "day": day,
        "net_vnd": net, "vat_vnd": vat, "total_vnd": total, "lines": lines, "problems": problems,
        "description": f"{what} ({seller})"[:300], "category": guess_category(f"{what} {seller}"),
        "category_label": CATEGORY_LABELS.get(guess_category(f"{what} {seller}")),
        "adjusts": bool(text("TTChung/TTHDLQuan/TCHDon")),
    }


# --------------------------------------------------------------------------- a bank statement


def _xlsx_rows(content: bytes) -> list[list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            names = z.namelist()
            sheet = next((n for n in sorted(names) if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), None)
            parts = [n for n in (sheet, "xl/sharedStrings.xml") if n in names]
            if sheet is None or sum(z.getinfo(n).file_size for n in parts) > MAX_XML:
                raise InvalidRequest("Cannot read this Excel file", code="statement_file")
            shared = ["".join(t.text or "" for t in si.iter("t")) for si in _parse_xml(z.read("xl/sharedStrings.xml")).iter("si")] if "xl/sharedStrings.xml" in names else []
            root = _parse_xml(z.read(sheet))
    except (zipfile.BadZipFile, RuntimeError, KeyError) as exc:
        raise InvalidRequest("Cannot read this Excel file", code="statement_file") from exc
    rows = []
    for r in root.iter("row"):
        cells: dict[int, str] = {}
        for c in r.iter("c"):
            letters = re.match(r"[A-Z]+", c.get("r") or "")
            index = 0
            for ch in letters[0] if letters else "":
                index = index * 26 + ord(ch) - 64
            value = c.findtext("v") or "".join(t.text or "" for t in c.iter("t"))
            if c.get("t") == "s" and value.isdigit() and int(value) < len(shared):
                value = shared[int(value)]
            if index <= 60:
                cells[(index or len(cells) + 1) - 1] = value.strip()
        rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
        if len(rows) > MAX_ROWS:
            raise InvalidRequest("Too many rows", code="statement_long")
    return rows


def _csv_rows(content: bytes) -> list[list[str]]:
    for encoding in ("utf-8-sig", "utf-16" if content[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1258"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise InvalidRequest("Cannot read this file", code="statement_file")
    lines = text.splitlines()
    if len(lines) > MAX_ROWS:
        raise InvalidRequest("Too many rows", code="statement_long")
    delimiter = max(",;\t", key=lambda d: sum(line.count(d) for line in lines[:30]))
    return [[c.strip() for c in row] for row in csv.reader(lines, delimiter=delimiter)]


def _money(text: str) -> int | None:
    """"1.250.000", "1,250,000.00", "+1250000 VND", "1.25E+6" -> 1250000."""
    raw = re.sub(r"[^\d.,\-Ee+]", "", text or "")
    if not re.search(r"\d", raw):
        return None
    if re.fullmatch(r"-?\d+(\.\d+)?[Ee][+]?\d+", raw):
        return round(float(raw))
    raw = raw.replace("+", "").replace("E", "").replace("e", "")
    raw = re.sub(r"[.,]\d{1,2}$", "", raw)
    try:
        return int(re.sub(r"[.,]", "", raw))
    except ValueError:
        return None


def _date(text: str) -> date | None:
    text = (text or "").strip()
    m = re.search(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})\b", text)
    try:
        if m:
            return date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1]))
        if re.match(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text[:10])
        if re.fullmatch(r"\d{5}(\.\d+)?", text):  # an Excel day number
            return date(1899, 12, 30) + timedelta(days=int(float(text)))
    except ValueError:
        return None
    return None


COLUMNS = {
    "day": r"^(ngay|date|transaction date|tran date|thoi gian)", "credit": r"(ghi co|phat sinh co|so tien co|credit|tien vao|\bco\b|money in)",
    "text": r"(noi dung|dien giai|mo ta|description|chi tiet|detail|remark)", "amount": r"(so tien|amount|gia tri)",
}


def _credits(rows: list[list[str]]) -> list[dict]:
    """Money that came in. The header is the first row naming a day, a text and an amount."""
    for i, row in enumerate(rows[:40]):
        found: dict[str, int] = {}
        for index, cell in enumerate(row):
            q = fold(cell).strip()
            for key, pattern in COLUMNS.items():
                if key not in found and len(q) <= 60 and re.search(pattern, q):
                    found[key] = index
                    break
        if "day" in found and "text" in found and ("credit" in found or "amount" in found):
            break
    else:
        raise InvalidRequest("No header with day, description and amount", code="statement_columns")
    column = found.get("credit", found.get("amount"))
    out = []
    for row in rows[i + 1:]:
        def cell(index: int, row=row) -> str:
            return row[index] if index < len(row) else ""

        day, amount = _date(cell(found["day"])), _money(cell(column))
        if day and amount and amount > 0:
            out.append({"day": day, "amount_vnd": amount, "text": cell(found["text"])[:300]})
    if not out:
        raise InvalidRequest("No money coming in was found in the file", code="statement_empty")
    return out


def match_statement(session: Session, ctx: TenantContext, content: bytes, name: str) -> dict:
    """Which waiting transfers the statement shows. ``sure``: the receipt number is in the text, or the customer's name and
    the only such amount; ``likely``: the only such amount around that day; ``choose``: several. Nothing is confirmed here."""
    ctx = permissions.require(session, ctx, "ai.accounting")
    ctx = permissions.require(session, ctx, "payments.confirm")
    _size(content)
    rows = _credits(_xlsx_rows(content) if name.lower().endswith(".xlsx") or content[:2] == b"PK" else _csv_rows(content))
    first, last = min(r["day"] for r in rows), max(r["day"] for r in rows)
    zone = timeutil.zone(TZ)
    waiting = [{"payment": p, "name": n, "day": p.received_at.astimezone(zone).date()} for p, n in session.execute(
        select(Payment, Customer.full_name).join(Customer, Customer.id == Payment.customer_id).where(
            Payment.organization_id == ctx.organization_id, ctx.only(Payment.branch_id), Payment.method != "cash", Payment.kind == "payment",
            Payment.confirmed_at.is_(None), Payment.voided_at.is_(None)).order_by(Payment.received_at)).all()]
    left = {w["payment"].id: w for w in waiting}

    def view(w: dict) -> dict:
        p = w["payment"]
        return {"payment_id": p.id, "receipt_no": p.receipt_no, "customer_name": w["name"], "amount_vnd": p.amount_vnd, "day": w["day"], "method": p.method}

    def near(r: dict) -> list[dict]:
        return [w for w in left.values() if w["payment"].amount_vnd == r["amount_vnd"] and -1 <= (r["day"] - w["day"]).days <= 5]

    def named(r: dict, w: dict) -> bool:
        said = f" {fold(r['text'])} "
        words = fold(w["name"]).split()
        return " ".join(words) in said or (len(words) >= 2 and f" {' '.join(words[-2:])} " in said)

    def plain(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", fold(text))

    out: list[dict | None] = [None] * len(rows)
    # Strongest evidence first over the whole statement, so that a weak match never takes the payment of a strong one.
    for level in ("receipt", "name", "amount"):
        for i, r in enumerate(rows):
            if out[i] is not None:
                continue
            options = near(r)
            if level == "receipt":
                hits = [w for w in left.values() if w["payment"].amount_vnd == r["amount_vnd"] and plain(w["payment"].receipt_no) in plain(r["text"])]
                state = "sure"
            elif level == "name":
                hits, state = [w for w in options if named(r, w)], "sure"
            else:
                hits, state = options, "likely"
            rivals = sum(1 for j, other in enumerate(rows) if out[j] is None and other["amount_vnd"] == r["amount_vnd"]) if level == "amount" else 1
            if len(hits) == 1 and rivals == 1:
                out[i] = {**r, "state": state, "matches": [view(hits[0])]}
                left.pop(hits[0]["payment"].id)
    for i, r in enumerate(rows):
        if out[i] is None:
            options = near(r)
            out[i] = {**r, "state": "choose" if options else "unknown", "matches": [view(w) for w in options[:5]]}
    missing = [view(w) for w in left.values() if first <= w["day"] <= last - timedelta(days=1)]
    order = {"sure": 0, "likely": 1, "choose": 2, "unknown": 3}
    return {"start_day": first, "end_day": last, "rows": sorted(out, key=lambda r: (order[r["state"]], r["day"])),
            "counts": {s: sum(r["state"] == s for r in out) for s in order}, "total_in_vnd": sum(r["amount_vnd"] for r in rows),
            "missing": missing, "waiting": len(waiting)}


def confirm_matches(session: Session, ctx: TenantContext, payment_ids: list[str]) -> dict:
    """The accountant ticked these and pressed Confirm: the same check and record as confirming one by one."""
    permissions.require(session, ctx, "payments.confirm")
    done = 0
    for pid in dict.fromkeys(payment_ids):
        done += finance.confirm_payment(session, ctx, pid).confirmed_at is not None
    return {"confirmed": done}
