"""Daily report for the owner, made every evening and sent on Zalo.

The figures come from the database and are always written by code. If an AI provider is
configured, Claude adds a short comment with one or two suggestions; every number in that
comment must appear in the day's figures, otherwise the comment is dropped and the report goes
out with figures only (as it does when no key is set or the call fails).

Recipients are staff with access to every branch (owner, managers without a branch limit) who
linked their own Zalo account by sending a one-time code ("BC 123456") to the spa's Zalo OA:
nobody else can subscribe, and the code proves the Zalo account belongs to the person who asked.
Sending "HỦY BC" stops it. Reports are kept in the app whether or not anyone receives them.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from collections import defaultdict
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.ai import guardrails
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    BookingRating,
    Branch,
    ChannelAccount,
    Conversation,
    Customer,
    DailyReport,
    Employee,
    LeaveRequest,
    Organization,
    OutboundMessage,
    ReportLinkCode,
    ReportRecipient,
    User,
)
from spa.services import (attendance, automation, calls, employees, expenses, finance, inventory, invoices, leave, profit, recalls,
                          reports, signin)
from spa.services.textsearch import fold
from spa.services import permissions
from spa.tenancy import TenantContext

logger = logging.getLogger(__name__)

WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
CODE_MINUTES = 15
TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
LINK = re.compile(r"^\s*(?:bc|bao ?cao)\s*(\d{6})\s*$")
UNLINK = re.compile(r"^\s*(?:huy|dung|tat|ngung)\s*(?:nhan\s*)?(?:bc|bao ?cao)\s*$")
MAX_ZALO_TEXT = 1900  # Zalo OA text messages are limited to 2000 characters
QUIET_PCT = 30  # tomorrow's hours filled less than this are worth promoting
CERT_DAYS = 30


def _system(organization_id: str) -> TenantContext:
    """Reads made by the report itself, with an owner's view of the spa."""
    return TenantContext(user_id="system", organization_id=organization_id, role="owner")


def _require_all_branches(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "daily_report.view")
    if ctx.branch_ids is not None:
        raise Forbidden("The daily report covers every branch: only the owner or a manager of all branches",
                        code="report_all_branches_only")


def _branches(session: Session, organization_id: str) -> list[Branch]:
    return session.execute(select(Branch).where(Branch.organization_id == organization_id, Branch.is_active.is_(True))
                           .order_by(Branch.created_at)).scalars().all()


def _timezone(session: Session, organization_id: str) -> str:
    branches = _branches(session, organization_id)
    return branches[0].timezone if branches else "Asia/Ho_Chi_Minh"


# --------------------------------------------------------------------------- figures

def _paid(b: Booking) -> int:
    return b.charged_vnd if b.charged_vnd is not None else b.price_vnd


def _quiet_hours(by_hour: list[dict]) -> list[str]:
    """Runs of hours tomorrow with staff on shift but little booked, e.g. ["14h–16h"]."""
    quiet = [h["hour"] for h in by_hour if h["shift_minutes"] >= 60 and (h["utilization_pct"] or 0) < QUIET_PCT]
    runs: list[list[int]] = []
    for hour in quiet:
        if runs and runs[-1][-1] == hour - 1:
            runs[-1].append(hour)
        else:
            runs.append([hour])
    return [f"{r[0]}h–{r[-1] + 1}h" for r in runs if len(r) >= 2]


