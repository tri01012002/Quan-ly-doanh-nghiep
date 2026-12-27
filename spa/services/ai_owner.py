"""The owner's brief: how the business stands this morning, where the month is heading, what needs a decision, what to look
at, and handing any of it to someone with a day to answer by.

Built from the same services as the screens, so a figure here is the figure there. The forecast is plain arithmetic
that can be checked by hand: what was earned so far plus, for each day left, the average of the last eight of that
weekday. With the AI switched on for the owner's brief (ai_config) the model adds a few sentences on the figures; it is
sent no names, and a number it was not given makes the text disappear.
"""

from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, DomainError, InvalidRequest, NotFound
from spa.models import (Branch, Customer, DiscountRequest, KpiTarget, LeaveRequest, Membership, OwnerTask, RefundRequest, SecurityAlert, User)
from spa.models.crm import CustomerMergeRequest
from spa.services import (ai_accounting, ai_config, care, dashboard, inventory, kpi, notifications, permissions, profit)
from spa.tenancy import TenantContext

logger = logging.getLogger("spa.ai")
TZ = "Asia/Ho_Chi_Minh"
WEEKS = 8
vnd = ai_accounting.vnd


# --------------------------------------------------------------------------- forecast


def forecast(daily: dict[date, int], today: date) -> dict | None:
    """Revenue of the month by its end. ``daily``: revenue per day of at least the last weeks. None: too little history."""
    first = today.replace(day=1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    history = {d: daily.get(d, 0) for d in (today - timedelta(days=n) for n in range(1, WEEKS * 7 + 1))}
    begun = min((d for d, v in history.items() if v), default=None)
    if begun is None or (today - begun).days < 14:
        return None
    by_weekday: dict[int, list[int]] = defaultdict(list)
    for d, v in history.items():
        if d >= begun:
            by_weekday[d.weekday()].append(v)
    mean = {w: sum(v) / len(v) for w, v in by_weekday.items()}
    spread = {w: sum((x - mean[w]) ** 2 for x in v) / len(v) for w, v in by_weekday.items()}
    left = [today + timedelta(days=n) for n in range((last - today).days + 1)]
    so_far = sum(v for d, v in daily.items() if first <= d < today)
    # Today counts with whichever is larger: what it already made or what such a day usually makes.
    expected = so_far + sum(max(mean.get(d.weekday(), 0), daily.get(d, 0) if d == today else 0) for d in left)
    margin = math.sqrt(sum(spread.get(d.weekday(), 0) for d in left))
    done = so_far + daily.get(today, 0)

    def rounded(x: float) -> int:
        return int(round(max(x, done) / 100_000) * 100_000)

    return {"month": f"{first:%Y-%m}", "so_far_vnd": done, "expected_vnd": rounded(expected), "low_vnd": rounded(expected - margin),
            "high_vnd": rounded(expected + margin), "days_left": len(left) - 1}


def month_forecast(session: Session, ctx: TenantContext) -> dict | None:
    today, zone = timeutil.local_today(TZ), timeutil.zone(TZ)
    board = dashboard.Board(session, ctx, dashboard.scope(session, ctx, start_day=today - timedelta(days=WEEKS * 7), end_day=today))
    daily: dict[date, int] = defaultdict(int)
    for r in board.work():
        daily[r["at"].astimezone(zone).date()] += r["amount_vnd"]
    return forecast(daily, today)


# --------------------------------------------------------------------------- the brief


def _change(now: int | float | None, before: int | float | None) -> int | None:
    """None too when the month before is so small that a percentage says nothing (the spa had only just started)."""
    change = round((now - before) / before * 100) if now is not None and before else None
    return change if change is None or change <= 300 else None


def _decisions(session: Session, ctx: TenantContext) -> list[dict]:
    def count(model, *extra) -> int:
        query = select(func.count()).select_from(model).where(model.organization_id == ctx.organization_id, model.status == "pending", *extra)
        if hasattr(model, "branch_id"):
            query = query.where(ctx.only(model.branch_id))
        return session.execute(query).scalar_one()

    items = [("refunds.approve", "Yêu cầu hoàn tiền", RefundRequest, "cashier?view=refunds"),
             ("discounts.approve", "Yêu cầu giảm giá", DiscountRequest, "cashier?view=discounts"),
             ("kpi.approve", "Chỉ tiêu KPI", KpiTarget, "dashboard?view=kpi"), ("leave.approve", "Đơn nghỉ phép", LeaveRequest, "leave"),
             ("customers.merge_approve", "Gộp hồ sơ khách trùng", CustomerMergeRequest, "customers")]
    out = [{"title": title, "count": count(model), "link": link} for key, title, model, link in items if permissions.has(session, ctx, key)]
    return [d for d in out if d["count"]]


def _finding(area: str, severity: str, title: str, detail: str, action: str, link: str) -> dict:
    return {"area": area, "severity": severity, "title": title, "detail": detail, "action": action, "link": link}


def _watch(session: Session, ctx: TenantContext, branches: list[Branch], board: dashboard.Board, today: date, first: date) -> list[dict]:
    out = []
    waiting, late = board.value("uncontacted"), board.value("overdue_follow_up")
    if waiting:
        out.append(_finding("Khách hàng", "high" if waiting >= 5 else "medium", f"{waiting} khách mới chưa ai liên hệ",
                            "Khách để lại thông tin trong tháng, chưa có cuộc gọi hay tin nhắn nào.", "Chia cho telesale gọi trong hôm nay", "dashboard?metric=uncontacted"))
    if late:
        out.append(_finding("Khách hàng", "medium", f"{late} khách quá hẹn gọi lại", "Đã hẹn ngày gọi mà chưa gọi.", "Nhắc người phụ trách gọi hết trong ngày", "care"))
    show = board.value("show_up_rate")
    if show is not None and show < 80 and len(board.visits()) >= 20:
        out.append(_finding("Lịch hẹn", "medium", f"Chỉ {show}% khách đến theo lịch".replace(".", ","), "Dưới 80% trong tháng này.",
                            "Bật đợt gọi xác nhận lịch ngày mai", "assistant?view=ai-calls"))
    if permissions.has(session, ctx, "care.view"):
        c = care.tasks(session, ctx)["counts"]
        if c["late"] >= 10:
            out.append(_finding("Chăm sóc", "medium", f"{c['late']} việc chăm sóc quá hạn", f"Trên tổng {c['open']} việc đang mở.", "Giao lại bớt cho người đang rảnh", "care"))
    if permissions.has(session, ctx, "stock.view"):
        for b in branches:
            facts = inventory.report_facts(session, b, today)
            if facts["low_stock"]:
                names = ", ".join(facts["low_stock"][:4]) + ("…" if len(facts["low_stock"]) > 4 else "")
                out.append(_finding("Kho", "medium", f"{b.name}: {len(facts['low_stock'])} vật tư sắp hết", names, "Đặt hàng trong tuần", "stock"))
            if facts["negative_stock"]:
                out.append(_finding("Kho", "high", f"{b.name}: {len(facts['negative_stock'])} vật tư âm kho", ", ".join(facts["negative_stock"][:4]), "Kiểm kê lại", "stock"))
    if permissions.has(session, ctx, "profit.view") and today > first:
        for b in branches:
            try:
                found = profit.report(session, ctx, b.id, first, today)["findings"]
            except DomainError:
                continue
            for f in [f for f in found if f["severity"] == "high"][:3]:
                out.append(_finding(f["area"], "high", f"{b.name}: {f['title']}", f["detail"], (f["actions"] or ["Xem chi tiết"])[0], "profit"))
    if permissions.has(session, ctx, "ai.accounting"):
        books = ai_accounting.checks(session, ctx)
        high = [f for f in books if f["severity"] == "high"]
        if high:
            out.append(_finding("Kế toán", "high", f"{len(high)} việc sổ sách cần xử lý gấp", "; ".join(f["title"] for f in high[:3]), "Giao kế toán xử lý", "assistant?view=books"))
    if permissions.has(session, ctx, "security.view"):
        alerts = session.execute(select(func.count()).select_from(SecurityAlert).where(
            SecurityAlert.organization_id == ctx.organization_id, SecurityAlert.resolved_at.is_(None))).scalar_one()
        if alerts:
            out.append(_finding("Bảo mật", "high", f"{alerts} cảnh báo truy cập chưa xem", "Có người mở hoặc tải dữ liệu nhiều bất thường, hoặc đăng nhập sai nhiều lần.",
                                "Xem và ghi kết luận", "settings/security"))
    out.sort(key=lambda f: f["severity"] != "high")
    return out[:12]


def brief(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "ai.brief")
    ctx = permissions.require(session, ctx, "dashboard.view")
    today = timeutil.local_today(TZ)
    first, yesterday = today.replace(day=1), today - timedelta(days=1)
    before_last = first - timedelta(days=1)
    before_first = before_last.replace(day=1)
    before_same = min(before_first + timedelta(days=(today - first).days), before_last)

    def board(start: date, end: date) -> dashboard.Board:
        return dashboard.Board(session, ctx, dashboard.scope(session, ctx, start_day=start, end_day=end))

    month, before = board(first, today), board(before_first, before_same)
    metrics = ("revenue", "collected", "new_customers", "bookings", "show_up_rate", "conversion_rate")
    figures = []
    enough = before.value("bookings") >= 20 and before.value("new_customers") >= 10
    for m in metrics:
        now, then = month.value(m), before.value(m)
        unit = dashboard.METRICS[m][1]
        figures.append({"metric": m, "label": dashboard.METRICS[m][0], "unit": unit, "value": now, "before": then,
                        "change_pct": _change(now, then) if unit != "pct" else None,
                        "change_points": round(now - then, 1) if unit == "pct" and now is not None and then is not None and enough else None})
    last_day = board(yesterday, yesterday)
    ahead = month_forecast(session, ctx)
    if ahead is not None and permissions.has(session, ctx, "kpi.view"):
        target = next((t for t in kpi.progress(session, ctx, f"{first:%Y-%m}")["targets"] if t["in_force"] and t["metric"] == "revenue"
                       and not t["branch_id"] and not t["department"] and not t["employee_id"]), None)
        if target:
            ahead["target_vnd"] = target["target_value"]
            ahead["gap_vnd"] = max(target["target_value"] - ahead["expected_vnd"], 0)
            ahead["needed_per_day_vnd"] = round(max(target["target_value"] - ahead["so_far_vnd"], 0) / max(ahead["days_left"], 1))
    out = {
        "scope": "Toàn hệ thống" if ctx.branch_ids is None else ", ".join(b.name for b in month.s.branches), "day": today, "month_start": first, "compared_with": {"start": before_first, "end": before_same}, "figures": figures,
        "yesterday": {"day": yesterday, "revenue_vnd": last_day.value("revenue"), "collected_vnd": last_day.value("collected"),
                      "new_customers": last_day.value("new_customers"), "served": last_day.value("served_customers")},
        "forecast": ahead, "decisions": _decisions(session, ctx), "watch": _watch(session, ctx, month.s.branches, month, today, first),
        "comment": None, "can_assign": permissions.has(session, ctx, "ai.assign"),
    }
    out["comment"] = _comment(session, ctx, out)
    return out


class _Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(description="Ba câu tiếng Việt: tình hình, điều đáng lo nhất, việc nên làm hôm nay")


def _comment(session: Session, ctx: TenantContext, out: dict) -> str | None:
    llm = ai_config.llm_for(session, ctx.organization_id, "owner")
    if llm is None:
        return None

    def show(value, unit):
        return "chưa có" if value is None else vnd(value) if unit == "vnd" else f"{value}%" if unit == "pct" else str(value)

    ahead = out["forecast"]
    facts = json.dumps({
        "thang_nay": {f["label"]: show(f["value"], f["unit"]) for f in out["figures"]},
        "cung_ky_thang_truoc": {f["label"]: show(f["before"], f["unit"]) for f in out["figures"]},
        "thay_doi_phan_tram": {f["label"]: f["change_pct"] for f in out["figures"] if f["change_pct"] is not None},
        "du_bao_cuoi_thang": vnd(ahead["expected_vnd"]) if ahead else "chưa đủ dữ liệu",
        "cho_duyet": {d["title"]: d["count"] for d in out["decisions"]},
        # Not the details: they may name a branch's materials or a person.
        "can_xem": [f"{f['area']} ({f['severity']}): {f['action']}" for f in out["watch"]],
    }, ensure_ascii=False)
    try:
        text = llm.generate_structured("Bạn là trợ lý của chủ phòng khám và spa tại Việt Nam. Nhận xét ngắn từ số liệu. Chỉ dùng số có trong dữ liệu, viết y nguyên, "
                                       "không tính thêm số mới, không suy đoán nguyên nhân như thể là sự thật, không nêu tên người.", facts, _Comment).comment
    except Exception as exc:  # noqa: BLE001 - the figures are the brief
        logger.warning("owner comment failed: %s", type(exc).__name__)
        return None
    return ai_config.grounded(text, facts)


# --------------------------------------------------------------------------- handing work out


def people(session: Session, ctx: TenantContext) -> list[dict]:
    """Who can be given work: the owner anybody, a manager the people of their branches."""
    ctx = permissions.require(session, ctx, "ai.assign")
    rows = session.execute(select(User.id, User.full_name, Membership.role, Membership.branch_id).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == ctx.organization_id, User.is_active.is_(True)).order_by(User.full_name)).all()
    return [{"user_id": u, "full_name": n, "role": r} for u, n, r, b in rows
            if ctx.role == "owner" or (r != "owner" and (b is None or ctx.sees_branch(b)))]


