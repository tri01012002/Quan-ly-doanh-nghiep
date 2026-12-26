"""CSV files of the dashboard: same figures, scope and rights as the screen."""

from __future__ import annotations

import csv
import io

from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models.hr import DEPARTMENT_LABELS
from spa.services import dashboard, permissions
from spa.services.customers import SOURCE_LABELS
from spa.tenancy import TenantContext

SPLIT = (("new_customers", "Khách mới"), ("converted", "Đã chuyển đổi"), ("conversion_rate_pct", "Tỷ lệ chuyển đổi (%)"),
         ("bookings", "Lịch hẹn"), ("showed_up", "Khách đến"), ("no_show", "Khách không đến"), ("show_up_rate_pct", "Tỷ lệ đến (%)"),
         ("services", "Lượt dịch vụ"), ("revenue_vnd", "Doanh thu (đ)"))
SALES = (("assigned", "Khách được giao"), ("contacted", "Đã gọi, nhắn"), ("reached", "Nói chuyện được"),
         ("contact_rate_pct", "Tỷ lệ liên hệ thành công (%)"), ("calls", "Cuộc gọi"),
         ("calls_answered", "Có người nghe"), ("answer_rate_pct", "Tỷ lệ nghe máy (%)"), ("calls_noted", "Cuộc gọi tự ghi"),
         ("booked", "Đặt lịch"), ("booking_rate_pct", "Tỷ lệ đặt lịch (%)"), ("showed_up", "Khách đến"),
         ("show_up_rate_pct", "Tỷ lệ đến (%)"), ("converted", "Chuyển đổi"), ("conversion_rate_pct", "Tỷ lệ chuyển đổi (%)"),
         ("revenue_vnd", "Doanh thu (đ)"))


def _safe(value) -> str:
    """No cell starts a formula when the file is opened in Excel."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "@") or (text[:1] == "-" and not text[1:].replace(".", "").isdigit()) else text


def _source(key) -> str:
    return SOURCE_LABELS.get(key, key or "")


def _department(key) -> str:
    return DEPARTMENT_LABELS.get(key, "Chưa gắn phòng ban")


def dashboard_csv(session: Session, ctx: TenantContext, view: str, filters: dict) -> tuple[str, int, str]:
    """(text, number of rows, what it is). ``view``: overview, telesales or detail:<metric>."""
    ctx = permissions.require(session, ctx, "dashboard.export")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    count = 0

    def table(title: str, name: str, rows: list[dict], label, columns) -> None:
        nonlocal count
        writer.writerow([])
        writer.writerow([title])
        writer.writerow([name, *(c[1] for c in columns)])
        for r in rows:
            writer.writerow([_safe(label(r)), *("" if r[c[0]] is None else r[c[0]] for c in columns)])
            count += 1

    writer.writerow(["Từ ngày", f"{filters['start_day']:%d/%m/%Y}", "Đến ngày", f"{filters['end_day']:%d/%m/%Y}"])
    if view == "overview":
        data = dashboard.overview(session, ctx, **filters)
        name = "Báo cáo điều hành"
        writer.writerow(["Phạm vi", ", ".join(b["name"] for b in data["branches"])])
        writer.writerow([])
        writer.writerow(["Chỉ số", "Giá trị", "Cách tính"])
        for key, (label, unit, formula, _origin) in dashboard.METRICS.items():
            value = data["metrics"][key]
            writer.writerow([label + (" (%)" if unit == "pct" else " (đ)" if unit == "vnd" else ""), "" if value is None else value, formula])
            count += 1
        table("Theo cơ sở", "Cơ sở", data["by_branch"], lambda r: r["name"], SPLIT)
        table("Theo phòng ban", "Phòng ban", data["by_department"], lambda r: _department(r["department"]), SPLIT)
        table("Theo nhân viên", "Nhân viên", data["by_employee"], lambda r: r["full_name"], SPLIT)
        table("Theo nguồn khách", "Nguồn", data["by_source"], lambda r: _source(r["source"]), SPLIT)
        table("Theo dịch vụ", "Dịch vụ", data["by_service"], lambda r: r["name"],
              (("services", "Lượt"), ("customers", "Khách"), ("revenue_vnd", "Doanh thu (đ)")))
        table("Tư vấn", "Người lập báo giá", data["consulting"], lambda r: r["full_name"],
              (("quotes", "Báo giá"), ("accepted", "Đã chốt"), ("win_rate_pct", "Tỷ lệ chốt (%)"), ("value_vnd", "Giá trị (đ)"),
               ("accepted_vnd", "Giá trị đã chốt (đ)")))
    elif view == "telesales":
        data = dashboard.telesales(session, ctx, **filters)
        name = "Hiệu quả telesales"
        table("Theo nhân viên", "Nhân viên", data["people"], lambda r: r["full_name"], SALES)
        table("Theo nhóm", "Phòng ban", data["departments"], lambda r: _department(r["department"]), SALES)
        table("Theo cơ sở", "Cơ sở", data["branches"], lambda r: r["name"], SALES)
        table("Theo nguồn", "Nguồn", data["sources"], lambda r: _source(r["source"]), SALES)
    elif view.startswith("detail:"):
        data = dashboard.detail(session, ctx, view.removeprefix("detail:"), **filters)
        name = f"Chi tiết {data['label'].lower()}"
        writer.writerow([data["label"], "" if data["value"] is None else data["value"], data["formula"]])
        writer.writerow([])
        writer.writerow(["Khách hàng", "Thời điểm", "Nội dung", "Số tiền (đ)", "Tính vào tử số"])
        zone = timeutil.zone("Asia/Ho_Chi_Minh")
        for r in data["rows"]:
            writer.writerow([_safe(r["customer_name"]), r["at"].astimezone(zone).strftime("%d/%m/%Y %H:%M") if r["at"] else "",
                             _safe(r["text"]), "" if r["amount_vnd"] is None else r["amount_vnd"], "x" if r["counted"] else ""])
            count += 1
    else:
        raise InvalidRequest("Unknown report", code="export_view")
    return "\ufeff" + buffer.getvalue(), count, name
