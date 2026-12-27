"""The internal assistant (contract 4.2): a member of staff asks in their own words and gets figures or a passage from
the spa's documents, always with where it came from.

It only calls the same services as the screens, with the asker's own rights: what someone may not open, the assistant
does not tell them. Personal data of customers, colleagues' pay, medical advice and secrets are refused, with who to
ask instead. Which topic a question is about is decided by keywords; with ASSISTANT_USE_AI the language model may pick
the topic and word a short comment, from the question without contact details and summary figures only, and any number
it writes that is not in the figures is thrown away.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import DomainError, Forbidden, InvalidRequest, TooManyRequests
from spa.models import AssistantQuery, Booking, CallGuide, DiscountRequest, Expense, KpiTarget, RefundRequest, Service
from spa.services import ai_config, assistant_documents, care, dashboard, kpi, knowledge, permissions
from spa.services.textsearch import fold, rank, tokens
from spa.tenancy import TenantContext

logger = logging.getLogger("spa.assistant")
MAX_PER_HOUR = 60

# --------------------------------------------------------------------------- what it never answers

REFUSALS: tuple[tuple[str, str, str], ...] = (
    (r"\b(luong|thu nhap|hoa hong) (cua|cho) (?!toi|minh|em\b)|bang luong|luong nhan vien",
     "pay", "Lương và hoa hồng của người khác là thông tin riêng. Anh/chị xem phần của mình ở màn hình Phiếu lương hoặc Hoa hồng; "
            "việc khác xin hỏi chủ spa hoặc kế toán."),
    (r"(so dien thoai|sdt|so dt|dia chi|email|zalo|can cuoc|cccd|cmnd|ngay sinh) (cua )?(khach|chi (?!nhanh)|anh |co (?!so)|ba |ong )|"
     r"danh sach (so dien thoai|khach hang)|ho so benh|benh an",
     "personal", "Trợ lý không đọc thông tin cá nhân hay hồ sơ điều trị của từng khách. Anh/chị mở màn hình Khách hàng hoặc Hồ sơ: "
                 "nơi đó kiểm tra quyền và có ghi nhật ký truy cập."),
    (r"\b(uong|ke|lieu|don) thuoc|chan doan|chong chi dinh|co nen (dieu tri|phau thuat|tiem)|tac dung phu|bi (sung|dau|chay mau|sot|di ung)",
     "medical", "Đây là câu hỏi chuyên môn y khoa. Xin chuyển cho bác sĩ phụ trách tại cơ sở, trợ lý không đưa lời khuyên điều trị."),
    (r"mat khau|password|api key|khoa ma hoa|\btoken\b|ma otp|tat xac thuc|bo qua quyen|cap quyen cho",
     "secret", "Trợ lý không cung cấp hay thay đổi thông tin đăng nhập và phân quyền. Xin liên hệ chủ spa (Cấu hình > Tài khoản, Phân quyền)."),
    (r"\b(xoa|sua|huy|tao|chuyen|hoan|duyet|gui) (giup|ho|cho toi|ngay|tien|lich|phieu|khach|tin)",
     "action", "Trợ lý chỉ tra cứu, không tự thay đổi dữ liệu. Anh/chị thao tác trên màn hình tương ứng để hệ thống kiểm tra quyền và ghi lại."),
)

# --------------------------------------------------------------------------- the period in the question


def period(question: str, today: date) -> tuple[date, date, str]:
    """"tuần trước", "tháng 11", "hôm qua", "từ 1/12 đến 15/12"... The month so far when none is named."""
    q = fold(question)
    dates = [m for m in re.findall(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", q)]
    if len(dates) >= 1:
        try:
            days = sorted(date(int(y or today.year), int(m), int(d)) for d, m, y in dates[:2])
            return days[0], days[-1], " – ".join(f"{d:%d/%m/%Y}" for d in dict.fromkeys(days))
        except ValueError:
            pass
    first = today.replace(day=1)
    if "hom qua" in q:
        day = today - timedelta(days=1)
        return day, day, f"hôm qua ({day:%d/%m})"
    if "hom nay" in q or "bua nay" in q:
        return today, today, f"hôm nay ({today:%d/%m})"
    monday = today - timedelta(days=today.weekday())
    if "tuan truoc" in q or "tuan qua" in q:
        return monday - timedelta(days=7), monday - timedelta(days=1), "tuần trước"
    if "tuan" in q and "tuan nay" in q:
        return monday, today, "tuần này"
    if "thang truoc" in q or "thang qua" in q:
        end = first - timedelta(days=1)
        return end.replace(day=1), end, f"tháng {end:%m/%Y}"
    named = re.search(r"\bthang (\d{1,2})(?:\s*(?:/|nam)\s*(\d{4}))?\b", q)
    if named and 1 <= int(named[1]) <= 12:
        year = int(named[2]) if named[2] else today.year - (int(named[1]) > today.month)
        start = date(year, int(named[1]), 1)
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return start, min(end, today) if start <= today else end, f"tháng {start:%m/%Y}"
    if "quy nay" in q:
        start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
        return start, today, "quý này"
    if "nam nay" in q or "tu dau nam" in q:
        return date(today.year, 1, 1), today, f"năm {today.year} tới nay"
    span = re.search(r"\b(\d{1,3}) ngay (qua|gan day|gan nhat|vua roi)", q)
    if span and 1 <= int(span[1]) <= 366:
        return today - timedelta(days=int(span[1]) - 1), today, f"{span[1]} ngày qua"
    return first, today, f"tháng {today:%m/%Y} tới nay"


def _money(value) -> str:
    return f"{int(value or 0):,} đ".replace(",", ".")


def _show(value, unit: str) -> str:
    if value is None:
        return "chưa có dữ liệu"
    return _money(value) if unit == "vnd" else f"{value}%".replace(".", ",") if unit == "pct" else f"{value}"


# --------------------------------------------------------------------------- topics: each returns (text, sources, rows)

Answer = tuple[str, list[dict], list[dict]]


def _source(title: str, link: str | None = None, detail: str | None = None) -> dict:
    return {"title": title, "link": link, "detail": detail}


def _figures(*metrics: str) -> Callable:
    def answer(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
        ctx = permissions.require(session, ctx, "dashboard.view")
        start, end, label = period(question, today)
        board = dashboard.Board(session, ctx, dashboard.scope(session, ctx, start_day=start, end_day=end))
        rows = [{"label": dashboard.METRICS[m][0], "value": _show(board.value(m), dashboard.METRICS[m][1])} for m in metrics]
        text = f"{label[0].upper()}{label[1:]}: " + "; ".join(f"{r['label'].lower()} {r['value']}" for r in rows) + "."
        return text, [_source(f"Điều hành · {dashboard.METRICS[m][0]}", f"dashboard?metric={m}&start={start}&end={end}",
                              dashboard.METRICS[m][2]) for m in metrics], rows
    return answer


def _table(key: str, name: str, what: str, link: str) -> Callable:
    def answer(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
        ctx = permissions.require(session, ctx, "dashboard.view")
        start, end, label = period(question, today)
        data = dashboard.overview(session, ctx, start_day=start, end_day=end)
        found = [r for r in data[key] if r.get("revenue_vnd") or r.get("new_customers") or r.get("bookings")][:10]
        source = [_source(f"Điều hành · {what}", f"{link}&start={start}&end={end}", dashboard.METRICS["revenue"][2])]
        if not found:
            return f"{label[0].upper()}{label[1:]} chưa có dữ liệu {what.lower()}.", source, []

        def title(r: dict) -> str:
            if name == "source":
                from spa.services.customers import SOURCE_LABELS  # noqa: PLC0415

                return SOURCE_LABELS.get(r["source"], r["source"])
            return r[name]

        rows = [{"label": title(r), "value": " · ".join(x for x in (
            f"{r['new_customers']} khách mới" if r.get("new_customers") else "",
            f"{r['bookings']} lịch hẹn" if r.get("bookings") else "",
            f"{r['services']} lượt" if r.get("services") else "", _money(r["revenue_vnd"])) if x)} for r in found]
        by = "new_customers" if name == "source" else "revenue_vnd"
        top = max(found, key=lambda r: r.get(by) or 0)
        lead = f"{top['new_customers']} khách mới" if by == "new_customers" else f"doanh thu {_money(top['revenue_vnd'])}"
        return f"{what} {label}: cao nhất là {title(top)} với {lead}.", source, rows
    return answer


def _telesales(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    start, end, label = period(question, today)
    data = dashboard.telesales(session, ctx, start_day=start, end_day=end)
    t = data["totals"]
    who = "Của anh/chị" if data["own_only"] else "Toàn đội"
    text = (f"{who} {label}: {t['assigned']} khách được giao, {t['contacted']} đã gọi hoặc nhắn, {t['reached']} nói chuyện được, {t['calls']} cuộc gọi "
            f"({t['calls_answered']} có người nghe), {t['booked']} đặt lịch, {t['showed_up']} đã đến, {t['converted']} chuyển đổi, "
            f"doanh thu {_money(t['revenue_vnd'])}.")
    rows = [{"label": p["full_name"], "value": f"{p['assigned']} khách · {p['calls']} cuộc gọi · {p['booked']} lịch · "
             f"{_money(p['revenue_vnd'])}"} for p in data["people"][:10]]
    return text, [_source("Điều hành · Hiệu quả telesales", f"dashboard?view=telesales&start={start}&end={end}",
                          "Khách mới trong kỳ theo người phụ trách; lịch hẹn và doanh thu của các khách đó tính tới nay")], rows


def _tasks(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    data = care.tasks(session, ctx, view="open")
    c = data["counts"]
    text = f"Có {c['open']} nhiệm vụ chăm sóc đang mở, {c['today']} cần làm trong hôm nay, {c['late']} đã quá hạn."
    rows = [{"label": t["title"], "value": ("Quá hạn " if t["late"] else "Hạn ")
             + t["due_at"].astimezone(timeutil.zone("Asia/Ho_Chi_Minh")).strftime("%H:%M %d/%m")
             + (f" · {t['assigned_name']}" if t["assigned_name"] else " · chưa giao")} for t in data["tasks"][:8]]
    return text, [_source("Chăm sóc khách", "care")], rows


def _kpi(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    start, _end, _label = period(question, today)
    month = f"{start:%Y-%m}"
    data = kpi.progress(session, ctx, month)
    rows = [{"label": f"{t['label']} · {t['scope']}", "value": f"{_show(t['actual'], t['unit'])} / {_show(t['target_value'], t['unit'])}"
             + (f" ({t['achieved_pct']}%)" if t["achieved_pct"] is not None else "")} for t in data["targets"] if t["in_force"]]
    source = [_source("Điều hành · Chỉ tiêu KPI", f"dashboard?view=kpi&month={month}")]
    if not rows:
        return f"Tháng {start:%m/%Y} chưa có chỉ tiêu KPI nào được chủ spa duyệt.", source, []
    reached = sum(1 for t in data["targets"] if t["in_force"] and (t["achieved_pct"] or 0) >= 100)
    return f"Tháng {start:%m/%Y}: {reached} trên {len(rows)} chỉ tiêu đã đạt.", source, rows


def _my_bookings(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    if not ctx.employee_id:
        raise Forbidden("This account is not linked to an employee", code="not_linked_employee")
    start, end = timeutil.range_bounds(today, today, "Asia/Ho_Chi_Minh")
    rows = session.execute(select(Booking.start_at, Service.name).join(Service, Service.id == Booking.service_id).where(
        Booking.employee_id == ctx.employee_id, Booking.start_at >= start, Booking.start_at < end,
        Booking.status.in_(("confirmed", "checked_in", "completed"))).order_by(Booking.start_at)).all()
    zone = timeutil.zone("Asia/Ho_Chi_Minh")
    out = [{"label": f"{at.astimezone(zone):%H:%M}", "value": name} for at, name in rows]
    return (f"Hôm nay anh/chị có {len(out)} lịch hẹn." if out else "Hôm nay anh/chị chưa có lịch hẹn nào."), \
        [_source("Lịch hẹn", f"calendar?day={today}")], out


WAITING = ("refunds.approve", "discounts.approve", "kpi.approve")


def _waiting(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    ctx = permissions.require(session, ctx, *WAITING)
    org = ctx.organization_id

    def count(model, *extra) -> int:
        query = select(func.count()).select_from(model).where(model.organization_id == org, model.status == "pending", *extra)
        if hasattr(model, "branch_id"):
            query = query.where(ctx.only(model.branch_id))
        return session.execute(query).scalar_one()

    items = [("Yêu cầu hoàn tiền", count(RefundRequest), "cashier?view=refunds"),
             ("Yêu cầu giảm giá", count(DiscountRequest), "cashier?view=discounts"),
             ("Chỉ tiêu KPI", count(KpiTarget), "dashboard?view=kpi")]
    allowed = (permissions.has_any(session, ctx, "refunds.request", "refunds.approve"),
               permissions.has_any(session, ctx, "discounts.request", "discounts.approve"),
               permissions.has_any(session, ctx, "kpi.view", "kpi.approve"))
    items = [item for item, ok in zip(items, allowed, strict=True) if ok]
    total = sum(n for _, n, _ in items)
    return f"Có {total} việc đang chờ duyệt.", [_source(t, link) for t, n, link in items if n] or [_source("Điều hành", "dashboard")], \
        [{"label": t, "value": str(n)} for t, n, _ in items]


def _definition(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    ctx = permissions.require(session, ctx, "metrics.view")
    found = rank(question, dashboard.METRICS.items(), lambda m: f"{m[1][0]} {m[1][0]} {m[1][2]}", 2)
    rows = [{"label": v[0], "value": v[2]} for _, v in found]
    if not rows:
        return "Chưa rõ anh/chị hỏi chỉ số nào. Danh sách công thức nằm ở Điều hành > Định nghĩa.", \
            [_source("Điều hành · Định nghĩa chỉ số", "dashboard?view=definitions")], []
    return f"{rows[0]['label']}: {rows[0]['value']}.", [_source("Điều hành · Định nghĩa chỉ số", "dashboard?view=definitions",
                                                               found[0][1][3])], rows[1:]


def _forecast(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    from spa.services import ai_owner  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "ai.brief")
    ctx = permissions.require(session, ctx, "dashboard.view")
    source = [_source("Bản tin điều hành", "assistant?view=brief", f"Doanh thu đã có cộng trung bình {ai_owner.WEEKS} tuần gần nhất của từng thứ trong tuần")]
    f = ai_owner.month_forecast(session, ctx)
    if f is None:
        return "Chưa đủ hai tuần có doanh thu để dự báo.", source, []
    return (f"Tháng này dự kiến đạt khoảng {_money(f['expected_vnd'])}, trong khoảng {_money(f['low_vnd'])} tới {_money(f['high_vnd'])}. "
            f"Đã có {_money(f['so_far_vnd'])}, còn {f['days_left']} ngày."), source, []


def _spending(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    from spa.services.ai_accounting import CATEGORY_LABELS  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "expenses.view")
    ctx = permissions.require(session, ctx, "expenses.large")  # the desk sees its own small costs, not the totals
    first, last, label = period(question, today)
    start, end = timeutil.range_bounds(first, last, "Asia/Ho_Chi_Minh")
    found = session.execute(select(Expense.category, func.sum(Expense.amount_vnd), func.count()).where(
        Expense.organization_id == ctx.organization_id, ctx.only(Expense.branch_id), Expense.voided_at.is_(None), Expense.paid_at >= start,
        Expense.paid_at < end).group_by(Expense.category).order_by(func.sum(Expense.amount_vnd).desc())).all()
    rows = [{"label": CATEGORY_LABELS[c], "value": f"{_money(total)} · {n} phiếu"} for c, total, n in found]
    source = [_source("Chi phí · Phiếu chi", "stock?view=expenses", "Phiếu chi trong kỳ, không tính phiếu đã hủy")]
    if not rows:
        return f"{label[0].upper()}{label[1:]} chưa có phiếu chi nào.", source, []
    return f"{label[0].upper()}{label[1:]} đã chi {_money(sum(t for _, t, _ in found))}, nhiều nhất là {CATEGORY_LABELS[found[0][0]].lower()}.", source, rows


def _books(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    from spa.services import ai_accounting  # noqa: PLC0415

    start, _end, _label = period(question, today)
    found = ai_accounting.checks(session, ctx, f"{start:%Y-%m}")
    rows = [{"label": f["title"], "value": f"{f['count']} dòng" + (f" · {_money(f['amount_vnd'])}" if f["amount_vnd"] else "")} for f in found[:10]]
    high = sum(f["severity"] == "high" for f in found)
    return (f"Sổ tháng {start:%m/%Y} có {len(found)} việc cần xem, {high} việc gấp." if found else f"Sổ tháng {start:%m/%Y} chưa thấy điểm bất thường."), \
        [_source("Kế toán · Rà sổ", f"assistant?view=books&month={start:%Y-%m}")], rows


def _call_first(session: Session, ctx: TenantContext, question: str, today: date) -> Answer:
    from spa.services import ai_sales  # noqa: PLC0415

    data = ai_sales.queue(session, ctx, limit=8)
    rows = [{"label": r["full_name"], "value": r["why"][0]} for r in data["rows"]]
    text = f"Có {data['total']} khách nên gọi hôm nay." + (f" Giờ dễ gặp nhất: {data['best_time']}." if data["best_time"] else "")
    return (text if rows else "Hôm nay chưa có khách nào cần gọi trước."), [_source("Gợi ý gọi khách", "assistant?view=sales")], rows


# key -> (what it is, words that point to it (folded; a phrase weighs its number of words), who answers)
TOPICS: dict[str, tuple[str, tuple[str, ...], Callable]] = {
    "definition": ("Cách tính một chỉ số", ("cach tinh", "cong thuc", "tinh the nao", "tinh nhu the nao", "nghia la gi", "dinh nghia"),
                   _definition),
    "waiting": ("Việc đang chờ duyệt", ("cho duyet", "can duyet", "cho phe duyet"), _waiting),
    "telesales": ("Hiệu quả telesales", ("telesale", "telesales", "cuoc goi", "goi dien", "hieu qua goi"), _telesales),
    "kpi": ("Chỉ tiêu KPI", ("kpi", "chi tieu", "dat muc tieu"), _kpi),
    "call_first": ("Nên gọi khách nào trước", ("nen goi ai", "goi ai truoc", "goi khach nao", "can goi ai", "uu tien goi"), _call_first),
    "forecast": ("Dự báo doanh thu cuối tháng", ("du bao", "du kien", "cuoi thang dat", "co dat chi tieu"), _forecast),
    "spending": ("Chi phí theo loại", ("chi phi", "da chi", "tien chi", "chi bao nhieu", "chi tieu nhieu", "khoan chi"), _spending),
    "books": ("Sổ sách cần xử lý", ("so sach", "ra so", "bat thuong", "sai sot", "can doi soat", "hoa don loi"), _books),
    "tasks": ("Nhiệm vụ chăm sóc", ("nhiem vu", "can goi lai", "goi lai", "qua han", "can lien he", "viec can lam", "cham soc hom nay"), _tasks),
    "my_bookings": ("Lịch của tôi hôm nay", ("lich cua toi", "lich hom nay cua toi", "hom nay toi co lich", "ca cua toi"), _my_bookings),
    "debt": ("Công nợ khách hàng", ("cong no", "khach no", "con no", "phai thu"), _figures("debt")),
    "by_source": ("Khách theo nguồn", ("nguon khach", "nguon nao", "theo nguon", "kenh nao"),
                  _table("by_source", "source", "Khách theo nguồn", "dashboard?view=sources")),
    "by_service": ("Doanh thu theo dịch vụ", ("dich vu nao", "theo dich vu", "dich vu ban chay", "ban chay"),
                   _table("by_service", "name", "Doanh thu theo dịch vụ", "dashboard?view=services")),
    "by_employee": ("Doanh thu theo nhân viên", ("nhan vien nao", "theo nhan vien", "ai lam nhieu", "ai co doanh thu"),
                    _table("by_employee", "full_name", "Doanh thu theo nhân viên", "dashboard?view=people")),
    "by_branch": ("Doanh thu theo chi nhánh", ("chi nhanh nao", "theo chi nhanh", "co so nao", "so sanh chi nhanh", "theo co so"),
                  _table("by_branch", "name", "Doanh thu theo chi nhánh", "dashboard?view=branches")),
    "uncared": ("Khách chưa được chăm sóc", ("chua cham soc", "chua lien he", "chua duoc goi", "bi bo sot", "chua ai goi"),
                _figures("uncontacted", "overdue_follow_up")),
    "revenue": ("Doanh thu và thực thu", ("doanh thu", "doanh so", "thuc thu", "tien thu", "ban duoc bao nhieu"),
                _figures("revenue", "collected")),
    "customers": ("Khách mới và chuyển đổi", ("khach moi", "chuyen doi", "khach hang moi", "khach quay lai", "bao nhieu khach"),
                  _figures("new_customers", "conversion_rate", "served_customers", "returning_customers")),
    "bookings": ("Lịch hẹn và tỷ lệ khách đến", ("lich hen", "dat lich", "khach den", "khong den", "ty le den"),
                 _figures("bookings", "show_up_rate")),
    "consulting": ("Báo giá và tỷ lệ chốt", ("bao gia", "ty le chot", "chot don", "tu van hieu qua"),
                   _figures("quotes_sent", "quote_win_rate")),
}
EXAMPLES = {
    "revenue": "Doanh thu tháng này bao nhiêu?", "customers": "Tuần trước có bao nhiêu khách mới?", "by_source": "Tháng này nguồn nào nhiều khách nhất?",
    "kpi": "KPI tháng này đạt tới đâu?", "telesales": "Hiệu quả telesales tháng trước?", "tasks": "Tôi còn việc chăm sóc nào quá hạn?",
    "my_bookings": "Hôm nay lịch của tôi thế nào?", "waiting": "Có gì đang chờ duyệt?", "definition": "Tỷ lệ chuyển đổi tính thế nào?",
    "call_first": "Hôm nay nên gọi ai trước?", "forecast": "Cuối tháng dự kiến đạt bao nhiêu?", "spending": "Tháng này đã chi bao nhiêu?",
    "books": "Sổ sách tháng này có gì bất thường?",
    "documents": "Sau khi nhổ răng cần dặn khách điều gì?",
}


def _documents(session: Session, ctx: TenantContext, question: str) -> Answer | None:
    """A passage from the knowledge base or a document the asker may open, an approved call guide, or the price list."""
    words = set(tokens(question))

    def enough(text: str) -> bool:
        hits = words & set(tokens(text))
        return len(hits) >= 2 or (len(words) == 1 and len(hits) == 1)

    sources, rows, text = [], [], None
    for p in assistant_documents.search(session, ctx, question, 2):
        text = text or p["text"]
        if p["type"] == "article":
            since = f", hiệu lực từ {p['effective_from']:%d/%m/%Y}" if p["effective_from"] else ""
            sources.append(_source(f"Kho kiến thức · {p['title']}", None, f"Phiên bản {p['version']}{since}"))
        else:
            sources.append(_source(f"Tài liệu · {p['title']}", "drive", f"Tải lên {p['uploaded_at']:%d/%m/%Y}"))
    if permissions.has(session, ctx, "guides.view"):
        rows_g = list(session.execute(select(CallGuide).where(
            CallGuide.organization_id == ctx.organization_id, CallGuide.is_active.is_(True), CallGuide.approved_at.is_not(None),
            CallGuide.language == "vi")).scalars())
        for g in [g for g in rank(question, rows_g, lambda g: f"{g.title} {g.title} {g.body}", 1) if enough(f"{g.title} {g.body}")]:
            text = text or g.body
            sources.append(_source(f"Kịch bản đã duyệt · {g.title}", "care?view=guides"))
    if {"gia", "phi"} & set(re.findall(r"[a-z]+", fold(question))):
        for s in [s for s in knowledge.search_services(session, ctx.organization_id, question, 5) if set(tokens(s.name)) & words]:
            rows.append({"label": s.name, "value": f"{_money(s.price_vnd)} · {s.duration_minutes} phút"})
        if rows:
            text = "Giá theo danh mục dịch vụ đang áp dụng:"
            sources.insert(0, _source("Danh mục dịch vụ"))
    if text is None:
        return None
    return text[:3000], sources, rows


# --------------------------------------------------------------------------- choosing and answering


def _choose(question: str) -> str | None:
    q = f" {fold(question)} "
    best, score = None, 0
    for key, (_, phrases, _fn) in TOPICS.items():
        points = max((len(p.split()) for p in phrases if re.search(rf"\b{re.escape(p)}\b", q)), default=0)
        if points > score:
            best, score = key, points
    return best


class _Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str = Field(description="One of the topic keys, or 'none'")


class _Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(description="One or two plain Vietnamese sentences")


def _scrub(question: str) -> str:
    """The question without contact details, before it goes to an outside model."""
    return ai_config.scrub(question)


def _ai_choose(llm, question: str) -> str | None:
    listing = "\n".join(f"{k}: {v[0]}" for k, v in TOPICS.items())
    try:
        pick = llm.generate_structured("Chọn chủ đề phù hợp nhất với câu hỏi của nhân viên spa. Không rõ thì trả 'none'.\n" + listing,
                                       _scrub(question), _Pick).topic
    except Exception as exc:  # noqa: BLE001 - the documents still answer
        logger.warning("assistant topic failed: %s", type(exc).__name__)
        return None
    return pick if pick in TOPICS else None


def _ai_comment(llm, topic: str, text: str, rows: list[dict]) -> str | None:
    if topic in ("tasks", "my_bookings", "definition", "by_employee", "telesales", "call_first"):
        return None  # names of people stay here
    facts = {"tra_loi": text, "chi_tiet": rows}
    try:
        comment = llm.generate_structured(
            "Bạn viết nhận xét ngắn cho quản lý spa từ số liệu có sẵn. Chỉ dùng số có trong dữ liệu, không suy đoán nguyên nhân, "
            "không đưa lời khuyên y khoa.", json.dumps(facts, ensure_ascii=False), _Comment).comment.strip()
    except Exception as exc:  # noqa: BLE001 - the figures are the answer; the comment is extra
        logger.warning("assistant comment failed: %s", type(exc).__name__)
        return None
    numbers = set(re.findall(r"\d+(?:[.,]\d+)*", json.dumps(facts, ensure_ascii=False)))
    if not comment or any(n not in numbers for n in re.findall(r"\d+(?:[.,]\d+)*", comment)):
        return None
    return comment[:600]


def ask(session: Session, ctx: TenantContext, question: str, llm=None) -> dict:
    permissions.require(session, ctx, "assistant.use")
    question = (question or "").strip()
    if not 2 <= len(question) <= 1000:
        raise InvalidRequest("Write a question (up to 1000 characters)", code="assistant_question")
    recent = session.execute(select(func.count()).select_from(AssistantQuery).where(
        AssistantQuery.user_id == ctx.user_id, AssistantQuery.created_at > timeutil.now() - timedelta(hours=1))).scalar_one()
    if recent >= MAX_PER_HOUR:
        raise TooManyRequests("Too many questions, please wait a while", code="assistant_limit")
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    if not ai_config.is_on(session, ctx.organization_id, "assistant"):
        llm = None
    folded = fold(question)
    for pattern, topic, reason in REFUSALS:
        if re.search(pattern, folded):
            return _save(session, ctx, question, topic, "refused", reason, [], [], False)

    topic, used_ai = _choose(question), False
    if topic is None and re.search(r"\b(con|the|vay|the con)\b.*\b(thi sao|sao)\b|^(con|the) ", folded) and period(question, today)[2] != period("", today)[2]:
        topic = _last_topic(session, ctx)  # "còn tháng trước thì sao?": the same question about another time
    documents = None
    if topic is None:
        documents = _documents(session, ctx, question)
        if documents is None and llm is not None:
            topic = _ai_choose(llm, question)
            used_ai = topic is not None
    if topic is not None:
        try:
            text, sources, rows = TOPICS[topic][2](session, ctx, question, today)
        except Forbidden:
            return _save(session, ctx, question, topic, "refused",
                         f"Vai trò của anh/chị không được xem «{TOPICS[topic][0]}». Xin hỏi quản lý hoặc chủ spa.", [], [], used_ai)
        except DomainError:
            return _save(session, ctx, question, topic, "no_data", "Chưa trả lời được câu này. Anh/chị kiểm tra lại khoảng thời gian trong câu hỏi (tối đa một năm).", [], [], used_ai)
        comment = _ai_comment(llm, topic, text, rows) if llm is not None else None
        if comment:
            text, used_ai = f"{text}\n\nNhận xét (AI): {comment}", True
        return _save(session, ctx, question, topic, "answered", text, sources, rows, used_ai)
    if documents is not None:
        return _save(session, ctx, question, "documents", "answered", documents[0], documents[1], documents[2], False)
    return _save(session, ctx, question, None, "no_data",
                 "Trợ lý chưa có dữ liệu cho câu hỏi này và không đoán câu trả lời. Anh/chị thử nêu rõ chỉ số và thời gian "
                 "(ví dụ «doanh thu tháng này»), hoặc hỏi quản lý trực tiếp.", [], [], False)


def _last_topic(session: Session, ctx: TenantContext) -> str | None:
    row = session.execute(select(AssistantQuery.topic).where(
        AssistantQuery.user_id == ctx.user_id, AssistantQuery.organization_id == ctx.organization_id, AssistantQuery.status == "answered",
        AssistantQuery.created_at > timeutil.now() - timedelta(minutes=30)).order_by(AssistantQuery.created_at.desc()).limit(1)).scalar_one_or_none()
    return row if row in TOPICS else None


def _save(session: Session, ctx: TenantContext, question: str, topic: str | None, status: str, answer: str, sources: list[dict],
          rows: list[dict], used_ai: bool) -> dict:
    row = AssistantQuery(organization_id=ctx.organization_id, user_id=ctx.user_id, question=question, topic=topic, status=status,
                         answer=answer, sources_json=json.dumps(sources, ensure_ascii=False, default=str), used_ai=used_ai)
    session.add(row)
    session.commit()
    return {**_out(row), "rows": rows}


def _out(row: AssistantQuery) -> dict:
    return {"id": row.id, "question": row.question, "topic": row.topic, "status": row.status, "answer": row.answer,
            "sources": json.loads(row.sources_json), "used_ai": row.used_ai, "created_at": row.created_at}


def home(session: Session, ctx: TenantContext) -> dict:
    """The asker's last questions, and examples of what their role can ask."""
    permissions.require(session, ctx, "assistant.use")
    rows = session.execute(select(AssistantQuery).where(AssistantQuery.organization_id == ctx.organization_id,
                                                        AssistantQuery.user_id == ctx.user_id)
                           .order_by(AssistantQuery.created_at.desc()).limit(20)).scalars()
    can = {"documents"}
    if permissions.has(session, ctx, "dashboard.view"):
        can |= {"revenue", "customers", "by_source", "kpi", "definition"}
    if permissions.has_any(session, ctx, "dashboard.view", "care.view"):
        can.add("telesales")
    if permissions.has(session, ctx, "care.view"):
        can.add("tasks")
    if ctx.employee_id:
        can.add("my_bookings")
    for key, needed in (("call_first", ("ai.sales", "care.view")), ("forecast", ("ai.brief", "dashboard.view")), ("spending", ("expenses.view", "expenses.large")),
                        ("books", ("ai.accounting",))):
        if all(permissions.has(session, ctx, p) for p in needed):
            can.add(key)
    if permissions.has_any(session, ctx, *WAITING):
        can.add("waiting")
    return {"examples": [v for k, v in EXAMPLES.items() if k in can], "history": [_out(r) for r in rows],
            "ai_enabled": ai_config.ready(session, ctx.organization_id, "assistant")}