def _tasks_out(session: Session, rows: list[OwnerTask]) -> list[dict]:
    ids = {u for t in rows for u in (t.assigned_user_id, t.created_by_user_id)}
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}
    today = timeutil.local_today(TZ)
    return [{"id": t.id, "title": t.title, "detail": t.detail, "link": t.link, "assigned_user_id": t.assigned_user_id, "assigned_name": names.get(t.assigned_user_id),
             "created_by": names.get(t.created_by_user_id), "due_on": t.due_on, "late": t.done_at is None and t.due_on < today, "created_at": t.created_at,
             "done_at": t.done_at, "done_note": t.done_note} for t in rows]


def tasks(session: Session, ctx: TenantContext) -> dict:
    """What was given to me, and what I gave out. The owner sees all of it. Done ones stay for 14 days."""
    recent = (OwnerTask.done_at.is_(None)) | (OwnerTask.done_at > timeutil.now() - timedelta(days=14))
    base = select(OwnerTask).where(OwnerTask.organization_id == ctx.organization_id, recent).order_by(OwnerTask.done_at.is_not(None), OwnerTask.due_on)
    mine = session.execute(base.where(OwnerTask.assigned_user_id == ctx.user_id).limit(100)).scalars().all()
    given = base.where(OwnerTask.assigned_user_id != ctx.user_id)
    if ctx.role != "owner":
        given = given.where(OwnerTask.created_by_user_id == ctx.user_id)
    return {"mine": _tasks_out(session, mine), "given": _tasks_out(session, session.execute(given.limit(200)).scalars().all()),
            "can_assign": permissions.has(session, ctx, "ai.assign")}


