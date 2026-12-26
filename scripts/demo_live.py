"""Demo data that keeps moving: every day brings new visits, payments, invoices, stock, expenses, punches and leave.

    python scripts/demo_live.py                # beside the API: looks every minute at what is due by now
    python scripts/demo_live.py --once         # catch up to now and stop

Only for made-up data. It refuses to run unless DEMO_LIVE=true is set, ENVIRONMENT is "development" and the database is
the one of scripts/seed_demo.py (owner owner@spa.demo, one organization): it never touches a real spa.

How: each day of each branch has a plan worked out from the date, so a second run (or a restart) finds what is already
there and adds nothing twice. Everything goes through the services the screens use, at the time it is supposed to have
happened. After days switched off, the missing days are played back in order. It handles only the bookings it made and
those of the seed: what a tester books, moves, cancels or pays by hand is left to them.
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import sys
import time as clock_time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, or_, select, update  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.config import settings  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.errors import DomainError  # noqa: E402
from spa.models import (  # noqa: E402
    Attendance, AttendanceDevice, AutomationRun, Booking, Branch, CashClosing, Customer, DevicePunch, DeviceUser, Employee, EmployeePay,
    EmployeeSkill, Expense, GoodsReceipt, Invoice, LeaveRequest, Material, Membership, Organization, Payment, RecurringExpense, Service,
    Shift, StaffNotification, Supplier, TreatmentPlanItem, User,
)
from spa.services import (  # noqa: E402
    assignments, attendance, auto_invoices, automation, bookings, customers, devices, employees, expenses, finance, inventory,
    leave, payroll, shifts,
)
from spa.tenancy import TenantContext, resolve_context  # noqa: E402

logger = logging.getLogger("demo_live")
KEY = "demo_live"  # one line a day in Tự động hóa > Nhật ký, and how far the data goes
OWNER_EMAIL = "owner@spa.demo"
PHONES = "0900"  # customers made here: 0900 xxx xxx, a range the seeds do not use
AHEAD = 28  # days of shifts planned ahead
BOOK_AHEAD = 3
STEP = timedelta(minutes=30)

# Usual week per employee code: hours of the day, and the weekly day off (0 = Monday).
WEEK = {
    "KTV01": ([(9, 18)], 0), "KTV02": ([(12, 21)], 1), "KTV03": ([(9, 17)], 2), "BS01": ([(8, 12), (14, 19)], 6),
    "LT01": ([(8, 17)], 6), "TS01": ([(9, 18)], 6), "KT01": ([(8, 17)], 6), "PT01": ([(8, 17)], 6),
    "BS02": ([(8, 17)], 6), "BS03": ([(10, 19)], 2), "LT02": ([(8, 17)], 6), "PT02": ([(9, 18)], 6),
}
PINS = {"TS01": "6", "KT01": "7", "PT01": "8", "BS02": "21", "LT02": "22", "BS03": "23", "PT02": "24"}
# Who looks after a new customer: staff only see their own. None: free, for the manager to give out.
IN_CHARGE = ["receptionist"] * 4 + ["telesale"] * 3 + ["marketing"] + [None] * 2
APEC_STAFF = [("BS03", "BS. Thư", "doctor"), ("PT02", "Phụ tá Nhi", "assistant")]
APEC_PAY = {"BS02": (28_000_000, 2_000_000, 20_000_000), "BS03": (26_000_000, 2_000_000, 18_000_000),
            "LT02": (8_000_000, 500_000, 5_500_000), "PT02": (7_500_000, 500_000, 5_500_000)}
APEC_COSTS = [("Thuê mặt bằng APEC", "rent", 18_000_000, 5), ("Internet APEC", "utilities", 450_000, 10),
              ("Tiền điện APEC", "utilities", 3_200_000, 20)]
# How often each service is asked for. Implants and braces are sold as treatment plans, not walk-ins.
WEIGHTS = {"FACIAL": 4, "MASSAGE": 4, "TRILIEU": 3, "LASER": 2, "SCALE": 6, "FILLING": 4, "WHITEN": 2, "CTSCAN": 1.5, "CROWN": 1}
COSTS = {"GANG": 2_500, "KHAU": 800, "TE": 18_000, "COMP": 395_000, "ETCH": 250_000, "CHI": 45_000, "MAC": 1_200_000,
         "SERUM": 320_000, "GEL": 150_000}
PETTY = [("supplies", "Nước uống, khăn giấy khu chờ", 120, 260), ("supplies", "Giặt khăn và ga giường", 150, 320),
         ("supplies", "Văn phòng phẩm quầy lễ tân", 60, 180), ("maintenance", "Thay bóng đèn, sửa vặt", 90, 400),
         ("other", "Hoa tươi và trái cây quầy lễ tân", 100, 250)]
LEAVE_REASONS = ["Việc gia đình", "Đưa con đi khám", "Về quê", "Khám sức khỏe định kỳ", "Đi đám cưới"]
SOURCES = ["facebook"] * 5 + ["zalo"] * 3 + ["google"] * 2 + ["referral"] * 2 + ["walk_in", "tiktok", "website"]
CHANNELS = ["phone"] * 4 + ["messenger"] * 3 + ["zalo"] * 2 + ["walk_in"] * 2 + ["website"]
FAMILY = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý"]
MIDDLE = ["Thị", "Minh", "Thanh", "Ngọc", "Thu", "Bảo", "Gia", "Hoài", "Khánh", "Phương", "Quốc", "Đức", "Kim", "Hải"]
GIVEN = ["An", "Bình", "Châu", "Dung", "Giang", "Hà", "Hạnh", "Hiếu", "Hoa", "Hùng", "Khoa", "Lan", "Linh", "Long", "Mai", "My",
         "Nam", "Nga", "Nhi", "Như", "Phúc", "Quân", "Quỳnh", "Sơn", "Tâm", "Thảo", "Trang", "Trinh", "Tú", "Uyên", "Vy", "Yến"]


@dataclass(frozen=True)
class Visit:
    """One planned visit of a day; ``key`` is its booking's idempotency key."""

    key: str
    employee_id: str | None  # None: the customer said anyone will do
    service_id: str
    start: datetime
    made: datetime  # when it was booked
    channel: str


