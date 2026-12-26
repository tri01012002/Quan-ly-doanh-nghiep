"""Demo recall data: two rules (check-up & scaling every 6 months, whitening touch-up every 6 months) and customers
whose last dental visit was about half a year ago, so the "Tái khám" tab has people to contact.

    python scripts/seed_recalls.py   # adds to an existing demo database (seed_demo.py calls it too)

The visits are replayed with the clock set back (a doctor's shift, the booking, check-in, done). Most customers
agreed to be contacted; two did not (they can only be reminded at the desk) and one asked not to be contacted.
One was already called and asked to be called back; one has booked again. No ZNS account is set up in the demo,
so messages are not sent: the tab says so. Skipped if a recall rule exists.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Employee, Membership, RecallRule, Service, User  # noqa: E402
from spa.services import bookings, customers, recalls, shifts  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

UTC = ZoneInfo("UTC")
# name, phone, days ago, service, consent, do not contact
PEOPLE = [
    ("Trần Quốc Bảo", "0912000101", 188, "SCALE", True, False),
    ("Lê Thị Hồng Nhung", "0912000102", 182, "SCALE", True, False),
    ("Phạm Gia Hân", "0912000103", 179, "SCALE", True, False),
    ("Võ Minh Khôi", "0912000104", 176, "WHITEN", True, False),
    ("Ngô Thanh Tâm", "0912000105", 171, "SCALE", True, False),
    ("Đặng Thùy Linh", "0912000106", 165, "SCALE", True, False),
    ("Bùi Văn Hậu", "0912000107", 186, "SCALE", False, False),
    ("Huỳnh Kim Ngân", "0912000108", 174, "SCALE", False, False),
    ("Mai Đức Thịnh", "0912000109", 184, "SCALE", True, True),
]


def add_recall_demo(session, owner, today: date) -> bool:
    org = owner.organization_id
    if session.execute(select(RecallRule.id).where(RecallRule.organization_id == org)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    tz = ZoneInfo(branch.timezone)
    svc = {s.code: s for s in session.execute(select(Service).where(Service.organization_id == org)).scalars()}
    doctor = session.execute(select(Employee).where(Employee.organization_id == org, Employee.code == "BS01")).scalar_one()

    def at(day: date, hour: int, minute: int = 0) -> datetime:
        return datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)

    def clock(when: datetime) -> None:
        timeutil.set_clock(lambda: when.astimezone(UTC))

    clock(at(today - timedelta(days=200), 7))
    # The front desk looks after them: staff only see and call their own customers.
    front_user = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == org, Membership.role == "receptionist")).scalars().first()
    front = resolve_context(session, front_user.id, org) if front_user else owner
    people = []
    for n, (name, phone, ago, code, consent, stop) in enumerate(PEOPLE):
        day = today - timedelta(days=ago)
        clock(at(day, 7))
        customer = customers.create_customer(session, owner, full_name=name, phone=phone, source="walk_in",
                                             marketing_consent=consent, assigned_user_id=front.user_id)
        if stop:
            customers.update_customer(session, owner, customer.id, do_not_contact=True)
        shifts.create_shifts(session, owner, [{"employee_id": doctor.id, "start_at": at(day, 8), "end_at": at(day, 17)}])
        start = at(day, 9 + n % 6)
        booking, _ = bookings.create_booking(session, owner, branch_id=branch.id, customer_id=customer.id,
                                             service_id=svc[code].id, start_at=start, employee_id=doctor.id,
                                             channel="walk_in", idempotency_key=f"seed-recall-{n}")
        clock(start + timedelta(minutes=5))
        bookings.check_in(session, owner, booking.id)
        clock(booking.end_at)
        bookings.complete(session, owner, booking.id)
        people.append(customer)

    clock(at(today, 7))
    checkup = recalls.create_rule(session, owner, name="Khám định kỳ & lấy cao răng", interval_days=180,
                                  service_ids=[svc[c].id for c in ("SCALE", "FILLING", "CROWN") if c in svc],
                                  suggest_service_id=svc["SCALE"].id, days_before=7, follow_up_days=14)
    recalls.create_rule(session, owner, name="Tẩy trắng duy trì", interval_days=180, service_ids=[svc["WHITEN"].id],
                        suggest_service_id=svc["WHITEN"].id, days_before=7, follow_up_days=0)
    if "IMPLANT" in svc:
        recalls.create_rule(session, owner, name="Kiểm tra implant hằng năm", interval_days=365,
                            service_ids=[svc["IMPLANT"].id], suggest_service_id=svc.get("CTSCAN", svc["IMPLANT"]).id)

    # The receptionist called Trần Quốc Bảo this morning; Phạm Gia Hân booked for later this week.
    clock(at(today, 9, 40))
    recalls.record_contact(session, front, customer_id=people[0].id, rule_id=checkup["id"], method="call",
                           result="call_back", call_back_day=today + timedelta(days=2), note="Khách đang bận, gọi lại thứ Năm")
    recalls.record_contact(session, front, customer_id=people[2].id, rule_id=checkup["id"], method="call", result="booked")
    later = today + timedelta(days=3)
    clock(at(today, 9, 45))
    shifts.create_shifts(session, owner, [{"employee_id": doctor.id, "start_at": at(later, 8), "end_at": at(later, 17)}])
    bookings.create_booking(session, front, branch_id=branch.id, customer_id=people[2].id, service_id=svc["SCALE"].id,
                            start_at=at(later, 10), employee_id=doctor.id, channel="phone", idempotency_key="seed-recall-back")
    timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_recall_demo(session, owner, date.today())
    print("Demo recalls added." if added else "Recall rules already exist; skipped.")


if __name__ == "__main__":
    main()
