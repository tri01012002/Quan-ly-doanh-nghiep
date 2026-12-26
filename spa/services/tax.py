"""Tax figures for a company (công ty), for the accountant to check and declare: VAT of a month or quarter
from the invoices issued (tờ khai 01/GTGT, phương pháp khấu trừ) and an estimate of company income tax.

These are working figures, not a filing. VAT is declared per tax code, so the page covers every branch.
- Output VAT: the issued invoices of the period by rate; adjustments count in the period they are issued;
  a replaced invoice counts through its replacement only.
- Input VAT: what supplier invoices showed (goods receipts and expenses with their VAT filled in).
- A clinic sells both services not subject to VAT (medical care) and taxable ones (beauty): input VAT used
  for both is deductible only in proportion to taxable revenue (phân bổ theo tỷ lệ doanh thu chịu thuế).
- Company income tax: profit from the profit page × the rate in the invoice settings (an estimate: the
  deductible expenses on the return follow their own rules).
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Forbidden, InvalidRequest
from spa.models import Branch, Expense, GoodsReceipt, Invoice, InvoiceLine
from spa.services import invoices, permissions, profit
from spa.tenancy import TenantContext

VIEWERS = ("owner", "manager", "accountant")
COUNTED = ("signed", "sent", "coded", "replaced")


def parse_period(period: str) -> tuple[date, date, str]:
    m = re.match(r"^(\d{4})-(\d{2})$", period or "")
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if not 1 <= month <= 12:
            raise InvalidRequest("Period must look like 2027-01 or 2027-Q1", code="invalid_period")
        first = date(year, month, 1)
        return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1), f"Tháng {month:02d}/{year}"
    m = re.match(r"^(\d{4})-Q([1-4])$", period or "")
    if m:
        year, quarter = int(m.group(1)), int(m.group(2))
        first = date(year, quarter * 3 - 2, 1)
        last = (date(year, quarter * 3, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return first, last, f"Quý {quarter}/{year}"
    raise InvalidRequest("Period must look like 2027-01 or 2027-Q1", code="invalid_period")


def _branches(session: Session, ctx: TenantContext) -> list[Branch]:
    ctx = permissions.require(session, ctx, "tax.view")
    if ctx.branch_ids is not None:
        raise Forbidden("Tax figures cover the whole company", code="tax_whole_company_only")
    return session.execute(select(Branch).where(Branch.organization_id == ctx.organization_id)).scalars().all()


def vat(session: Session, ctx: TenantContext, period: str) -> dict:
    branches = _branches(session, ctx)
    first, last, label = parse_period(period)
    setting = invoices._settings(session, ctx.organization_id)

    # Output: lines of the invoices issued in the period. A replaced invoice is out if its replacement is
    # issued in the same period; across periods the replacement counts its full amount and the original its
    # own period (the accountant reconciles the difference on the return of the replacement's period).
    rows = session.execute(select(Invoice, InvoiceLine).join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id).where(
        Invoice.organization_id == ctx.organization_id, Invoice.status.in_(COUNTED),
        Invoice.issue_day >= first, Invoice.issue_day <= last)).all()
    replaced_here = {i.related_invoice_id for i, _ in rows if i.kind == "replacement"}
    by_rate: dict[str, dict] = defaultdict(lambda: {"net_vnd": 0, "tax_vnd": 0})
    invoice_ids, test_ids = set(), set()
    for inv, line in rows:
        if inv.status == "replaced" and inv.id in replaced_here:
            continue
        by_rate[line.vat_rate]["net_vnd"] += line.net_vnd
        by_rate[line.vat_rate]["tax_vnd"] += line.tax_vnd
        invoice_ids.add(inv.id)
        if inv.is_test:
            test_ids.add(inv.id)
    # The replaced originals of this period whose replacement is also here have been skipped above; a
    # replacement whose original was issued in an earlier period is counted, so take the original out.
    earlier = session.execute(select(Invoice).where(Invoice.id.in_(replaced_here),
                                                    Invoice.issue_day < first)).scalars().all()
    for original in earlier:
        for line in invoices._lines(session, original.id):
            by_rate[line.vat_rate]["net_vnd"] -= line.net_vnd
            by_rate[line.vat_rate]["tax_vnd"] -= line.tax_vnd

    taxable = sum(v["net_vnd"] for k, v in by_rate.items() if k.isdigit())
    exempt = sum(v["net_vnd"] for k, v in by_rate.items() if not k.isdigit())
    output_vat = sum(v["tax_vnd"] for v in by_rate.values())

    # Input VAT of the period: receipts and costs dated in it.
    start, _ = timeutil.day_bounds(first, "Asia/Ho_Chi_Minh")
    _, end = timeutil.day_bounds(last, "Asia/Ho_Chi_Minh")
    branch_ids = [b.id for b in branches]
    input_goods = session.execute(select(func.coalesce(func.sum(GoodsReceipt.vat_vnd), 0)).where(
        GoodsReceipt.branch_id.in_(branch_ids), GoodsReceipt.voided_at.is_(None),
        GoodsReceipt.received_at >= start, GoodsReceipt.received_at < end)).scalar_one()
    input_costs = session.execute(select(func.coalesce(func.sum(Expense.vat_vnd), 0)).where(
        Expense.branch_id.in_(branch_ids), Expense.voided_at.is_(None), Expense.category != "supplier",
        Expense.paid_at >= start, Expense.paid_at < end)).scalar_one()
    input_vat = int(input_goods) + int(input_costs)
    revenue = taxable + exempt
    share = taxable / revenue if revenue else 0
    deductible = round(input_vat * share)

    # Work done in the period with no invoice yet (should be zero once the daily summary is made).
    unbilled = 0
    if setting is not None:
        for b in branches:
            s, _ = timeutil.day_bounds(first, b.timezone)
            _, e = timeutil.day_bounds(last, b.timezone)
            unbilled += sum(r["amount_vnd"] for r in invoices._work(session, b, setting, start=s, end=e))

    payable = output_vat - deductible
    notes = []
    if test_ids:
        notes.append(f"{len(test_ids)} hóa đơn thử (chứng thư thử hoặc mã giả lập) đang được tính: bỏ ra trước khi kê khai.")
    if unbilled:
        notes.append("Còn dịch vụ đã làm chưa lập hóa đơn trong kỳ: lập hóa đơn tổng cuối ngày còn thiếu.")
    if exempt and taxable and input_vat:
        notes.append("Có cả doanh thu không chịu thuế và chịu thuế: thuế đầu vào dùng chung chỉ được khấu trừ theo tỷ lệ "
                     "doanh thu chịu thuế. Hàng chỉ dùng cho dịch vụ chịu thuế được khấu trừ toàn bộ: kế toán điều chỉnh.")
    return {
        "period": period, "label": label, "start_day": first, "end_day": last,
        "by_rate": [{"rate": k, **v} for k, v in sorted(by_rate.items(), key=lambda kv: kv[0])],
        "invoices": len(invoice_ids), "taxable_revenue_vnd": taxable, "exempt_revenue_vnd": exempt,
        "output_vat_vnd": output_vat, "input_vat_vnd": input_vat, "input_goods_vat_vnd": int(input_goods),
        "input_costs_vat_vnd": int(input_costs), "taxable_share_pct": round(share * 100, 1) if revenue else None,
        "deductible_input_vat_vnd": deductible, "vat_payable_vnd": max(payable, 0),
        "vat_carried_forward_vnd": max(-payable, 0), "unbilled_vnd": unbilled, "notes": notes,
    }


def income_tax(session: Session, ctx: TenantContext, year: int) -> dict:
    """Estimate per quarter of the year so far (tạm nộp quý) from the profit page's net profit."""
    branches = _branches(session, ctx)
    setting = invoices._settings(session, ctx.organization_id)
    rate = setting.cit_rate if setting else 20
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    quarters = []
    for q in range(1, 5):
        first = date(year, q * 3 - 2, 1)
        if first > today:
            break
        last = min((date(year, q * 3, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1), today)
        revenue = net = 0
        for b in branches:
            f = profit._figures(session, b, first, last)
            revenue += f["revenue_vnd"]
            net += f["net_profit_vnd"]
        quarters.append({"quarter": q, "start_day": first, "end_day": last, "partial": last < (
            date(year, q * 3, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1),
            "revenue_vnd": revenue, "profit_vnd": net, "tax_vnd": max(round(net * rate / 100), 0)})
    profit_total = sum(q["profit_vnd"] for q in quarters)
    return {"year": year, "rate_pct": rate, "quarters": quarters, "profit_vnd": profit_total,
            "tax_vnd": max(round(profit_total * rate / 100), 0),
            "notes": ["Ước tính từ lãi ròng của trang Lãi lỗ, chưa phải số quyết toán: chi phí được trừ, lỗ năm trước "
                      "chuyển sang và ưu đãi thuế do kế toán xác định.",
                      "Thuế suất lấy từ Cấu hình → Hóa đơn & thuế; doanh nghiệp nhỏ có thể được thuế suất thấp hơn 20%, "
                      "kế toán kiểm tra theo luật thuế thu nhập doanh nghiệp hiện hành."]}