def _branch_facts(session: Session, ctx: TenantContext, branch: Branch, day: date) -> dict:
    start, end = timeutil.range_bounds(day, day, branch.timezone)
    week_start, week_end = timeutil.range_bounds(day - timedelta(days=7), day - timedelta(days=7), branch.timezone)
    now = timeutil.now()

    on_day = session.execute(select(Booking).where(Booking.branch_id == branch.id, Booking.start_at >= start,
                                                   Booking.start_at < end)).scalars().all()
    done = [b for b in on_day if b.status == "completed"]
    revenue = sum(_paid(b) for b in done)
    last_week = sum(_paid(b) for b in session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.status == "completed",
        Booking.start_at >= week_start, Booking.start_at < week_end)).scalars())

    created = [b for b in session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.created_at >= start, Booking.created_at < end)).scalars()
        if b.status != "expired"]
    by_channel: dict[str, int] = defaultdict(int)
    for b in created:
        by_channel[b.channel] += 1

    performer: dict[str, int] = defaultdict(int)
    for b in done:
        performer[b.employee_id] += _paid(b)
    top = max(performer.items(), key=lambda kv: kv[1]) if performer else None

    chat = reports.ai_assistant(session, ctx, branch_id=branch.id, start_day=day, end_day=day)
    waiting = session.execute(select(func.count()).select_from(Conversation).where(
        Conversation.branch_id == branch.id, Conversation.needs_human.is_(True),
        Conversation.status == "open")).scalar_one()
    unmarked = session.execute(select(func.count()).select_from(Booking).where(
        Booking.branch_id == branch.id, Booking.status.in_(("confirmed", "checked_in")),
        Booking.end_at < now, Booking.end_at >= now - timedelta(days=7))).scalar_one()

    tomorrow = day + timedelta(days=1)
    t_start, t_end = timeutil.range_bounds(tomorrow, tomorrow, branch.timezone)
    tomorrow_bookings = [b for b in session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.start_at >= t_start, Booking.start_at < t_end,
        Booking.status.in_(("held", "confirmed")))).scalars()
        if not (b.status == "held" and b.hold_expires_at and b.hold_expires_at <= now)]
    fill = reports.utilization(session, ctx, branch_id=branch.id, start_day=tomorrow, end_day=tomorrow)

    staff = attendance.summary(session, ctx, branch_id=branch.id, start_day=day, end_day=day)
    away = leave.approved_days(session, branch.id, tomorrow, tomorrow)
    rated_today = [r for (r,) in session.execute(select(BookingRating.rating).where(
        BookingRating.branch_id == branch.id, BookingRating.rating.is_not(None),
        BookingRating.rated_at >= start, BookingRating.rated_at < end)).all()]
    low_waiting = session.execute(select(func.count()).select_from(BookingRating).where(
        BookingRating.branch_id == branch.id, BookingRating.needs_follow_up.is_(True),
        BookingRating.followed_up_at.is_(None))).scalar_one()
    half_away = leave.approved_halves(session, branch.id, tomorrow, tomorrow)
    tomorrow_on_leave = sorted([*(session.get(Employee, i).full_name for i in away), *(
        f"{session.get(Employee, i).full_name} ({' và '.join(leave.PART_LABELS[p] for p, _ in d[tomorrow])})"
        for i, d in half_away.items() if tomorrow in d)])
    leave_pending = session.execute(select(func.count()).select_from(LeaveRequest).where(
        LeaveRequest.branch_id == branch.id, LeaveRequest.status == "pending",
        LeaveRequest.end_day >= day)).scalar_one()
    change = round(100 * (revenue - last_week) / last_week) if last_week else None
    return {
        "branch": branch.name,
        "revenue_vnd": revenue,
        "completed": len(done),
        "revenue_same_day_last_week_vnd": last_week,
        "revenue_change_pct": change,
        "no_show": sum(1 for b in on_day if b.status == "no_show"),
        "cancelled": sum(1 for b in on_day if b.status == "cancelled"),
        "new_bookings": len(created),
        "new_bookings_by_channel": dict(by_channel),
        "ai_bookings": sum(1 for b in created if b.conversation_id),
        "top_performer": {"name": session.get(Employee, top[0]).full_name, "revenue_vnd": top[1]} if top else None,
        "chat_conversations": chat["conversations"],
        "chat_handoffs": chat["handoffs"],
        "waiting_for_staff": waiting,
        "unmarked_past_bookings": unmarked,
        "tomorrow_bookings": len(tomorrow_bookings),
        "tomorrow_fill_pct": round(fill["utilization_pct"]) if fill["utilization_pct"] is not None else None,
        "tomorrow_quiet_hours": _quiet_hours(fill["by_hour"]),
        "late_checkins": sum(r["late_count"] for r in staff),
        "absent_shifts": sum(r["absent_shifts"] for r in staff),
        "tomorrow_on_leave": tomorrow_on_leave,
        "leave_pending": leave_pending,
        "ratings_today": len(rated_today),
        "rating_avg_today": round(sum(rated_today) / len(rated_today), 1) if rated_today else None,
        "low_ratings_waiting": low_waiting,
        "calls": calls.day_facts(session, branch.id, start, end),
        "money": finance.report_facts(session, branch, day),
        "costs": {**expenses.report_facts(session, branch, day), **inventory.report_facts(session, branch, day)},
        "profit": profit.report_facts(session, branch, day),
        "invoices": invoices.report_facts(session, branch, day),
        "recalls": recalls.report_facts(session, branch.organization_id, branch.id, day),
    }