def assign(session: Session, ctx: TenantContext, *, title: str, assigned_user_id: str, due_on: date, detail: str | None = None, link: str | None = None) -> dict:
    allowed = {p["user_id"] for p in people(session, ctx)}
    if assigned_user_id not in allowed:
        raise InvalidRequest("This person cannot be given work", code="owner_task_user")
    title = " ".join((title or "").split())
    if not 3 <= len(title) <= 300:
        raise InvalidRequest("Say what has to be done", code="owner_task_title")
    if due_on < timeutil.local_today(TZ):
        raise InvalidRequest("The day is in the past", code="owner_task_day")
    if link and not all(ch.isalnum() or ch in "/?=&-_" for ch in link):
        raise InvalidRequest("Not a screen of this system", code="owner_task_link")
    task = OwnerTask(organization_id=ctx.organization_id, title=title, detail=(detail or "").strip()[:1000] or None, link=link or None,
                     assigned_user_id=assigned_user_id, due_on=due_on, created_by_user_id=ctx.user_id)
    session.add(task)
    notifications.send(session, ctx.organization_id, {assigned_user_id}, "approval", f"Việc được giao: {title}", f"Hạn {due_on:%d/%m/%Y}",
                       link="assistant?view=tasks", skip=ctx.user_id)
    session.commit()
    return _tasks_out(session, [task])[0]


def finish(session: Session, ctx: TenantContext, task_id: str, note: str | None = None) -> dict:
    """Done, by the person it was given to (or whoever gave it), with a word on what came of it."""
    task = session.get(OwnerTask, task_id)
    if task is None or task.organization_id != ctx.organization_id or (ctx.role != "owner" and ctx.user_id not in (task.assigned_user_id, task.created_by_user_id)):
        raise NotFound("Not found", code="owner_task_not_found")
    if task.done_at is not None:
        raise Conflict("Already done", code="owner_task_done")
    task.done_at, task.done_note = timeutil.now(), (note or "").strip()[:1000] or None
    notifications.send(session, ctx.organization_id, {task.created_by_user_id}, "approval", f"Đã xong: {task.title}", task.done_note,
                       link="assistant?view=tasks", skip=ctx.user_id)
    session.commit()
    return _tasks_out(session, [task])[0]