@contextmanager
def clock_at(when: datetime):
    """Do something as if it were ``when``."""
    previous = timeutil._clock
    timeutil.set_clock(lambda: when)
    try:
        yield
    finally:
        timeutil.set_clock(previous)


def demo_owner(session) -> TenantContext | None:
    """The owner of the demo spa, or None when this database is anything else."""
    owner = session.execute(select(User).where(User.email == OWNER_EMAIL)).scalar_one_or_none()
    if owner is None or session.execute(select(func.count(Organization.id))).scalar_one() != 1:
        return None
    return resolve_context(session, owner.id, None)


def allowed() -> bool:
    return os.environ.get("DEMO_LIVE", "").lower() == "true" and settings.ENVIRONMENT == "development"


class Live:
    def __init__(self, session, owner: TenantContext, *, only_visits: bool = False, branch_ids: list[str] | None = None,
                 refused: set | None = None) -> None:
        self.session, self.owner, self.begun = session, owner, timeutil.now()
        # only_visits: past visits for a new demo database, whose money and stock the seeds after it work out.
        self.only_visits = only_visits
        query = select(Branch).where(Branch.organization_id == owner.organization_id, Branch.is_active.is_(True),
                                     Branch.deleted_at.is_(None))
        if branch_ids:
            query = query.where(Branch.id.in_(branch_ids))
        self.branches = session.execute(query.order_by(Branch.created_at)).scalars().all()
        self.services = {s.id: s for s in session.execute(select(Service).where(
            Service.organization_id == owner.organization_id, Service.is_active.is_(True))).scalars()}
        self.staff = {e.id: e for e in session.execute(select(Employee).where(
            Employee.organization_id == owner.organization_id, Employee.is_active.is_(True))).scalars()}
        self.users = {role: {} for role in ("cashier", "receptionist")}
        for role in self.users:
            for m in session.execute(select(Membership).where(Membership.organization_id == owner.organization_id,
                                                              Membership.role == role, Membership.status == "active")).scalars():
                self.users[role].setdefault(m.branch_id, resolve_context(session, m.user_id, owner.organization_id))
        # What a rule refused (a taken hour, a closed month): not tried again.
        self.refused: set = refused if refused is not None else set()
        self._plans: dict = {}

    # ------------------------------------------------------------------ helpers

    def _rng(self, *what) -> random.Random:
        return random.Random("|".join(str(w) for w in what))

    def _at(self, branch: Branch, day: date, hour: int, minute: int = 0) -> datetime:
        return (datetime.combine(day, time(0), timeutil.zone(branch.timezone)) + timedelta(hours=hour, minutes=minute)).astimezone(UTC)

    def _who(self, role: str, branch: Branch) -> TenantContext:
        return self.users[role].get(branch.id) or self.owner

    def _by_code(self, branch: Branch, department: str) -> str | None:
        return next((e.id for e in sorted(self.staff.values(), key=lambda e: e.code)
                     if e.branch_id == branch.id and e.department == department), None)

    # ------------------------------------------------------------------ shifts

    def ensure_shifts(self, branch: Branch, first: date, last: date, *, departments: tuple[str, ...] | None = None) -> list[Shift]:
        """The usual week for everyone, where nothing was ever planned (a cancelled shift stays cancelled)."""
        start, end = timeutil.range_bounds(first, last, branch.timezone)
        zone = timeutil.zone(branch.timezone)
        people = [e for e in self.staff.values() if e.branch_id == branch.id and e.code in WEEK
                  and (departments is None or e.department in departments)]
        planned = {(s.employee_id, s.start_at.astimezone(zone).date()) for s in self.session.execute(select(Shift).where(
            Shift.branch_id == branch.id, Shift.start_at >= start, Shift.start_at < end)).scalars()}
        off = leave.approved_days(self.session, branch.id, first, last)
        items = []
        for n in range((last - first).days + 1):
            day = first + timedelta(days=n)
            for e in people:
                hours, day_off = WEEK[e.code]
                if day.weekday() != day_off and (e.id, day) not in planned and day not in off.get(e.id, {}):
                    items += [{"employee_id": e.id, "start_at": self._at(branch, day, a), "end_at": self._at(branch, day, b)}
                              for a, b in hours]
        return shifts.create_shifts(self.session, self.owner, items) if items else []

    def first_shifts(self, branch: Branch, start: date, today: date) -> date:
        """The first of this month, or of the month before when nobody worked then: its pay is the one to close next."""
        month = today.replace(day=1)
        before = (month - timedelta(days=1)).replace(day=1)
        since, until = timeutil.range_bounds(before, month - timedelta(days=1), branch.timezone)
        worked = self.session.execute(select(Shift.id).where(Shift.branch_id == branch.id, Shift.start_at >= since,
                                                             Shift.start_at < until)).first()
        return min(start, month if worked else before)

    def attend(self, planned: list[Shift], until: datetime) -> None:
        """Check-ins for past shifts added in one go, a few of them late."""
        for shift in planned:
            if shift.end_at > until:
                continue
            rng = self._rng("attend", self.staff[shift.employee_id].code, shift.start_at)
            if rng.random() < 0.02:
                continue  # a day missed
            arrive = shift.start_at + timedelta(minutes=rng.choice([-12, -8, -5, -3, -1, 1, 3, 9, 14]))
            self.session.add(Attendance(
                organization_id=shift.organization_id, employee_id=shift.employee_id, shift_id=shift.id, check_in_at=arrive,
                check_out_at=shift.end_at + timedelta(minutes=rng.choice([0, 1, 2, 5, 9])), method="device",
                late_minutes=attendance.late_minutes(shift.start_at, arrive, settings.ATTENDANCE_GRACE_MINUTES)))
        self.session.commit()

    # ------------------------------------------------------------------ visits

    def visits(self, branch: Branch, day: date) -> list[Visit]:
        """The day's plan, person by person: the same every time it is worked out."""
        if (branch.id, day) in self._plans:
            return self._plans[branch.id, day]
        start, end = timeutil.day_bounds(day, branch.timezone)
        skills: dict[str, list[str]] = {}
        for employee_id, service_id in self.session.execute(select(EmployeeSkill.employee_id, EmployeeSkill.service_id)):
            if service_id in self.services and self.services[service_id].code in WEIGHTS:
                skills.setdefault(employee_id, []).append(service_id)
        out = []
        for shift in self.session.execute(select(Shift).where(
                Shift.branch_id == branch.id, Shift.status == "planned", Shift.start_at >= start, Shift.start_at < end)
                .order_by(Shift.start_at)).scalars():
            person = self.staff.get(shift.employee_id)
            offered = sorted(skills.get(shift.employee_id, []), key=lambda s: self.services[s].code)
            if person is None or not offered:
                continue
            rng = self._rng("visits", person.code, shift.start_at)
            at = shift.start_at + timedelta(minutes=rng.choice([0, 0, 30, 60]))
            while at < shift.end_at:
                service = self.services[rng.choices(offered, [WEIGHTS[self.services[s].code] for s in offered])[0]]
                lag, channel = rng.choice([0, 0, 1, 1, 1, 2, 3]), rng.choice(CHANNELS)
                anyone = service.category != "dental" and rng.random() < 0.18
                wanted = rng.random() < 0.6
                if anyone:
                    lag, channel = max(1, lag), "website"
                made = (at - timedelta(minutes=rng.randrange(10, 120)) if lag == 0 else
                        self._at(branch, day - timedelta(days=lag), rng.randrange(8, 20), rng.randrange(60)))
                length = timedelta(minutes=service.duration_minutes + service.buffer_minutes)
                if at + timedelta(minutes=service.duration_minutes) > shift.end_at:
                    break
                if wanted:
                    out.append(Visit(f"live-{day:%Y%m%d}-{person.code}-{at:%H%M}", None if anyone else person.id, service.id, at,
                                     made, channel))
                    at += length
                else:
                    at += timedelta(minutes=60)
                at = at.replace(minute=0) + timedelta(minutes=30 * -(-at.minute // 30))  # on the hour or half past
        self._plans[branch.id, day] = out
        return out

    def _customer(self, branch: Branch, visit: Visit) -> str:
        """Someone who has been before, or (now and then, and at first) somebody new."""
        rng = self._rng("customer", visit.key)
        pool = self.session.execute(select(Customer.id).where(
            Customer.organization_id == self.owner.organization_id, Customer.branch_id == branch.id,
            Customer.phone.startswith(PHONES), Customer.deleted_at.is_(None)).order_by(Customer.phone)).scalars().all()
        if len(pool) >= 12 and rng.random() > 0.2:
            return rng.choice(pool)
        last = self.session.execute(select(func.max(Customer.phone)).where(Customer.phone.startswith(PHONES))).scalar()
        number = int(last[len(PHONES):]) + 1 if last else 100_001
        name = f"{rng.choice(FAMILY)} {rng.choice(MIDDLE)} {rng.choice(GIVEN)}"
        # The seeds look for "the first customers": those of past visits come after them (settle_customer_dates).
        with clock_at(self.begun if self.only_visits else timeutil.now()):
            return customers.create_customer(
                self.session, self.owner, full_name=name, phone=f"{PHONES}{number:06d}", source=rng.choice(SOURCES),
                branch_id=branch.id, marketing_consent=rng.random() < 0.7, interest=self.services[visit.service_id].name,
                assigned_user_id=in_charge(self.session, self.owner.organization_id, branch.id, visit.key)).id

    def _book(self, branch: Branch, visit: Visit) -> None:
        ctx = self._who("receptionist", branch)
        if visit.employee_id is None:  # booked by the customer in the app: a lead decides who does it (Phân việc)
            ctx = TenantContext(user_id=None, organization_id=self.owner.organization_id, role="receptionist")
        seller = self._by_code(branch, "telesale") if visit.channel in ("phone", "zalo") and visit.employee_id else None
        bookings.create_booking(
            self.session, ctx, branch_id=branch.id, customer_id=self._customer(branch, visit), service_id=visit.service_id,
            start_at=visit.start, employee_id=visit.employee_id, channel=visit.channel, idempotency_key=visit.key,
            sales_employee_id=seller if self._rng("seller", visit.key).random() < 0.4 else None)

    def _due_bookings(self, branch: Branch, day: date, until: datetime):
        made = {k for (k,) in self.session.execute(select(Booking.idempotency_key).where(
            Booking.branch_id == branch.id, Booking.idempotency_key.startswith("live-"),
            Booking.created_at >= self._at(branch, day - timedelta(days=60), 0)))}
        for n in range(BOOK_AHEAD + 1):
            if self.only_visits and day + timedelta(days=n) > self.last_day:
                break
            for v in self.visits(branch, day + timedelta(days=n)):
                if v.key not in made and v.made <= until and v.start > self.begin:
                    yield v.made, v.key, lambda v=v: self._book(branch, v)

    def _due_progress(self, branch: Branch, day: date, until: datetime):
        """Bookings of the day follow their course: accepted, arrived, done, paid; a few cancelled or missed."""
        start, end = timeutil.day_bounds(day, branch.timezone)
        rows = self.session.execute(select(Booking).where(
            Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end + timedelta(days=BOOK_AHEAD),
            or_(Booking.idempotency_key.startswith("live-"), Booking.idempotency_key.startswith("seed-")),
            Booking.status.in_(("confirmed", "checked_in", "completed")))).scalars().all()
        paid = {b for (b,) in self.session.execute(select(Payment.booking_id).where(
            Payment.booking_id.in_([b.id for b in rows])))} if rows else set()
        covered = {b for (b,) in self.session.execute(select(TreatmentPlanItem.booking_id).where(
            TreatmentPlanItem.booking_id.in_([b.id for b in rows])))} if rows else set()
        for b in rows:
            rng = self._rng("course", b.idempotency_key)
            fate, minutes, late = rng.random(), rng.randrange(0, 7), rng.random() < 0.07
            live = b.idempotency_key.startswith("live-")
            if b.status == "confirmed":
                person = self.staff.get(b.employee_id)
                if live and b.accepted_at is None and not b.needs_assignment and person and person.user_id and rng.random() < 0.75:
                    yield b.created_at + timedelta(minutes=40), f"accept-{b.id}", lambda b=b, p=person: assignments.accept(
                        self.session, resolve_context(self.session, p.user_id, self.owner.organization_id), b.id)
                if live and fate < 0.04 and b.created_at + timedelta(hours=2) < b.start_at:
                    yield b.created_at + timedelta(hours=2), f"cancel-{b.id}", lambda b=b, r=rng: bookings.cancel(
                        self.session, self._who("receptionist", branch), b.id,
                        r.choice(["Khách bận đột xuất", "Khách đổi sang tuần sau", "Khách ốm"]))
                elif live and fate < 0.09:
                    yield b.start_at + timedelta(minutes=25), f"missed-{b.id}", lambda b=b: bookings.mark_no_show(
                        self.session, self._who("receptionist", branch), b.id)
                else:
                    yield b.start_at + timedelta(minutes=minutes), f"arrive-{b.id}", lambda b=b: bookings.check_in(
                        self.session, self._who("receptionist", branch), b.id)
            elif b.status == "checked_in":
                yield b.end_at + timedelta(minutes=minutes), f"done-{b.id}", lambda b=b, r=rng: self._complete(branch, b, r)
            elif not self.only_visits and b.id not in paid and b.id not in covered and not (live and late):
                yield b.end_at + timedelta(minutes=10), f"pay-{b.id}", lambda b=b, r=rng: self._pay(branch, b, r)

    def _complete(self, branch: Branch, booking: Booking, rng: random.Random) -> None:
        people = {}
        if self.services.get(booking.service_id) and self.services[booking.service_id].category == "dental":
            helper = self._by_code(branch, "assistant")
            if helper and rng.random() < 0.75:
                people["assistant_employee_id"] = helper
        charged = round(booking.price_vnd * 0.9 / 1000) * 1000 if rng.random() < 0.1 else None  # 10% off now and then
        bookings.complete(self.session, self.owner, booking.id, charged_vnd=charged, **people)
        self._invoice(branch, booking.customer_id)

    def _pay(self, branch: Branch, booking: Booking, rng: random.Random) -> None:
        amount = booking.charged_vnd if booking.charged_vnd is not None else booking.price_vnd
        if amount <= 0:
            return
        method = rng.choices(["cash", "bank_transfer", "card", "ewallet"], [45, 35, 12, 8])[0]
        finance.record_payment(self.session, self._who("cashier", branch), branch_id=branch.id, customer_id=booking.customer_id,
                               booking_id=booking.id, amount_vnd=amount, method=method,
                               reference=f"FT{rng.randrange(10**7, 10**8)}" if method != "cash" else None)
        self._invoice(branch, booking.customer_id)

    def _invoice(self, branch: Branch, customer_id: str) -> None:
        if self.only_visits:
            return
        # Numbers follow the dates: work of a day before the last invoice is left to the day summaries.
        last = self.session.execute(select(func.max(Invoice.issue_day)).where(
            Invoice.organization_id == self.owner.organization_id)).scalar()
        if last is None or last <= timeutil.local_today(branch.timezone):
            auto_invoices.after_change(self.session, self.owner.organization_id, branch.id, customer_id)

    def _due_debts(self, branch: Branch, day: date):
        """Who left without paying two days ago comes back to pay."""
        start, end = timeutil.day_bounds(day - timedelta(days=2), branch.timezone)
        rows = self.session.execute(select(Booking).outerjoin(Payment, Payment.booking_id == Booking.id).where(
            Booking.branch_id == branch.id, Booking.start_at >= start, Booking.start_at < end, Booking.status == "completed",
            Booking.idempotency_key.startswith("live-"), Payment.id.is_(None))).scalars().all()
        for n, b in enumerate(rows):
            rng = self._rng("late", b.idempotency_key)
            yield self._at(branch, day, 10, 5 + 7 * n), f"late-{b.id}", lambda b=b, r=rng: self._pay(branch, b, r)

    # ------------------------------------------------------------------ people

    def _due_punches(self, branch: Branch, day: date, until: datetime):
        device = self.session.execute(select(AttendanceDevice).where(AttendanceDevice.branch_id == branch.id,
                                                                     AttendanceDevice.is_active.is_(True))).scalars().first()
        if device is None:
            return
        zone = timeutil.zone(branch.timezone)
        start, end = timeutil.day_bounds(day, branch.timezone)
        pins = {e: p for p, e in self.session.execute(select(DeviceUser.pin, DeviceUser.employee_id).where(DeviceUser.device_id == device.id))}
        # The doctor of the first days is on the clock as "4", waiting to be linked in Cấu hình > Máy chấm công.
        waiting = next((e.id for e in self.staff.values() if e.code == "BS01" and e.branch_id == branch.id and e.id not in pins), None)
        if waiting and "4" not in pins.values():
            pins[waiting] = "4"
        seen: dict[str, list[datetime]] = {}
        for pin, at in self.session.execute(select(DevicePunch.pin, DevicePunch.punched_at).where(
                DevicePunch.device_id == device.id, DevicePunch.punched_at >= start - timedelta(hours=2),
                DevicePunch.punched_at < end + timedelta(hours=2))):
            seen.setdefault(pin, []).append(at)
        near = timedelta(minutes=50)
        batch = []
        for s in self.session.execute(select(Shift).where(Shift.branch_id == branch.id, Shift.status == "planned",
                                                          Shift.start_at >= start, Shift.start_at < end)).scalars():
            pin, person = pins.get(s.employee_id), self.staff.get(s.employee_id)
            if pin is None or person is None:
                continue
            rng = self._rng("punch", person.code, s.start_at)
            if rng.random() < 0.02:
                continue  # a day missed
            arrive = s.start_at + timedelta(minutes=rng.choice([-14, -9, -6, -4, -2, -1, 1, 3, 7, 12]), seconds=rng.randrange(60))
            go = s.end_at + timedelta(minutes=rng.choice([-7, 1, 2, 4, 8, 13]), seconds=rng.randrange(60))
            for at, around in ((arrive, s.start_at), (go, s.end_at)):
                if at <= until and not any(abs(p - around) <= near for p in seen.get(pin, [])):
                    batch.append((at, devices.Punch(pin=pin, local_time=at.astimezone(zone).replace(tzinfo=None),
                                                    status_code=255, verify_code=1)))
        if batch:
            when = max(at for at, _ in batch)
            yield when, f"punch-{when}", lambda: self._punch(device, [p for _, p in batch])

    def _punch(self, device: AttendanceDevice, batch: list[devices.Punch]) -> None:
        devices.ingest(self.session, device, batch, source="push")
        device.last_seen_at = timeutil.now()
        self.session.commit()

    def _due_leave(self, branch: Branch, day: date):
        rng = self._rng("leave", branch.name, day)
        people = sorted((e for e in self.staff.values() if e.branch_id == branch.id and e.code in WEEK), key=lambda e: e.code)
        if people and rng.random() < 0.22:
            person, first = rng.choice(people), day + timedelta(days=rng.randrange(BOOK_AHEAD + 4, 18))
            last = first + timedelta(days=rng.choice([0, 0, 0, 1]))
            when = self._at(branch, day, 10, rng.randrange(60))
            asked = self.session.execute(select(LeaveRequest.id).where(
                LeaveRequest.employee_id == person.id, LeaveRequest.start_day <= last, LeaveRequest.end_day >= first)).first()
            if not asked:
                yield when, f"leave-{branch.id}-{day}", lambda: leave.create_request(
                    self.session, self.owner, employee_id=person.id, leave_type=rng.choice(["annual", "annual", "unpaid"]),
                    start_day=first, end_day=last, reason=rng.choice(LEAVE_REASONS))
        # Decided after three days, so there is always something left to try the approval on.
        for r in self.session.execute(select(LeaveRequest).where(
                LeaveRequest.branch_id == branch.id, LeaveRequest.status == "pending", LeaveRequest.reason.in_(LEAVE_REASONS),
                LeaveRequest.created_at <= self._at(branch, day - timedelta(days=3), 23))).scalars():
            yes = self._rng("decide", r.start_day, r.employee_id[:4]).random() < 0.85
            yield self._at(branch, day, 11), f"decide-{r.id}", lambda r=r, yes=yes: self._decide(r, yes)

    def _decide(self, request: LeaveRequest, yes: bool) -> None:
        if yes:
            leave.approve(self.session, self.owner, request.id)
        else:
            leave.reject(self.session, self.owner, request.id, note="Hôm đó đã có người khác nghỉ, chọn ngày khác giúp quản lý")

    # ------------------------------------------------------------------ money out, stock, the drawer

    def _spent(self, branch: Branch, day: date, description: str) -> bool:
        start, end = timeutil.day_bounds(day, branch.timezone)
        return self.session.execute(select(Expense.id).where(
            Expense.branch_id == branch.id, Expense.description == description, Expense.paid_at >= start,
            Expense.paid_at < end)).first() is not None

    def _due_costs(self, branch: Branch, day: date):
        rng = self._rng("costs", branch.name, day)
        spend = lambda ctx, **f: expenses.record_expense(self.session, ctx, branch_id=branch.id, **f)  # noqa: E731
        category, text, low, high = rng.choice(PETTY)
        amount, minute = rng.randrange(low, high, 10) * 1000, rng.randrange(60)
        if rng.random() < 0.7 and not self._spent(branch, day, text):
            yield self._at(branch, day, 9, minute), f"petty-{branch.id}-{day}", lambda: spend(
                self._who("receptionist", branch), category=category, description=text, amount_vnd=amount, method="cash")
        if day.weekday() == 2 and not self._spent(branch, day, "Quảng cáo Facebook tuần này"):
            yield self._at(branch, day, 14), f"ads-{branch.id}-{day}", lambda: spend(
                self.owner, category="marketing", description="Quảng cáo Facebook tuần này",
                amount_vnd=rng.randrange(800, 1900, 50) * 1000, method="card")
        month = f"{day.year:04d}-{day.month:02d}"
        for fixed in self.session.execute(select(RecurringExpense).where(
                RecurringExpense.branch_id == branch.id, RecurringExpense.is_active.is_(True),
                RecurringExpense.day_of_month == max(day.day - 1, 0))).scalars():
            if not self.session.execute(select(Expense.id).where(Expense.recurring_id == fixed.id, Expense.period == month,
                                                                 Expense.voided_at.is_(None))).first():
                yield self._at(branch, day, 10, 30), f"fixed-{fixed.id}-{month}", lambda f=fixed: spend(
                    self.owner, category=f.category, description=f"{f.name} tháng {day.month}/{day.year}", amount_vnd=f.amount_vnd,
                    method="bank_transfer", recurring_id=f.id, period=month, reference=f"FT{day:%y%m%d}{f.day_of_month:02d}")
        dealer = self.dealer()
        if dealer is None:
            return
        if day.weekday() == 4 and not self._spent(branch, day, f"Trả tiền hàng {dealer.name}"):
            owed = expenses.supplier_balances(self.session, self.owner.organization_id).get(dealer.id, {}).get("owed_vnd", 0)
            if owed >= 1_000_000:
                yield self._at(branch, day, 15), f"dealer-{branch.id}-{day}", lambda: spend(
                    self.owner, category="supplier", supplier_id=dealer.id, description=f"Trả tiền hàng {dealer.name}",
                    amount_vnd=min(owed, 3_000_000), method="bank_transfer", reference=f"FT{day:%y%m%d}99")
        invoice_no = f"LV{day:%y%m%d}{self.branches.index(branch) + 1}"
        if day.weekday() in (0, 3) and not self.session.execute(select(GoodsReceipt.id).where(
                GoodsReceipt.branch_id == branch.id, GoodsReceipt.invoice_no == invoice_no)).first():
            yield self._at(branch, day, 9, 40), f"stock-{invoice_no}", lambda: self._restock(branch, dealer, invoice_no, 0.6)

    def dealer(self) -> Supplier | None:
        return self.session.execute(select(Supplier).where(
            Supplier.organization_id == self.owner.organization_id, Supplier.kind == "material",
            Supplier.is_active.is_(True)).order_by(Supplier.created_at)).scalars().first()

    def _restock(self, branch: Branch, dealer: Supplier, invoice_no: str, below: float) -> None:
        """Order what is running low, up to three times the minimum."""
        today = timeutil.local_today(branch.timezone)
        lines = []
        for m in self.session.execute(select(Material).where(Material.organization_id == self.owner.organization_id,
                                                             Material.is_active.is_(True), Material.track_lots.is_(False))).scalars():
            minimum, left = (m.min_stock_milli or 0) / 1000, inventory.on_hand(self.session, branch.id, m.id) / 1000
            if m.code in COSTS and minimum and left < minimum * below:
                lines.append({"material_id": m.id, "quantity": round(minimum * 3 - left), "unit_cost_vnd": COSTS[m.code],
                              "lot_no": f"L{today:%y%m}{m.code}", "expiry_day": today + timedelta(days=420)})
        if lines:
            inventory.receive_goods(self.session, self.owner, branch_id=branch.id, supplier_id=dealer.id, invoice_no=invoice_no,
                                    lines=lines)

    def _due_closing(self, branch: Branch, day: date, until: datetime):
        """The drawer is counted once a day, after the last customer."""
        when = self._at(branch, day, 21, 20)
        start, _ = timeutil.day_bounds(day, branch.timezone)
        if until < when + timedelta(minutes=20) or self.session.execute(select(CashClosing.id).where(
                CashClosing.branch_id == branch.id, CashClosing.closed_at >= max(start, when - timedelta(hours=4)))).first():
            return
        yield when, f"close-{branch.id}-{day}", lambda: self._close(branch, day)

    def _close(self, branch: Branch, day: date) -> None:
        till, rng = self._who("cashier", branch), self._rng("close", branch.name, day)
        drawer = finance.drawer(self.session, till, branch.id)
        if not drawer["payments"] and not drawer["expenses"]:
            return
        for p in drawer["payments"]:
            if p["method"] != "cash" and rng.random() < 0.95:
                finance.confirm_payment(self.session, till, p["id"])
        short = rng.choice([10, 20, 50]) * 1000 if rng.random() < 0.08 else 0
        counted = max(0, drawer["expected_cash_vnd"] - short)
        finance.close_drawer(self.session, till, branch.id, counted_cash_vnd=counted, kept_cash_vnd=min(500_000, counted),
                             payment_count=len(drawer["payments"]),
                             note="Thiếu tiền lẻ, đã nhắc thu ngân kiểm lại" if counted != drawer["expected_cash_vnd"] else None)

    # ------------------------------------------------------------------ running

    def tick(self, until: datetime) -> int:
        """Do what is due by ``until`` on its day, oldest first. Returns how many things happened."""
        due = []
        for branch in self.branches:
            day = until.astimezone(timeutil.zone(branch.timezone)).date()
            due += list(self._due_bookings(branch, day, until)) + list(self._due_progress(branch, day, until))
            if not self.only_visits:
                due += [*self._due_debts(branch, day), *self._due_punches(branch, day, until), *self._due_leave(branch, day),
                        *self._due_costs(branch, day), *self._due_closing(branch, day, until)]
        done = 0
        for when, key, action in sorted((d for d in due if d[0] <= until and d[1] not in self.refused), key=lambda d: (d[0], d[1])):
            try:
                with clock_at(when):
                    action()
                done += 1
            except DomainError as exc:  # a taken hour, a closed month, something a tester changed: leave it
                self.session.rollback()
                self.refused.add(key)
                logger.debug("skipped %s: %s", key, exc)
        return done

    def run(self, begin: datetime, until: datetime) -> int:
        """Play ``begin`` .. ``until`` in half-hour steps, so each thing finds the day as it was."""
        self.begin = begin
        zone = timeutil.zone(self.branches[0].timezone)
        self.last_day = until.astimezone(zone).date()
        total, at, day = 0, begin, begin.astimezone(zone).date()
        while True:
            at = min(at + STEP, until)
            today = at.astimezone(zone).date()
            if today != day:
                self._day_over(day)
                day, self._plans = today, {}
            happened = self.tick(at)
            total += happened
            if at >= until:
                for _ in range(4):  # what the last things lead to: done, then paid
                    happened = happened and self.tick(until)
                    total += happened
                return total

    def _day_over(self, day: date) -> None:
        if self.only_visits:
            return
        for branch in self.branches:
            self.ensure_shifts(branch, day + timedelta(days=1), day + timedelta(days=1 + AHEAD))
        automation.once(self.session, self.owner.organization_id, KEY, f"day:{day}", detail=f"Dữ liệu demo tự sinh ngày {day:%d/%m/%Y}")
        self.session.commit()
        prepare(self.session, self.owner)


# --------------------------------------------------------------------------- starting


def in_charge(session, organization_id: str, branch_id: str, key: str) -> str | None:
    """The account that looks after a made-up customer of this branch (always the same for the same ``key``)."""
    role = random.Random(f"in charge|{key}").choice(IN_CHARGE)
    if role is None:
        return None
    accounts = session.execute(select(Membership.user_id, Membership.role).where(
        Membership.organization_id == organization_id, Membership.branch_id == branch_id, Membership.status == "active",
        Membership.role.in_((role, "receptionist"))).order_by(Membership.user_id)).all()
    return next((u for u, r in accounts if r == role), accounts[0][0] if accounts else None)  # APEC only has a front desk


def share_out(session, organization_id: str) -> None:
    """Older demo data had nobody in charge of the made-up customers: given out once, never again after that."""
    if not automation.once(session, organization_id, KEY, "customers in charge", detail="Giao khách mẫu cho người phụ trách"):
        return
    for c in session.execute(select(Customer).where(
            Customer.organization_id == organization_id, Customer.phone.startswith(PHONES), Customer.branch_id.is_not(None),
            Customer.assigned_user_id.is_(None), Customer.deleted_at.is_(None))).scalars().all():
        c.assigned_user_id = in_charge(session, organization_id, c.branch_id, c.phone)
    session.commit()


def prepare(session, owner: TenantContext) -> None:
    """What the branches lack to have money, stock and working days of their own. Adds only what is missing."""
    org = owner.organization_id
    branches = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().all()
    staff = {e.code: e for e in session.execute(select(Employee).where(Employee.organization_id == org)).scalars()}
    share_out(session, org)
    apec = next((b for b in branches if b.name == "APEC"), None)
    danama = next((b for b in branches if b.name == "Danama"), None)
    if apec and danama and danama.created_at > apec.created_at:  # older demo data: the main branch comes first in lists
        danama.created_at = apec.created_at - timedelta(days=365)
        session.commit()
    if apec is not None and "BS02" in staff:
        for code, name, department in APEC_STAFF:
            if code not in staff:
                staff[code] = employees.create_employee(session, owner, branch_id=apec.id, code=code, full_name=name, department=department)
                if department == "doctor":
                    employees.set_skills(session, owner, staff[code].id,
                                         [(s.service_id, s.level) for s in employees.list_skills(session, owner, staff["BS02"].id)])
        for code, (salary, allowance, insured) in APEC_PAY.items():
            if code in staff and not session.execute(select(EmployeePay.id).where(EmployeePay.employee_id == staff[code].id)).first():
                payroll.set_pay(session, owner, staff[code].id, pay_type="monthly", base_salary_vnd=salary, hourly_rate_vnd=0,
                                allowance_vnd=allowance, insurance_salary_vnd=insured, tax_mode="progressive", dependents=0)
        if not session.execute(select(AttendanceDevice.id).where(AttendanceDevice.branch_id == apec.id)).first():
            devices.create_device(session, owner, branch_id=apec.id, serial_number="DEMO7230160048", display_name="Máy vân tay APEC")
        for name, category, amount, day in APEC_COSTS:
            if not session.execute(select(RecurringExpense.id).where(RecurringExpense.branch_id == apec.id,
                                                                     RecurringExpense.name == name)).first():
                expenses.create_recurring(session, owner, branch_id=apec.id, name=name, category=category, amount_vnd=amount,
                                          day_of_month=day)
    for device in session.execute(select(AttendanceDevice).where(AttendanceDevice.organization_id == org)).scalars().all():
        users = session.execute(select(DeviceUser).where(DeviceUser.device_id == device.id)).scalars().all()
        for code, pin in PINS.items():
            e = staff.get(code)
            if e and e.branch_id == device.branch_id and e.id not in {u.employee_id for u in users} and pin not in {u.pin for u in users}:
                devices.set_user(session, owner, device.id, pin=pin, employee_id=e.id)
        # The doctor's number, left unlinked to try linking it: done for them once it has waited for six days.
        oldest = session.execute(select(func.min(DevicePunch.punched_at)).where(
            DevicePunch.device_id == device.id, DevicePunch.pin == "4", DevicePunch.result == "unmapped")).scalar()
        if oldest and oldest < timeutil.now() - timedelta(days=6) and "BS01" in staff and "4" not in {u.pin for u in users}:
            devices.set_user(session, owner, device.id, pin="4", employee_id=staff["BS01"].id)


def keep_clocks_online(session) -> None:
    """The made-up fingerprint devices report in, as real ones do every minute."""
    session.execute(update(AttendanceDevice).where(AttendanceDevice.serial_number.startswith("DEMO"),
                                                   AttendanceDevice.is_active.is_(True))
                    .values(last_seen_at=timeutil.now()).execution_options(synchronize_session=False))
    session.commit()


def start_day(session, branch: Branch, today: date) -> date:
    """Where a branch's data goes on from: after its last counted drawer, else a month back."""
    last = session.execute(select(func.max(CashClosing.closed_at)).where(CashClosing.branch_id == branch.id)).scalar()
    earliest = max(today.replace(day=1), today - timedelta(days=30)) if today.day > 7 else today - timedelta(days=28)
    if last is None:
        return earliest
    return max(earliest, min(today, last.astimezone(timeutil.zone(branch.timezone)).date() + timedelta(days=1)))


def catch_up(session, owner: TenantContext, *, until: datetime | None = None, branch_ids: list[str] | None = None,
             since: datetime | None = None, refused: set | None = None) -> int:
    """Bring the demo up to ``until`` (now): the first time, after days switched off, or from ``since``, the round before."""
    until = until or timeutil.now()
    if since is None:
        prepare(session, owner)
    live = Live(session, owner, branch_ids=branch_ids, refused=refused)
    if since is not None:
        return live.run(since, until)
    unread = set(session.execute(select(StaffNotification.id).where(StaffNotification.read_at.is_(None))).scalars())
    today = until.astimezone(timeutil.zone(live.branches[0].timezone)).date()
    last = session.execute(select(func.max(AutomationRun.event_key)).where(
        AutomationRun.organization_id == owner.organization_id, AutomationRun.key == KEY,
        AutomationRun.event_key.startswith("day:"))).scalar()
    after = max(date.fromisoformat(last[4:]) + timedelta(days=1), today - timedelta(days=30)) if last else None
    starts = {b.id: min(after, today) if after else start_day(session, b, today) for b in live.branches}
    for b in live.branches:
        planned = live.ensure_shifts(b, live.first_shifts(b, starts[b.id], today), today + timedelta(days=AHEAD))
        live.attend([s for s in planned if s.start_at < live._at(b, starts[b.id], 0)], until)
        _open_stock(live, b, starts[b.id])
    everyone, common, total = live.branches, max(starts.values()), 0
    for b in everyone:  # a branch without any past first catches up with the others
        if starts[b.id] < common:
            live.branches = [b]
            total += live.run(live._at(b, starts[b.id], 0), live._at(b, common, 0) - timedelta(minutes=1))
    live.branches = everyone
    total += live.run(live._at(everyone[0], common, 0), until)
    # Days played back are not news: only what happened in the last hours rings the bell.
    session.execute(update(StaffNotification).where(
        StaffNotification.read_at.is_(None), StaffNotification.created_at < until - timedelta(hours=3),
        StaffNotification.id.not_in(unread)).values(read_at=until).execution_options(synchronize_session=False))
    session.commit()
    return total


def _open_stock(live: Live, branch: Branch, day: date) -> None:
    """The first delivery of a branch that never had any."""
    if live.session.execute(select(GoodsReceipt.id).where(GoodsReceipt.branch_id == branch.id)).first():
        return
    dealer = live.dealer()
    if dealer is not None:
        with clock_at(live._at(branch, day, 7, 30)):
            live._restock(branch, dealer, f"DK{day:%y%m%d}", 1.0)


def add_history(session, owner: TenantContext, today: date) -> int:
    """For seed_demo.py, before the money and stock seeds: the main branch's visits of this month until yesterday
    (early in a month, of the last four days)."""
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    first = min(today.replace(day=1), today - timedelta(days=4))
    live = Live(session, owner, only_visits=True, branch_ids=[branch.id])
    planned = live.ensure_shifts(branch, first, today - timedelta(days=1), departments=("technician", "doctor", "reception"))
    live.attend(planned, live.begun)
    return live.run(live._at(branch, first, 0), live._at(branch, today, 0) - timedelta(minutes=1))


def settle_customer_dates(session) -> None:
    """Customers made for past visits became customers when they first booked, not today."""
    for customer, first in session.execute(select(Customer, func.min(Booking.created_at)).join(
            Booking, Booking.customer_id == Customer.id).where(Customer.phone.startswith(PHONES)).group_by(Customer.id)).all():
        if first < customer.created_at:
            customer.created_at = first - timedelta(minutes=3)
    session.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description="Keep the demo data moving")
    parser.add_argument("--once", action="store_true", help="catch up to now and stop")
    parser.add_argument("--interval", type=int, default=60, help="seconds between looks")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if not allowed():
        print("Not started: only for demo data (needs DEMO_LIVE=true and ENVIRONMENT=development).")
        return 2
    since, refused = None, set()
    while True:
        until = timeutil.now()
        try:
            with SessionLocal() as session:
                owner = demo_owner(session)
                if owner is None:
                    print("Not started: this is not the demo database.")
                    return 2
                if happened := catch_up(session, owner, until=until, since=since, refused=refused):
                    logger.info("%s things happened", happened)
                keep_clocks_online(session)
                since = until
        except Exception:
            logger.exception("demo data: this round failed, trying again")
        if args.once:
            return 0
        clock_time.sleep(max(10, args.interval))


if __name__ == "__main__":
    sys.exit(main())