def build_facts(session: Session, organization_id: str, day: date) -> dict:
    ctx = _system(organization_id)
    org = session.get(Organization, organization_id)
    branches = [_branch_facts(session, ctx, b, day) for b in _branches(session, organization_id)]
    tz = _timezone(session, organization_id)
    start, end = timeutil.range_bounds(day, day, tz)
    new_customers = session.execute(select(func.count()).select_from(Customer).where(
        Customer.organization_id == organization_id, Customer.created_at >= start,
        Customer.created_at < end)).scalar_one()
    certs = employees.expiring_certifications(session, ctx, within_days=CERT_DAYS, today=day)
    return {
        "spa": org.name,
        "day": day.isoformat(),
        "weekday": WEEKDAYS[day.weekday()],
        "revenue_vnd": sum(b["revenue_vnd"] for b in branches),
        "completed": sum(b["completed"] for b in branches),
        "new_customers": new_customers,
        "branches": branches,
        "expiring_certifications": [
            {"employee": e.full_name, "name": c.name, "expires_on": c.expires_on.isoformat(),
             "expired": c.expires_on < day} for c, e in certs],
        "security": signin.report_facts(session, organization_id, start, end),
    }


# --------------------------------------------------------------------------- text

def _vnd(amount: int) -> str:
    return guardrails.format_vnd(amount)


