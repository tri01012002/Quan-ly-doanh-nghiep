"""The management dashboard (contract 2.8, 2.9, 5.4): one set of figures for the whole system, a company, a branch, a
department or a person, over any period, with the list behind every figure.

Money comes from the same rows as the accounting reports (``receivables``), so the dashboard and the books agree.
Every figure is the length or the sum of the rows ``detail`` returns for it. The formulas are written down in
``METRICS``; the owner approves them, and a changed formula shows as waiting for approval (``definitions``).
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    Call,
    CareTask,
    Company,
    Customer,
    CustomerActivity,
    CustomerNote,
    Employee,
    Membership,
    MetricApproval,
    Service,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.models.catalog import SERVICE_CATEGORIES
from spa.models.hr import DEPARTMENTS
from spa.services import companies, customers, permissions, receivables
from spa.tenancy import TenantContext

MAX_DAYS = 366
SHOWED = ("checked_in", "completed")
OPEN_LEADS = ("new", "contacted", "follow_up")
CONTACT_ACTIVITIES = ("call", "message", "visit")
CONTACT_NOTES = ("call", "message", "meeting")

# key -> (label, unit, formula, where the figures come from)
METRICS: dict[str, tuple[str, str, str, str]] = {
    "new_customers": ("Khách hàng mới", "count", "Số hồ sơ khách được tạo trong kỳ, không tính hồ sơ đã xóa hoặc đã gộp",
                      "Khách hàng"),
    "uncontacted": ("Khách mới chưa được chăm sóc", "count",
                    "Khách mới trong kỳ còn ở trạng thái Mới và chưa có cuộc gọi, tin nhắn, lần gặp nào được ghi", "Khách hàng"),
    "overdue_follow_up": ("Khách quá hạn gọi lại", "count",
                          "Khách chưa chốt có ngày hẹn gọi lại trước hôm nay (tính tại thời điểm xem)", "Khách hàng"),
    "bookings": ("Lịch hẹn được đặt", "count", "Số lịch hẹn tạo trong kỳ, không tính lịch giữ chỗ đã hết hạn", "Lịch hẹn"),
    "show_up_rate": ("Tỷ lệ khách đến", "pct", "Lịch khách đã đến ÷ (lịch khách đã đến + lịch khách không đến), theo ngày hẹn "
                     "trong kỳ; lịch hủy và lịch chưa tới giờ không tính", "Lịch hẹn"),
    "conversion_rate": ("Tỷ lệ chuyển đổi", "pct", "Khách mới trong kỳ đã làm ít nhất một dịch vụ (tính tới lúc xem) ÷ khách mới "
                        "trong kỳ", "Khách hàng, Lịch hẹn, Kế hoạch điều trị"),
    "revenue": ("Doanh thu", "vnd", "Tiền dịch vụ đã làm trong kỳ sau giảm giá: lịch hẹn hoàn thành ngoài kế hoạch + dòng kế "
                "hoạch điều trị đã làm", "Báo cáo kế toán (Phải thu phát sinh)"),
    "collected": ("Thực thu", "vnd", "Tiền thu trong kỳ − tiền hoàn trong kỳ, không tính phiếu đã hủy", "Phiếu thu, phiếu hoàn"),
    "debt": ("Công nợ khách hàng", "vnd", "Cộng số còn nợ của từng khách đến hết kỳ: dịch vụ đã làm − tiền đã trả; khách trả trước "
             "không bù cho khách còn nợ", "Báo cáo kế toán"),
    "served_customers": ("Khách đã phục vụ", "count", "Số khách khác nhau có dịch vụ đã làm trong kỳ", "Lịch hẹn, Kế hoạch điều trị"),
    "returning_customers": ("Khách quay lại", "count", "Khách đã phục vụ trong kỳ và đã từng làm dịch vụ vào một ngày trước đó",
                            "Lịch hẹn, Kế hoạch điều trị"),
    "quotes_sent": ("Báo giá đã lập", "count", "Số báo giá lập trong kỳ, không tính gói bán sẵn", "Báo giá"),
    "quote_win_rate": ("Tỷ lệ chốt báo giá", "pct", "Báo giá lập trong kỳ mà khách đã đồng ý ÷ báo giá lập trong kỳ", "Báo giá"),
    "care_on_time_rate": ("Chăm sóc đúng hạn", "pct", "Nhiệm vụ chăm sóc đến hạn trong kỳ làm xong trước hoặc đúng hạn ÷ nhiệm vụ "
                          "đến hạn trong kỳ, không tính nhiệm vụ đã hủy", "Nhiệm vụ chăm sóc"),
}
# Metrics a monthly KPI target may be set for, and whether they can be narrowed to a person or a department.
TARGET_METRICS = ("new_customers", "bookings", "show_up_rate", "conversion_rate", "revenue", "collected",
                  "returning_customers", "quote_win_rate", "care_on_time_rate")
WHOLE_BRANCH_ONLY = ("collected", "debt")


def definitions_hash() -> str:
    return hashlib.sha256(json.dumps(METRICS, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


@dataclass
class Scope:
    """What the figures are about. ``user_ids``: accounts of the chosen people (None: everybody)."""
    branches: list[Branch]
    whole_system: bool
    start_day: date
    end_day: date
    start: datetime
    end: datetime
    employee_ids: set[str] | None = None
    user_ids: set[str] | None = None
    category: str | None = None
    source: str | None = None
    label: str = ""
    branch_ids: list[str] = field(default_factory=list)

    @property
    def by_person(self) -> bool:
        return self.employee_ids is not None

    @property
    def tz(self) -> str:
        return self.branches[0].timezone if self.branches else "Asia/Ho_Chi_Minh"


def scope(session: Session, ctx: TenantContext, *, start_day: date, end_day: date, company_id: str | None = None,
          branch_id: str | None = None, department: str | None = None, employee_id: str | None = None,
          category: str | None = None, source: str | None = None) -> Scope:
    if end_day < start_day or (end_day - start_day).days >= MAX_DAYS:
        raise InvalidRequest("Pick a range of at most a year", code="report_range")
    if category and category not in SERVICE_CATEGORIES:
        raise InvalidRequest("Unknown service group", code="invalid_category")
    if department and department not in DEPARTMENTS:
        raise InvalidRequest("Unknown department", code="invalid_department")
    branches = receivables._branches(session, ctx, branch_id)
    if company_id:
        companies.get(session, ctx, company_id)
        branches = [b for b in branches if b.company_id == company_id]
    tz = branches[0].timezone if branches else "Asia/Ho_Chi_Minh"
    start, end = timeutil.range_bounds(start_day, end_day, tz)
    result = Scope(branches=list(branches), whole_system=not (branch_id or company_id or ctx.branch_ids is not None), start_day=start_day,
                   end_day=end_day, start=start, end=end, category=category, source=source,
                   branch_ids=[b.id for b in branches])
    if employee_id or department:
        query = select(Employee).where(Employee.organization_id == ctx.organization_id)
        if employee_id:
            query = query.where(Employee.id == employee_id)
        if department:
            query = query.where(Employee.department == department)
        people = list(session.execute(query).scalars())
        if employee_id and not people:
            raise NotFound("Employee not found")
        result.employee_ids = {e.id for e in people}
        result.user_ids = {e.user_id for e in people if e.user_id}
    return result


class Board:
    """The rows behind the figures of one scope, each loaded once."""

    def __init__(self, session: Session, ctx: TenantContext, s: Scope):
        self.session, self.ctx, self.s = session, ctx, s
        self._cache: dict = {}

    def _once(self, key: str, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    # -- rows
    def _customers(self, *extra) -> list[Customer]:
        query = select(Customer).where(Customer.organization_id == self.ctx.organization_id,
                                       Customer.deleted_at.is_(None), *extra)
        if self.s.whole_system:
            pass
        elif self.s.branch_ids:
            query = query.where(Customer.branch_id.in_(self.s.branch_ids))
        else:
            return []
        if self.s.user_ids is not None:
            query = query.where(Customer.assigned_user_id.in_(self.s.user_ids))
        if self.s.source:
            query = query.where(Customer.source == self.s.source)
        return list(self.session.execute(query.order_by(Customer.created_at)).scalars())

    def new_customers(self) -> list[Customer]:
        return self._once("new", lambda: self._customers(Customer.created_at >= self.s.start,
                                                         Customer.created_at < self.s.end))

    def uncontacted(self) -> list[Customer]:
        def make():
            waiting = [c for c in self.new_customers() if c.lead_status == "new" and c.last_contacted_at is None]
            done = first_contacts(self.session, [c.id for c in waiting])
            return [c for c in waiting if c.id not in done]
        return self._once("uncontacted", make)

    def overdue_follow_up(self) -> list[Customer]:
        today = timeutil.local_today(self.s.tz)
        now = timeutil.now()

        def late(c: Customer) -> bool:
            return bool((c.next_follow_up_on and c.next_follow_up_on < today) or (c.follow_up_at and c.follow_up_at < now))
        return self._once("overdue", lambda: [c for c in self._customers(
            Customer.lead_status.in_(OPEN_LEADS),
            Customer.next_follow_up_on.is_not(None) | Customer.follow_up_at.is_not(None)) if late(c)])

    def _booking_query(self):
        query = select(Booking).where(Booking.branch_id.in_(self.s.branch_ids))
        if self.s.category:
            query = query.join(Service, Service.id == Booking.service_id).where(Service.category == self.s.category)
        if self.s.source:
            query = query.where(Booking.customer_id.in_(select(Customer.id).where(
                Customer.organization_id == self.ctx.organization_id, Customer.source == self.s.source)))
        return query

    def bookings(self) -> list[Booking]:
        """Made in the period; for a person: the ones they sold (or, without a seller, performed)."""
        def make():
            rows = self.session.execute(self._booking_query().where(
                Booking.created_at >= self.s.start, Booking.created_at < self.s.end,
                Booking.status.notin_(("expired", "held"))).order_by(Booking.created_at)).scalars()
            ids = self.s.employee_ids
            return [b for b in rows if ids is None or (b.sales_employee_id or b.employee_id) in ids]
        return self._once("bookings", make)

    def visits(self) -> list[Booking]:
        """Appointments of the period whose customer came or did not."""
        def make():
            rows = self.session.execute(self._booking_query().where(
                Booking.start_at >= self.s.start, Booking.start_at < self.s.end,
                Booking.status.in_((*SHOWED, "no_show"))).order_by(Booking.start_at)).scalars()
            ids = self.s.employee_ids
            return [b for b in rows if ids is None or b.sales_employee_id in ids or b.employee_id in ids]
        return self._once("visits", make)

    def _work(self, start, end) -> list[dict]:
        rows = receivables._work_rows(self.session, self.s.branch_ids, start, end) if self.s.branch_ids else []
        if self.s.employee_ids is not None:
            rows = [r for r in rows if r["employee_id"] in self.s.employee_ids]
        if self.s.category:
            wanted = {i for i, s in self.services().items() if s.category == self.s.category}
            rows = [r for r in rows if r["service_id"] in wanted]
        if self.s.source:
            sources = self.sources()
            rows = [r for r in rows if sources.get(r["customer_id"]) == self.s.source]
        return rows

    def work(self) -> list[dict]:
        return self._once("work", lambda: self._work(self.s.start, self.s.end))

    def services(self) -> dict[str, Service]:
        return self._once("services", lambda: {s.id: s for s in self.session.execute(select(Service).where(
            Service.organization_id == self.ctx.organization_id)).scalars()})

    def sources(self) -> dict[str, str]:
        return self._once("sources", lambda: dict(self.session.execute(select(Customer.id, Customer.source).where(
            Customer.organization_id == self.ctx.organization_id)).all()))

    def money(self) -> list:
        return self._once("money", lambda: receivables._money_rows(self.session, self.s.branch_ids, self.s.start, self.s.end)
                          if self.s.branch_ids else [])

    def debts(self) -> dict[str, int]:
        def make():
            balance: dict[str, int] = defaultdict(int)
            if self.s.branch_ids:
                for r in receivables._work_rows(self.session, self.s.branch_ids, end=self.s.end):
                    balance[r["customer_id"]] += r["amount_vnd"]
                for p in receivables._money_rows(self.session, self.s.branch_ids, end=self.s.end):
                    balance[p.customer_id] -= receivables._signed(p)
            return {k: v for k, v in balance.items() if v > 0}
        return self._once("debts", make)

    def served(self) -> set[str]:
        return {r["customer_id"] for r in self.work()}

    def returning(self) -> set[str]:
        """Served in the period, and on an earlier day before (any branch, any service)."""
        def make():
            served = self.served()
            if not served:
                return set()
            zone = timeutil.zone(self.s.tz)
            days: dict[str, set] = defaultdict(set)
            all_branches = [i for (i,) in self.session.execute(select(Branch.id).where(
                Branch.organization_id == self.ctx.organization_id))]
            for r in receivables._work_rows(self.session, all_branches, end=self.s.end):
                if r["customer_id"] in served:
                    days[r["customer_id"]].add(r["at"].astimezone(zone).date())
            last = defaultdict(lambda: date.min)
            for r in self.work():
                last[r["customer_id"]] = max(last[r["customer_id"]], r["at"].astimezone(zone).date())
            return {c for c in served if any(d < last[c] for d in days[c])}
        return self._once("returning", make)

    def converted(self) -> set[str]:
        """New customers of the period who have had a service done, up to now."""
        return self._once("converted", lambda: with_work(self.session, [c.id for c in self.new_customers()]))

    def quotes(self) -> list[TreatmentPlan]:
        def make():
            if not self.s.branch_ids:
                return []
            query = select(TreatmentPlan).where(
                TreatmentPlan.branch_id.in_(self.s.branch_ids), TreatmentPlan.package_id.is_(None),
                TreatmentPlan.created_at >= self.s.start, TreatmentPlan.created_at < self.s.end)
            if self.s.user_ids is not None:
                query = query.where(TreatmentPlan.created_by_user_id.in_(self.s.user_ids)
                                    | TreatmentPlan.doctor_employee_id.in_(self.s.employee_ids or {""}))
            if self.s.category:
                query = query.where(TreatmentPlan.id.in_(select(TreatmentPlanItem.plan_id).join(
                    Service, Service.id == TreatmentPlanItem.service_id).where(Service.category == self.s.category)))
            rows = list(self.session.execute(query.order_by(TreatmentPlan.created_at)).scalars())
            if self.s.source:
                sources = self.sources()
                rows = [p for p in rows if sources.get(p.customer_id) == self.s.source]
            return rows
        return self._once("quotes", make)

    def tasks(self) -> list[CareTask]:
        def make():
            query = select(CareTask).where(CareTask.organization_id == self.ctx.organization_id,
                                           CareTask.status != "cancelled", CareTask.due_at >= self.s.start,
                                           CareTask.due_at < min(self.s.end, timeutil.now()))
            if not self.s.whole_system:
                query = query.where(CareTask.branch_id.in_(self.s.branch_ids or [""]))
            if self.s.user_ids is not None:
                query = query.where(CareTask.assigned_user_id.in_(self.s.user_ids))
            return list(self.session.execute(query.order_by(CareTask.due_at)).scalars())
        return self._once("tasks", make)

    # -- figures
    def value(self, metric: str) -> int | float | None:
        if metric in WHOLE_BRANCH_ONLY and (self.s.by_person or self.s.category or self.s.source):
            return None  # money in and debts belong to the customer, not to one person, service group or source
        if metric in ("new_customers", "uncontacted", "overdue_follow_up", "bookings"):
            return len(getattr(self, metric)())
        if metric == "show_up_rate":
            return pct(sum(b.status in SHOWED for b in self.visits()), len(self.visits()))
        if metric == "conversion_rate":
            return pct(len(self.converted()), len(self.new_customers()))
        if metric == "revenue":
            return sum(r["amount_vnd"] for r in self.work())
        if metric == "collected":
            return sum(receivables._signed(p) for p in self.money())
        if metric == "debt":
            return sum(self.debts().values())
        if metric == "served_customers":
            return len(self.served())
        if metric == "returning_customers":
            return len(self.returning())
        if metric == "quotes_sent":
            return len(self.quotes())
        if metric == "quote_win_rate":
            return pct(sum(p.accepted_at is not None for p in self.quotes()), len(self.quotes()))
        if metric == "care_on_time_rate":
            return pct(sum(on_time(t) for t in self.tasks()), len(self.tasks()))
        raise InvalidRequest("Unknown metric", code="unknown_metric")


def on_time(task: CareTask) -> bool:
    return task.status == "done" and task.done_at is not None and task.done_at <= task.due_at


def with_work(session: Session, customer_ids: list[str]) -> set[str]:
    """Which of these customers have had a service done."""
    if not customer_ids:
        return set()
    done = set(session.execute(select(Booking.customer_id).where(
        Booking.customer_id.in_(customer_ids), Booking.status == "completed")).scalars())
    done |= set(session.execute(select(TreatmentPlan.customer_id).join(
        TreatmentPlanItem, TreatmentPlanItem.plan_id == TreatmentPlan.id).where(
        TreatmentPlan.customer_id.in_(customer_ids), TreatmentPlanItem.status == "done")).scalars())
    return done


def first_contacts(session: Session, customer_ids: list[str]) -> dict[str, datetime]:
    """When staff first called, messaged or met each customer (nobody yet: not in the result)."""
    first: dict[str, datetime] = {}
    if not customer_ids:
        return first
    rows = list(session.execute(select(CustomerActivity.customer_id, CustomerActivity.created_at).where(
        CustomerActivity.customer_id.in_(customer_ids), CustomerActivity.kind.in_(CONTACT_ACTIVITIES))).all())
    rows += session.execute(select(CustomerNote.customer_id, CustomerNote.created_at).where(
        CustomerNote.customer_id.in_(customer_ids), CustomerNote.kind.in_(CONTACT_NOTES),
        CustomerNote.author_user_id.is_not(None))).all()
    rows += session.execute(select(Call.customer_id, Call.started_at).where(
        Call.customer_id.in_(customer_ids), Call.started_at.is_not(None),
        (Call.direction == "outbound") | Call.answered_at.is_not(None))).all()
    for customer_id, at in rows:
        if customer_id not in first or at < first[customer_id]:
            first[customer_id] = at
    return first


# --------------------------------------------------------------------------- the page


def _bucket(moment: datetime, tz: str, group: str) -> str:
    day = moment.astimezone(timeutil.zone(tz)).date()
    if group == "week":
        return (day - timedelta(days=day.weekday())).isoformat()
    return day.strftime("%Y-%m") if group == "month" else day.isoformat()


def _group(days: int) -> str:
    return "day" if days <= 31 else "week" if days <= 120 else "month"


def series(board: Board, group: str | None = None) -> dict:
    """New customers, bookings, customers who came and revenue per day, week (its Monday) or month."""
    s = board.s
    group = group or _group((s.end_day - s.start_day).days + 1)
    if group not in ("day", "week", "month"):
        raise InvalidRequest("Group by day, week or month", code="invalid_group")
    rows: dict[str, dict] = {}
    day = s.start_day
    while day <= s.end_day:
        key = (day - timedelta(days=day.weekday())).isoformat() if group == "week" \
            else day.strftime("%Y-%m") if group == "month" else day.isoformat()
        rows.setdefault(key, {"period": key, "new_customers": 0, "bookings": 0, "showed_up": 0, "revenue_vnd": 0})
        day += timedelta(days=1)
    for c in board.new_customers():
        rows[_bucket(c.created_at, s.tz, group)]["new_customers"] += 1
    for b in board.bookings():
        rows[_bucket(b.created_at, s.tz, group)]["bookings"] += 1
    for b in board.visits():
        rows[_bucket(b.start_at, s.tz, group)]["showed_up"] += b.status in SHOWED
    for r in board.work():
        rows[_bucket(r["at"], s.tz, group)]["revenue_vnd"] += r["amount_vnd"]
    return {"group": group, "rows": list(rows.values())}


def _split(board: Board, key_of_customer, key_of_booking, key_of_work) -> dict:
    """New customers, how many became customers, bookings, revenue, per key."""
    table: dict = defaultdict(lambda: {"new_customers": 0, "converted": 0, "bookings": 0, "showed_up": 0, "no_show": 0,
                                       "services": 0, "revenue_vnd": 0})
    converted = board.converted()
    for c in board.new_customers():
        row = table[key_of_customer(c)]
        row["new_customers"] += 1
        row["converted"] += c.id in converted
    for b in board.bookings():
        table[key_of_booking(b)]["bookings"] += 1
    for b in board.visits():
        table[key_of_booking(b)]["showed_up" if b.status in SHOWED else "no_show"] += 1
    for r in board.work():
        row = table[key_of_work(r)]
        row["services"] += 1
        row["revenue_vnd"] += r["amount_vnd"]
    for row in table.values():
        row["conversion_rate_pct"] = pct(row["converted"], row["new_customers"])
        row["show_up_rate_pct"] = pct(row["showed_up"], row["showed_up"] + row["no_show"])
    return table


def overview(session: Session, ctx: TenantContext, *, group: str | None = None, **filters) -> dict:
    ctx = permissions.require(session, ctx, "dashboard.view")
    s = scope(session, ctx, **filters)
    board = Board(session, ctx, s)
    people = {e.id: e for e in session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id)).scalars()}
    of_user = {e.user_id: e.id for e in people.values() if e.user_id}
    branch_of = {b.id: b for b in s.branches}
    sources = board.sources()
    services = board.services()

    by_source = _split(board, lambda c: c.source, lambda b: sources.get(b.customer_id, "other"),
                       lambda r: sources.get(r["customer_id"], "other"))
    by_branch = _split(board, lambda c: c.branch_id, lambda b: b.branch_id, lambda r: r["branch_id"])
    by_person = _split(board, lambda c: of_user.get(c.assigned_user_id), lambda b: b.sales_employee_id or b.employee_id,
                       lambda r: r["employee_id"])
    departments: dict = defaultdict(lambda: {"people": 0, "new_customers": 0, "converted": 0, "bookings": 0, "showed_up": 0,
                                             "no_show": 0, "services": 0, "revenue_vnd": 0})
    for employee_id, row in by_person.items():
        target = departments[people[employee_id].department if employee_id in people else None]
        target["people"] += 1 if employee_id in people else 0
        for key in ("new_customers", "converted", "bookings", "showed_up", "no_show", "services", "revenue_vnd"):
            target[key] += row[key]
    for row in departments.values():
        row["conversion_rate_pct"] = pct(row["converted"], row["new_customers"])
        row["show_up_rate_pct"] = pct(row["showed_up"], row["showed_up"] + row["no_show"])
    by_service: dict = defaultdict(lambda: {"services": 0, "customers": set(), "revenue_vnd": 0})
    for r in board.work():
        row = by_service[r["service_id"]]
        row["services"] += 1
        row["customers"].add(r["customer_id"])
        row["revenue_vnd"] += r["amount_vnd"]
    categories: dict = defaultdict(lambda: {"services": 0, "revenue_vnd": 0})
    for service_id, row in by_service.items():
        category = services[service_id].category if service_id in services else "other"
        categories[category]["services"] += row["services"]
        categories[category]["revenue_vnd"] += row["revenue_vnd"]
    lost: dict[str, int] = defaultdict(int)
    for c in board.new_customers():
        if c.lead_status == "declined":
            lost[(c.lost_reason or "").strip() or "Chưa ghi lý do"] += 1

    def ranked(rows: list[dict], *keys: str) -> list[dict]:
        return sorted(rows, key=lambda r: tuple(-(r[k] or 0) for k in keys))

    company_names = dict(session.execute(select(Company.id, Company.name).where(
        Company.organization_id == ctx.organization_id)).all())
    return {
        "start_day": s.start_day, "end_day": s.end_day, "generated_at": timeutil.now(),
        "branches": [{"id": b.id, "name": b.name, "company_id": b.company_id} for b in s.branches],
        "metrics": {key: board.value(key) for key in METRICS},
        "series": series(board, group),
        "by_source": ranked([{"source": k, **v} for k, v in by_source.items()], "new_customers", "revenue_vnd"),
        "by_branch": ranked([{"branch_id": k, "name": branch_of[k].name if k in branch_of else "Chưa gắn chi nhánh",
                              "company": company_names.get(branch_of[k].company_id) if k in branch_of else None, **v}
                             for k, v in by_branch.items()], "revenue_vnd", "new_customers"),
        "by_department": ranked([{"department": k, **v} for k, v in departments.items()], "revenue_vnd", "bookings"),
        "by_employee": ranked([{"employee_id": k, "full_name": people[k].full_name if k in people else "Chưa gắn nhân viên",
                                "department": people[k].department if k in people else None, **v}
                               for k, v in by_person.items()], "revenue_vnd", "bookings", "new_customers"),
        "by_service": ranked([{"service_id": k, "name": services[k].name if k in services else "?",
                               "category": services[k].category if k in services else None, "services": v["services"],
                               "customers": len(v["customers"]), "revenue_vnd": v["revenue_vnd"]}
                              for k, v in by_service.items()], "revenue_vnd"),
        "by_category": ranked([{"category": k, **v} for k, v in categories.items()], "revenue_vnd"),
        "lost_reasons": sorted(({"reason": k, "customers": v} for k, v in lost.items()), key=lambda r: -r["customers"]),
        "consulting": consulting(session, board),
    }


def consulting(session: Session, board: Board) -> list[dict]:
    """Quotes of the period per person who wrote them: how many, agreed, their value."""
    plans = board.quotes()
    amounts: dict[str, int] = defaultdict(int)
    if plans:
        for item in session.execute(select(TreatmentPlanItem).where(
                TreatmentPlanItem.plan_id.in_([p.id for p in plans]), TreatmentPlanItem.status != "cancelled")).scalars():
            amounts[item.plan_id] += item.amount_vnd
    table: dict = defaultdict(lambda: {"quotes": 0, "accepted": 0, "value_vnd": 0, "accepted_vnd": 0})
    for p in plans:
        row = table[p.created_by_user_id]
        row["quotes"] += 1
        row["value_vnd"] += amounts[p.id]
        if p.accepted_at is not None:
            row["accepted"] += 1
            row["accepted_vnd"] += amounts[p.id]
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_([k for k in table if k]))).all())
    return sorted(({"user_id": k, "full_name": names.get(k, "Hệ thống"), **v, "win_rate_pct": pct(v["accepted"], v["quotes"])}
                   for k, v in table.items()), key=lambda r: -r["accepted_vnd"])


# --------------------------------------------------------------------------- the list behind a figure


DETAIL_LIMIT = 1000


def detail(session: Session, ctx: TenantContext, metric: str, **filters) -> dict:
    """The rows a figure is made of. ``value`` is the figure; for rates ``counted`` marks the numerator."""
    ctx = permissions.require(session, ctx, "dashboard.view")
    if metric not in METRICS:
        raise InvalidRequest("Unknown metric", code="unknown_metric")
    board = Board(session, ctx, scope(session, ctx, **filters))
    value = board.value(metric)
    rows: list[dict] = []
    if value is not None or metric not in WHOLE_BRANCH_ONLY:
        rows = _detail_rows(session, board, metric)
    names = customers.names(session, ctx, [r["customer_id"] for r in rows])
    for r in rows:
        r["customer_name"] = names.get(r["customer_id"])
        if r["customer_name"] == customers.HIDDEN_NAME:
            r["customer_id"] = None  # nothing to open
            if metric == "care_on_time_rate":
                r["text"] = r["text"].rpartition(" · ")[2]  # the task's title has the name in it
    label, unit, formula, origin = METRICS[metric]
    return {"metric": metric, "label": label, "unit": unit, "formula": formula, "source": origin, "value": value,
            "total": len(rows), "counted": sum(r["counted"] for r in rows), "rows": rows[:DETAIL_LIMIT]}


def _detail_rows(session: Session, board: Board, metric: str) -> list[dict]:
    services = board.services()

    def row(customer_id, at, text, *, amount=None, counted=True):
        return {"customer_id": customer_id, "at": at, "text": text, "amount_vnd": amount, "counted": bool(counted)}

    def booking_text(b: Booking) -> str:
        return services[b.service_id].name if b.service_id in services else "?"

    if metric in ("new_customers", "uncontacted", "overdue_follow_up"):
        return [row(c.id, c.created_at, c.interest or "") for c in getattr(board, metric)()]
    if metric == "conversion_rate":
        done = board.converted()
        return [row(c.id, c.created_at, "Đã làm dịch vụ" if c.id in done else "Chưa làm dịch vụ", counted=c.id in done)
                for c in board.new_customers()]
    if metric == "bookings":
        return [row(b.customer_id, b.created_at, booking_text(b)) for b in board.bookings()]
    if metric == "show_up_rate":
        return [row(b.customer_id, b.start_at, booking_text(b) + (" · đã đến" if b.status in SHOWED else " · không đến"),
                    counted=b.status in SHOWED) for b in board.visits()]
    if metric == "revenue":
        return [row(r["customer_id"], r["at"], (services[r["service_id"]].name if r["service_id"] in services else "?")
                    + (f" · {r['plan_title']}" if r.get("plan_title") else ""), amount=r["amount_vnd"]) for r in board.work()]
    if metric == "collected":
        return [row(p.customer_id, p.received_at, p.receipt_no, amount=receivables._signed(p)) for p in board.money()]
    if metric == "debt":
        return [row(c, None, "Còn nợ", amount=v) for c, v in sorted(board.debts().items(), key=lambda x: -x[1])]
    if metric in ("served_customers", "returning_customers"):
        chosen = board.served() if metric == "served_customers" else board.returning()
        last: dict[str, dict] = {}
        for r in board.work():
            if r["customer_id"] in chosen and (r["customer_id"] not in last or r["at"] > last[r["customer_id"]]["at"]):
                last[r["customer_id"]] = r
        return [row(c, r["at"], services[r["service_id"]].name if r["service_id"] in services else "?") for c, r in last.items()]
    if metric in ("quotes_sent", "quote_win_rate"):
        return [row(p.customer_id, p.created_at, p.title + (" · đã chốt" if p.accepted_at else ""),
                    counted=metric == "quotes_sent" or p.accepted_at is not None) for p in board.quotes()]
    return [row(t.customer_id, t.due_at, t.title + (" · đúng hạn" if on_time(t) else " · trễ hoặc chưa làm"),
                counted=on_time(t)) for t in board.tasks()]


# --------------------------------------------------------------------------- telesales (contract 5.4)


def telesales(session: Session, ctx: TenantContext, **filters) -> dict:
    """Per person who works leads: customers given to them in the period, contacted, calls and their result, bookings,
    customers who came, converted, revenue; the same per department, branch and source. The customers followed are
    the new ones of the period; what they booked and paid counts up to now. Staff without the right see their own."""
    everyone = permissions.has(session, ctx, "dashboard.view") or permissions.people(session, ctx, "care").everyone
    permissions.require(session, ctx, "dashboard.view", "care.view")
    if not everyone:
        filters["employee_id"] = None
        filters["department"] = None
        only = ctx.user_id
    else:
        only = None
    s = scope(session, ctx, **filters)
    if only:
        s.user_ids = {only}
        s.employee_ids = {ctx.employee_id} if ctx.employee_id else set()
    board = Board(session, ctx, s)
    cohort = board.new_customers()
    ids = [c.id for c in cohort]
    # Reached: they answered, or their status moved on. Contacted: reached, or somebody tried.
    reached = {c.id for c in cohort if c.last_contacted_at is not None or c.lead_status != "new"}
    contacted = set(first_contacts(session, ids)) | reached
    booked, showed = set(), set()
    if ids:
        for customer_id, status in session.execute(select(Booking.customer_id, Booking.status).where(
                Booking.customer_id.in_(ids), Booking.status.notin_(("expired", "held")))):
            booked.add(customer_id)
            if status in SHOWED:
                showed.add(customer_id)
    converted = board.converted()
    revenue: dict[str, int] = defaultdict(int)
    if ids:
        every = [i for (i,) in session.execute(select(Branch.id).where(Branch.organization_id == ctx.organization_id))]
        wanted = set(ids)
        for r in receivables._work_rows(session, every, start=s.start):
            if r["customer_id"] in wanted:
                revenue[r["customer_id"]] += r["amount_vnd"]

    def blank() -> dict:
        return {"assigned": 0, "contacted": 0, "reached": 0, "booked": 0, "showed_up": 0, "converted": 0, "revenue_vnd": 0,
                "calls": 0, "calls_answered": 0, "talk_seconds": 0, "calls_noted": 0}

    users = {u: (name, role, employee_id, department, branch_id) for u, name, role, employee_id, department, branch_id in
             session.execute(select(User.id, User.full_name, Membership.role, Employee.id, Employee.department, Employee.branch_id)
                             .join(Membership, Membership.user_id == User.id)
                             .outerjoin(Employee, (Employee.user_id == User.id)
                                        & (Employee.organization_id == Membership.organization_id))
                             .where(Membership.organization_id == ctx.organization_id))}
    branch_names = {b.id: b.name for b in s.branches}
    person, branch, source = defaultdict(blank), defaultdict(blank), defaultdict(blank)
    for c in cohort:
        for table, key in ((person, c.assigned_user_id), (branch, c.branch_id), (source, c.source)):
            row = table[key]
            row["assigned"] += 1
            row["contacted"] += c.id in contacted
            row["reached"] += c.id in reached
            row["booked"] += c.id in booked
            row["showed_up"] += c.id in showed
            row["converted"] += c.id in converted
            row["revenue_vnd"] += revenue[c.id]
    # Calls of the period: the call centre's, and the ones staff wrote down themselves.
    user_of = {row[2]: user_id for user_id, row in users.items() if row[2]}
    calls = select(Call).where(Call.organization_id == ctx.organization_id, Call.started_at >= s.start, Call.started_at < s.end,
                               Call.direction == "outbound")
    if not s.whole_system:
        calls = calls.where(Call.branch_id.in_(s.branch_ids or [""]))
    zone = timeutil.zone(s.tz)
    called = set()  # a call the call centre recorded is not counted again from the task closed after it
    for call in session.execute(calls).scalars():
        called.add((call.customer_id, call.started_at.astimezone(zone).date()))
        user_id = user_of.get(call.employee_id)
        if s.user_ids is not None and user_id not in s.user_ids:
            continue
        for table, key in ((person, user_id), (branch, call.branch_id)):
            table[key]["calls"] += 1
            table[key]["calls_answered"] += call.outcome == "answered"
            table[key]["talk_seconds"] += call.talk_seconds or 0
    tasks = select(CareTask).where(CareTask.organization_id == ctx.organization_id, CareTask.status == "done",
                                   CareTask.done_at >= s.start, CareTask.done_at < s.end, CareTask.result.is_not(None),
                                   CareTask.done_by_user_id.is_not(None))
    if not s.whole_system:
        tasks = tasks.where(CareTask.branch_id.in_(s.branch_ids or [""]))
    if s.user_ids is not None:
        tasks = tasks.where(CareTask.done_by_user_id.in_(s.user_ids))
    results: dict[str, int] = defaultdict(int)
    for task in session.execute(tasks).scalars():
        results[task.result] += 1
        if (task.customer_id, task.done_at.astimezone(zone).date()) in called:
            continue
        for table, key in ((person, task.done_by_user_id), (branch, task.branch_id)):
            table[key]["calls"] += 1
            table[key]["calls_answered"] += task.result not in ("no_answer", "wrong_number")

    # Calls written on the customer page without a task: counted apart, because nobody chose a result for them.
    closed = defaultdict(list)
    for task in session.execute(select(CareTask.customer_id, CareTask.done_at).where(
            CareTask.organization_id == ctx.organization_id, CareTask.done_at >= s.start, CareTask.done_at < s.end)):
        closed[task.customer_id].append(task.done_at)
    noted = [(r.user_id, r.customer_id, r.created_at) for r in session.execute(select(
        CustomerActivity.user_id, CustomerActivity.customer_id, CustomerActivity.created_at).where(
        CustomerActivity.organization_id == ctx.organization_id, CustomerActivity.kind == "call",
        CustomerActivity.user_id.is_not(None), CustomerActivity.created_at >= s.start, CustomerActivity.created_at < s.end))]
    noted = [r for r in noted if not any(abs((r[2] - at).total_seconds()) < 5 for at in closed[r[1]])]
    noted += [(r.author_user_id, r.customer_id, r.created_at) for r in session.execute(select(
        CustomerNote.author_user_id, CustomerNote.customer_id, CustomerNote.created_at).where(
        CustomerNote.organization_id == ctx.organization_id, CustomerNote.kind == "call",
        CustomerNote.author_user_id.is_not(None), CustomerNote.created_at >= s.start, CustomerNote.created_at < s.end))]
    for user_id, _customer_id, _at in noted:
        if s.user_ids is not None and user_id not in s.user_ids:
            continue
        if not s.whole_system and s.user_ids is None and users.get(user_id, (None,) * 5)[4] not in s.branch_ids:
            continue
        person[user_id]["calls_noted"] += 1

    def finish(row: dict) -> dict:
        return {**row, "contact_rate_pct": pct(row["reached"], row["contacted"]),
                "answer_rate_pct": pct(row["calls_answered"], row["calls"]),
                "booking_rate_pct": pct(row["booked"], row["reached"]),
                "show_up_rate_pct": pct(row["showed_up"], row["booked"]),
                "conversion_rate_pct": pct(row["converted"], row["assigned"])}

    def total(rows) -> dict:
        out = blank()
        for row in rows:
            for key in out:
                out[key] += row[key]
        return out

    groups: dict = defaultdict(list)
    for user_id, row in person.items():
        groups[users[user_id][3] if user_id in users else None].append(row)
    order = lambda r: (-r["assigned"], -r["calls"])  # noqa: E731
    return {
        "start_day": s.start_day, "end_day": s.end_day, "own_only": only is not None,
        "totals": finish(total(person.values())), "results": dict(results),
        "people": sorted(({"user_id": k, "full_name": users[k][0] if k in users else "Chưa giao cho ai",
                           "role": users[k][1] if k in users else None, "department": users[k][3] if k in users else None,
                           **finish(v)} for k, v in person.items()), key=order),
        "departments": sorted(({"department": k, "people": len(v), **finish(total(v))} for k, v in groups.items()), key=order),
        "branches": sorted(({"branch_id": k, "name": branch_names.get(k, "Chưa gắn chi nhánh"), **finish(v)}
                            for k, v in branch.items()), key=order),
        "sources": sorted(({"source": k, **finish(v)} for k, v in source.items()), key=order),
    }


# --------------------------------------------------------------------------- definitions and their approval


def definitions(session: Session, ctx: TenantContext) -> dict:
    """What every figure means, and whether the owner approved these formulas (contract 2.9: formulas do not change
    without approval)."""
    ctx = permissions.require(session, ctx, "metrics.view")
    approvals = list(session.execute(select(MetricApproval).where(MetricApproval.organization_id == ctx.organization_id)
                                     .order_by(MetricApproval.version.desc())).scalars())
    names = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({a.approved_by_user_id for a in approvals if a.approved_by_user_id}))).all()) if approvals else {}
    current = definitions_hash()
    return {
        "metrics": [{"key": k, "label": v[0], "unit": v[1], "formula": v[2], "source": v[3], "can_target": k in TARGET_METRICS}
                    for k, v in METRICS.items()],
        "approved": bool(approvals) and approvals[0].definitions_hash == current,
        "changed_since_approval": bool(approvals) and approvals[0].definitions_hash != current,
        "history": [{"version": a.version, "approved_by": names.get(a.approved_by_user_id), "approved_at": a.approved_at,
                     "note": a.note, "current": a.definitions_hash == current} for a in approvals],
    }


def approve_definitions(session: Session, ctx: TenantContext, note: str | None = None) -> dict:
    ctx = permissions.require(session, ctx, "metrics.approve")
    state = definitions(session, ctx)
    if not state["approved"]:
        session.add(MetricApproval(organization_id=ctx.organization_id, definitions_hash=definitions_hash(),
                                   version=(state["history"][0]["version"] + 1) if state["history"] else 1,
                                   note=(note or "").strip()[:500] or None, approved_by_user_id=ctx.user_id))
        session.commit()
    return definitions(session, ctx)