def _d(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def figures_text(facts: dict) -> str:
    lines = [f"Báo cáo {facts['weekday']} {_d(facts['day'])} · {facts['spa']}"]
    many = len(facts["branches"]) > 1
    if many:
        lines.append(f"Tổng doanh thu: {_vnd(facts['revenue_vnd'])} từ {facts['completed']} lịch hoàn thành")
    todo: list[str] = []
    for b in facts["branches"]:
        lines.append("")
        lines.append(b["branch"])
        quiet_day = not any(b[k] for k in ("completed", "no_show", "cancelled", "new_bookings", "chat_conversations",
                                           "tomorrow_bookings", "waiting_for_staff", "unmarked_past_bookings",
                                           "leave_pending", "tomorrow_on_leave", "ratings_today",
                                           "low_ratings_waiting"))
        quiet_day = quiet_day and not (b.get("calls") and (b["calls"]["calls_out"] or b["calls"]["calls_in"]))
        money = b.get("money") or {}
        quiet_day = quiet_day and not (money.get("collected_vnd") or money.get("overdue_customers")
                                       or money.get("drawer_open_since") or money.get("drawer_difference_vnd"))
        costs = b.get("costs") or {}
        quiet_day = quiet_day and not any(costs.get(k) for k in (
            "expenses_vnd", "material_cost_vnd", "low_stock", "negative_stock", "expiring_lots", "labs_late",
            "fixed_costs_due"))
        if quiet_day:
            lines.append("- Không có hoạt động")
            continue
        compare = ""
        if b["revenue_same_day_last_week_vnd"]:
            sign = "+" if b["revenue_change_pct"] >= 0 else ""
            compare = f" (cùng ngày tuần trước {_vnd(b['revenue_same_day_last_week_vnd'])}, {sign}{b['revenue_change_pct']}%)"
        lines.append(f"- Doanh thu: {_vnd(b['revenue_vnd'])} từ {b['completed']} lịch hoàn thành{compare}")
        if money.get("collected_vnd"):
            methods = {"cash": "tiền mặt", "bank_transfer": "chuyển khoản", "card": "thẻ", "ewallet": "ví"}
            split = ", ".join(f"{label} {_vnd(money['collected_by_method'][m])}" for m, label in methods.items()
                              if money["collected_by_method"][m])
            lines.append(f"- Tiền thu thực tế: {_vnd(money['collected_vnd'])} ({split})")
        if money.get("drawer_difference_vnd"):
            sign = "thừa" if money["drawer_difference_vnd"] > 0 else "thiếu"
            lines.append(f"- Chốt két lệch: {sign} {_vnd(abs(money['drawer_difference_vnd']))}")
        if costs.get("expenses_vnd"):
            lines.append(f"- Chi trong ngày: {_vnd(costs['expenses_vnd'])}")
        if costs.get("material_cost_vnd"):
            lines.append(f"- Vật tư đã dùng (theo định mức): {_vnd(costs['material_cost_vnd'])}")
        gain = b.get("profit") or {}
        if gain.get("revenue_vnd"):
            lines.append(f"- Lãi gộp (sau vật tư, labo, hoa hồng): {_vnd(gain['gross_profit_vnd'])}"
                         f" ({str(gain['gross_margin_pct']).replace('.', ',')}% doanh thu)")
        if b["top_performer"]:
            lines.append(f"- Nhiều nhất: {b['top_performer']['name']} {_vnd(b['top_performer']['revenue_vnd'])}")
        lines.append(f"- Không đến: {b['no_show']} · Hủy: {b['cancelled']}")
        ai = f" (AI chat đặt {b['ai_bookings']})" if b["ai_bookings"] else ""
        lines.append(f"- Lịch mới đặt hôm nay: {b['new_bookings']}{ai}")
        if b["chat_conversations"]:
            lines.append(f"- Chat: {b['chat_conversations']} hội thoại, {b['chat_handoffs']} lần chuyển nhân viên")
        fill = f", lấp {b['tomorrow_fill_pct']}% giờ làm" if b["tomorrow_fill_pct"] is not None else ""
        quiet = f"; còn trống nhiều {', '.join(b['tomorrow_quiet_hours'])}" if b["tomorrow_quiet_hours"] else ""
        lines.append(f"- Ngày mai: {b['tomorrow_bookings']} lịch{fill}{quiet}")
        if b.get("ratings_today"):
            lines.append(f"- Khách đánh giá: {b['ratings_today']} lượt, trung bình {b['rating_avg_today']}/5")
        if b.get("tomorrow_on_leave"):
            lines.append(f"- Ngày mai nghỉ phép: {', '.join(b['tomorrow_on_leave'])}")
        staff = [f"{b['late_checkins']} lượt đi muộn" if b["late_checkins"] else "",
                 f"{b['absent_shifts']} ca vắng" if b["absent_shifts"] else ""]
        if any(staff):
            lines.append("- Nhân viên: " + ", ".join(x for x in staff if x))
        c = b.get("calls")
        if c and (c["calls_out"] or c["calls_in"]):
            parts = [f"gọi ra {c['calls_out']} ({c['calls_out_answered']} nghe máy)"]
            if c["calls_in"]:
                parts.append(f"gọi đến {c['calls_in']}" + (f", nhỡ {c['calls_in_missed']}" if c["calls_in_missed"] else ""))
            parts.append(f"{c['bookings_from_calls']} lịch đặt từ cuộc gọi")
            lines.append("- Tổng đài: " + "; ".join(parts))
        where = f" ({b['branch']})" if many else ""
        if b["waiting_for_staff"]:
            todo.append(f"- {b['waiting_for_staff']} hội thoại đang chờ nhân viên trả lời{where}")
        if b.get("calls") and b["calls"]["consent_warnings"]:
            todo.append(f"- {b['calls']['consent_warnings']} cuộc gọi ra tới khách chưa đồng ý nhận liên hệ{where}")
        if b.get("low_ratings_waiting"):
            todo.append(f"- {b['low_ratings_waiting']} khách chấm 3 sao trở xuống chưa được gọi lại{where}")
        if money.get("overdue_customers"):
            todo.append(f"- {money['overdue_customers']} khách quá hạn trả góp, tổng {_vnd(money['overdue_vnd'])}{where}")
        if money.get("drawer_open_since"):
            todo.append(f"- Két tiền mặt chưa chốt từ ngày {_d(money['drawer_open_since'])}{where}")
        if costs.get("low_stock"):
            todo.append(f"- Sắp hết vật tư: {_names(costs['low_stock'])}{where}")
        if costs.get("negative_stock"):
            todo.append(f"- Kho âm (đã dùng nhưng chưa nhập), cần nhập phiếu hoặc kiểm kê: "
                        f"{_names(costs['negative_stock'])}{where}")
        if costs.get("expiring_lots"):
            todo.append(f"- {costs['expiring_lots']} lô vật tư hết hạn hoặc sắp hết hạn trong 30 ngày{where}")
        if costs.get("labs_late"):
            todo.append(f"- {len(costs['labs_late'])} đơn labo trễ hẹn chưa về: {_names(costs['labs_late'])}{where}")
        if costs.get("fixed_costs_due"):
            todo.append(f"- Chi cố định đến hạn chưa trả: {_names(costs['fixed_costs_due'])}{where}")
        bills = b.get("invoices") or {}
        if bills.get("unbilled_count"):
            todo.append(f"- {bills['unbilled_count']} dịch vụ hôm nay chưa lập hóa đơn ({_vnd(bills['unbilled_vnd'])}): "
                        f"xuất cho khách cần hoặc lập hóa đơn tổng cuối ngày{where}")
        if bills.get("invoices_waiting"):
            todo.append(f"- {bills['invoices_waiting']} hóa đơn đã ký chờ mã cơ quan thuế{where}")
        if bills.get("invoices_rejected"):
            todo.append(f"- {bills['invoices_rejected']} hóa đơn bị cơ quan thuế từ chối, cần sửa và gửi lại{where}")
        recall = b.get("recalls") or {}
        if recall.get("to_contact"):
            todo.append(f"- {recall['to_contact']} khách đến hạn tái khám (trong 7 ngày tới hoặc đã quá hạn) chưa được liên hệ{where}")
        if b.get("leave_pending"):
            todo.append(f"- {b['leave_pending']} đơn nghỉ phép chờ duyệt{where}")
        if b["unmarked_past_bookings"]:
            todo.append(f"- {b['unmarked_past_bookings']} lịch đã qua giờ chưa đánh dấu hoàn thành / không đến{where}")
    for c in facts["expiring_certifications"]:
        todo.append(f"- {c['employee']}: {c['name']} {'đã hết hạn' if c['expired'] else 'hết hạn'} "
                    f"{_d(c['expires_on'])}")
    security = facts.get("security") or {}
    if security.get("locked_accounts"):
        todo.append(f"- Tài khoản bị khóa tạm vì nhập sai nhiều lần: {', '.join(security['locked_accounts'])} "
                    "(nếu không phải chính người đó thử, đổi mật khẩu và bật xác thực hai lớp)")
    elif security.get("failed_logins", 0) >= 10:
        todo.append(f"- {security['failed_logins']} lần đăng nhập sai trong ngày: xem Cấu hình → Tài khoản → Lịch sử đăng nhập")
    if todo:
        lines += ["", "Cần xử lý:", *todo]
    return "\n".join(lines)


class Comment(BaseModel):
    comment: str = Field(description="2-4 câu tiếng Việt: điểm đáng chú ý và 1-2 việc nên làm ngày mai")


COMMENT_SYSTEM = """Bạn viết nhận xét ngắn cho chủ spa đọc trên Zalo vào cuối ngày.
Chỉ dựa vào SỐ LIỆU được đưa (JSON). Không thêm con số nào không có trong số liệu, không đoán nguyên nhân
như chắc chắn. Viết 2-4 câu tiếng Việt có dấu, giọng gọn, lịch sự, không markdown, không lặp lại cả bảng số:
nêu điều đáng chú ý nhất (tăng/giảm, không đến, việc tồn đọng) và 1-2 việc cụ thể nên làm ngày mai
(ví dụ đẩy ưu đãi cho khung giờ còn trống, gọi lại khách không đến, trả lời hội thoại đang chờ).
Nếu số liệu ít hoặc không có gì đáng chú ý, nói ngắn như vậy."""

def _names(names: list[str], limit: int = 4) -> str:
    shown = ", ".join(names[:limit])
    return shown + (f" và {len(names) - limit} thứ khác" if len(names) > limit else "")


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _allowed_numbers(facts: dict) -> tuple[set[int], set[float], set[str]]:
    money, ints, percents = set(), set(), set()

    def walk(value):
        if isinstance(value, bool):
            return
        if isinstance(value, int):
            ints.add(value)
            money.add(value)
        elif isinstance(value, float):
            percents.add(round(value))
        elif isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
        elif isinstance(value, str):
            for token in _NUMBER.findall(value):  # dates, hours in "14h–16h"
                ints.update(int(p) for p in re.split(r"[.,/-]", token) if p)
    walk(facts)
    for b in facts["branches"]:
        if b["revenue_change_pct"] is not None:
            percents.add(abs(b["revenue_change_pct"]))
        if b["tomorrow_fill_pct"] is not None:
            percents.add(round(b["tomorrow_fill_pct"]))
    return money, percents, {str(i) for i in ints}


def comment_problems(text: str, facts: dict) -> list[str]:
    """Numbers in the AI comment that are not in the day's figures."""
    money, percents, ints = _allowed_numbers(facts)
    problems = [f"amount {a}" for a in guardrails.money_amounts(text) if a not in money]
    problems += [f"percent {p}" for p in guardrails.percentages(text) if round(p) not in percents]
    # Any other bare number (counts, hours, dates) must also come from the figures.
    stripped = re.sub(r"\d+(?:[.,]\d+)*\s*(?:%|d\b|đ|k\b|tr\b|trieu|nghin|ngan|vnd)", " ", fold(text))
    for token in _NUMBER.findall(stripped):
        parts = [p for p in re.split(r"[.,]", token) if p]
        if token.replace(".", "").isdigit() and token.replace(".", "") in ints:
            continue
        if not all(p in ints for p in parts):
            problems.append(f"number {token}")
    return problems


def ai_comment(llm, facts: dict) -> tuple[str | None, str | None]:
    """(comment, note): comment is None when there is no AI or its numbers did not check out."""
    if llm is None:
        return None, "no_ai_configured"
    try:
        result = llm.generate_structured(COMMENT_SYSTEM, "SỐ LIỆU:\n" + json.dumps(facts, ensure_ascii=False), Comment)
    except Exception as exc:  # noqa: BLE001 - the report still goes out with figures only
        logger.warning("daily report comment failed: %s", type(exc).__name__)
        return None, f"ai_error: {type(exc).__name__}"
    text = result.comment.replace("**", "").strip()
    if not text:
        return None, "ai_empty"
    problems = comment_problems(text, facts)
    if problems:
        return None, "ungrounded: " + ", ".join(problems)[:250]
    return text[:700], None


def compose(figures: str, comment: str | None) -> str:
    text = figures + (f"\n\nNhận xét (trợ lý AI): {comment}" if comment else "")
    if len(text) > MAX_ZALO_TEXT:
        text = text[:MAX_ZALO_TEXT - 1] + "…"
    return text


# --------------------------------------------------------------------------- making and sending

def _recipients(session: Session, organization_id: str) -> list[ReportRecipient]:
    rows = session.execute(select(ReportRecipient).where(ReportRecipient.organization_id == organization_id,
                                                         ReportRecipient.is_active.is_(True))).scalars().all()
    out = []
    for r in rows:
        account = session.get(ChannelAccount, r.channel_account_id)
        user = session.get(User, r.user_id)
        if account is not None and account.is_active and user is not None and user.is_active:
            out.append(r)
    return out


def _queue(session: Session, organization_id: str, text: str, key_prefix: str) -> int:
    count = 0
    for r in _recipients(session, organization_id):
        key = f"{key_prefix}:{r.id}"
        if session.execute(select(OutboundMessage.id).where(OutboundMessage.organization_id == organization_id,
                                                            OutboundMessage.idempotency_key == key)).first():
            continue
        session.add(OutboundMessage(organization_id=organization_id, channel_account_id=r.channel_account_id,
                                    channel="zalo_oa", recipient=r.external_user_id, kind="daily_report",
                                    payload_json=json.dumps({"text": text}, ensure_ascii=False),
                                    idempotency_key=key, next_attempt_at=timeutil.now()))
        count += 1
    return count


def make_report(session: Session, organization_id: str, day: date, llm) -> DailyReport:
    """Make, keep and queue one day's report (once: a second call returns the stored one)."""
    existing = session.execute(select(DailyReport).where(DailyReport.organization_id == organization_id,
                                                         DailyReport.day == day)).scalar_one_or_none()
    if existing is not None:
        return existing
    facts = build_facts(session, organization_id, day)
    comment, note = ai_comment(llm, facts)
    report = DailyReport(organization_id=organization_id, day=day, facts_json=json.dumps(facts, ensure_ascii=False),
                         text=compose(figures_text(facts), comment), comment_source="ai" if comment else "template",
                         comment_note=note)
    session.add(report)
    try:
        session.flush()
    except IntegrityError:  # another worker made it first
        session.rollback()
        return session.execute(select(DailyReport).where(DailyReport.organization_id == organization_id,
                                                         DailyReport.day == day)).scalar_one()
    _queue(session, organization_id, report.text, f"daily_report:{day.isoformat()}")
    session.commit()
    return report


def run_due(session: Session, llm=None, now: datetime | None = None) -> int:
    """Make today's report for every spa whose report time has passed. Called by the jobs worker."""
    now = now or timeutil.now()
    made = 0
    for org in session.execute(select(Organization).where(Organization.status == "active",
                                                          Organization.daily_report_enabled.is_(True))).scalars().all():
        local = now.astimezone(timeutil.zone(_timezone(session, org.id)))
        if local.strftime("%H:%M") < org.daily_report_time or not automation.enabled(session, org.id, "daily_report"):
            continue
        if session.execute(select(DailyReport.id).where(DailyReport.organization_id == org.id,
                                                        DailyReport.day == local.date())).first():
            continue
        if llm is None:
            from spa.ai.runner import get_llm

            llm = get_llm()
        make_report(session, org.id, local.date(), llm)
        made += 1
    return made


# --------------------------------------------------------------------------- settings (API)

def get_settings(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "daily_report.view")
    org = session.get(Organization, ctx.organization_id)
    accounts = session.execute(select(ChannelAccount).where(
        ChannelAccount.organization_id == ctx.organization_id, ChannelAccount.channel == "zalo_oa",
        ChannelAccount.is_active.is_(True)).order_by(ChannelAccount.created_at)).scalars().all()
    recipients = []
    for r in session.execute(select(ReportRecipient).where(
            ReportRecipient.organization_id == ctx.organization_id).order_by(ReportRecipient.created_at)).scalars():
        user = session.get(User, r.user_id)
        account = session.get(ChannelAccount, r.channel_account_id)
        recipients.append({"id": r.id, "user_id": r.user_id, "full_name": user.full_name if user else "?",
                           "is_me": r.user_id == ctx.user_id, "is_active": r.is_active, "linked_at": r.created_at,
                           "oa_name": account.display_name if account else None})
    return {"enabled": org.daily_report_enabled, "time": org.daily_report_time,
            "timezone": _timezone(session, ctx.organization_id),
            "zalo_accounts": [{"id": a.id, "display_name": a.display_name} for a in accounts],
            "recipients": recipients, "can_link": ctx.branch_ids is None}


def update_settings(session: Session, ctx: TenantContext, *, enabled: bool | None = None,
                    time: str | None = None) -> dict:
    _require_all_branches(session, ctx)
    ctx = permissions.require(session, ctx, "daily_report.configure")
    org = session.get(Organization, ctx.organization_id)
    if time is not None:
        if not TIME.match(time):
            raise InvalidRequest("Time must look like 21:00", code="invalid_time")
        org.daily_report_time = time
    if enabled is not None:
        org.daily_report_enabled = enabled
    session.commit()
    return get_settings(session, ctx)


def create_link_code(session: Session, ctx: TenantContext) -> dict:
    _require_all_branches(session, ctx)
    account = session.execute(select(ChannelAccount).where(
        ChannelAccount.organization_id == ctx.organization_id, ChannelAccount.channel == "zalo_oa",
        ChannelAccount.is_active.is_(True)).order_by(ChannelAccount.created_at)).scalars().first()
    if account is None:
        raise Conflict("Connect the spa's Zalo OA first", code="zalo_oa_missing")
    now = timeutil.now()
    while True:
        code = f"{secrets.randbelow(10**6):06d}"
        if not session.execute(select(ReportLinkCode.id).where(ReportLinkCode.code == code,
                                                               ReportLinkCode.expires_at > now)).first():
            break
    row = ReportLinkCode(organization_id=ctx.organization_id, user_id=ctx.user_id, code=code,
                         expires_at=now + timedelta(minutes=CODE_MINUTES))
    session.add(row)
    session.commit()
    return {"code": code, "send_text": f"BC {code}", "expires_at": row.expires_at, "oa_name": account.display_name}


def remove_recipient(session: Session, ctx: TenantContext, recipient_id: str) -> None:
    recipient = session.get(ReportRecipient, recipient_id)
    if recipient is None or recipient.organization_id != ctx.organization_id:
        raise NotFound("Recipient not found")
    if recipient.user_id != ctx.user_id:
        ctx = permissions.require(session, ctx, "daily_report.configure")
    session.delete(recipient)
    session.commit()


def preview(session: Session, ctx: TenantContext, day: date) -> dict:
    """Figures and text for a day, without AI and without sending."""
    _require_all_branches(session, ctx)
    facts = build_facts(session, ctx.organization_id, day)
    return {"day": day, "facts": facts, "text": figures_text(facts)}


def list_reports(session: Session, ctx: TenantContext, limit: int = 30) -> list[dict]:
    _require_all_branches(session, ctx)
    rows = session.execute(select(DailyReport).where(DailyReport.organization_id == ctx.organization_id)
                           .order_by(DailyReport.day.desc()).limit(limit)).scalars().all()
    out = []
    for r in rows:
        sends = session.execute(select(OutboundMessage.status, func.count()).where(
            OutboundMessage.organization_id == ctx.organization_id,
            OutboundMessage.idempotency_key.like(f"daily_report:{r.day.isoformat()}:%"),
        ).group_by(OutboundMessage.status)).all()
        out.append({"id": r.id, "day": r.day, "text": r.text, "comment_source": r.comment_source,
                    "comment_note": r.comment_note, "created_at": r.created_at, "sends": dict(sends)})
    return out


def send_test(session: Session, ctx: TenantContext, llm=None) -> dict:
    """Send today's figures so far to the linked recipients now, marked as a test. Nothing is stored."""
    _require_all_branches(session, ctx)
    ctx = permissions.require(session, ctx, "daily_report.configure")
    if not _recipients(session, ctx.organization_id):
        raise Conflict("Nobody has linked their Zalo yet", code="no_report_recipients")
    tz = _timezone(session, ctx.organization_id)
    today = timeutil.now().astimezone(timeutil.zone(tz)).date()
    facts = build_facts(session, ctx.organization_id, today)
    comment, note = ai_comment(llm, facts)
    text = compose("(Bản gửi thử, số liệu tới lúc này)\n" + figures_text(facts), comment)
    queued = _queue(session, ctx.organization_id, text, f"daily_report_test:{timeutil.now().timestamp():.0f}")
    session.commit()
    return {"queued": queued, "comment_source": "ai" if comment else "template", "comment_note": note, "text": text}


# --------------------------------------------------------------------------- Zalo commands

def _reply(session: Session, account: ChannelAccount, external_user_id: str, text: str, key: str) -> None:
    if session.execute(select(OutboundMessage.id).where(OutboundMessage.organization_id == account.organization_id,
                                                        OutboundMessage.idempotency_key == key)).first():
        return
    session.add(OutboundMessage(organization_id=account.organization_id, channel_account_id=account.id,
                                channel="zalo_oa", recipient=external_user_id, kind="report_link",
                                payload_json=json.dumps({"text": text}, ensure_ascii=False), idempotency_key=key,
                                next_attempt_at=timeutil.now()))


def handle_zalo_command(session: Session, account: ChannelAccount, external_user_id: str, text: str,
                        message_id: str | None) -> bool:
    """Link or unlink the report for the Zalo user who sent ``text``. True if it was such a command
    (it then stays out of the inbox and away from the AI)."""
    folded = fold(text or "")
    link = LINK.match(folded)
    if link:
        now = timeutil.now()
        row = session.execute(select(ReportLinkCode).where(
            ReportLinkCode.organization_id == account.organization_id, ReportLinkCode.code == link.group(1),
        ).order_by(ReportLinkCode.expires_at.desc())).scalars().first()
        recipient = None
        if row is not None and row.used_at is None and row.expires_at > now:
            recipient = session.execute(select(ReportRecipient).where(
                ReportRecipient.organization_id == account.organization_id,
                ReportRecipient.user_id == row.user_id)).scalar_one_or_none()
            if recipient is None:
                recipient = ReportRecipient(organization_id=account.organization_id, user_id=row.user_id,
                                            channel_account_id=account.id, external_user_id=external_user_id)
                session.add(recipient)
            recipient.channel_account_id, recipient.external_user_id = account.id, external_user_id
            recipient.is_active = True
            row.used_at = now
            org = session.get(Organization, account.organization_id)
            user = session.get(User, row.user_id)
            _reply(session, account, external_user_id,
                   f"Đã liên kết báo cáo hằng ngày cho {user.full_name}. Báo cáo gửi lúc {org.daily_report_time} "
                   "mỗi tối. Nhắn \"HỦY BC\" để ngừng nhận.", f"report_link:{row.id}")
        elif row is not None and row.used_at is not None and session.execute(select(ReportRecipient.id).where(
                ReportRecipient.user_id == row.user_id, ReportRecipient.external_user_id == external_user_id)).first():
            return True  # the same message delivered again by Zalo
        else:
            _reply(session, account, external_user_id,
                   "Mã không đúng hoặc đã hết hạn. Lấy mã mới trong phần Cấu hình → Báo cáo hằng ngày.",
                   f"report_link_bad:{message_id or now.timestamp()}")
        session.commit()
        return True
    if UNLINK.match(folded):
        recipient = session.execute(select(ReportRecipient).where(
            ReportRecipient.channel_account_id == account.id, ReportRecipient.external_user_id == external_user_id,
            ReportRecipient.is_active.is_(True))).scalars().first()
        if recipient is None:
            return False
        recipient.is_active = False
        _reply(session, account, external_user_id, "Đã ngừng gửi báo cáo hằng ngày.",
               f"report_unlink:{message_id or timeutil.now().timestamp()}")
        session.commit()
        return True
    return False
