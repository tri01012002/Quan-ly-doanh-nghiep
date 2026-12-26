"""Demo service records: one per business model, with visits, signed clinical notes, a hand-over and follow-ups.

    python scripts/seed_records.py      # adds to an existing demo database (seed_demo.py calls it too)

Shows:
- dental: root canal on tooth 36, diagnosis and indication signed by BS. Minh, follow-up in 2 days (a reminder
  goes the day before if the ZNS "follow_up" template is set up);
- aesthetic: laser for melasma, 3 sessions done, a follow-up paused at the customer's request;
- therapy: neck and shoulder pain, handed over from Hoa to Ngọc, a follow-up already late;
- a closed record.
No files (they are customer data): upload some from the record page. Skipped if the spa already has records.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Customer, Employee, Membership, CareRecord, User  # noqa: E402
from spa.services import records  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402


def add_records_demo(session, owner, today: date) -> bool:
    org = owner.organization_id
    if session.execute(select(CareRecord.id).where(CareRecord.organization_id == org)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    tz = timeutil.zone(branch.timezone)

    def ctx(email: str):
        user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        return resolve_context(session, user.id, org) if user else owner

    def clock(days: int, hour: int) -> None:
        when = datetime.combine(today + timedelta(days=days), datetime.min.time(), tz).replace(hour=hour)
        timeutil.set_clock(lambda: when.astimezone(timeutil.zone("UTC")))

    def employee(name: str) -> str | None:
        return session.execute(select(Employee.id).where(Employee.organization_id == org, Employee.full_name == name)).scalar()

    front, doctor, hoa, mai = ctx("letan@spa.demo"), ctx("bacsi@spa.demo"), ctx("hoa@spa.demo"), ctx("mai@spa.demo")
    people = session.execute(select(Customer).where(Customer.organization_id == org).order_by(Customer.created_at)
                             .limit(4)).scalars().all()
    if len(people) < 4:
        return False
    for c in people:  # the front desk opens records of its own customers
        c.assigned_user_id = front.user_id
    session.commit()
    try:
        # Dental: diagnosis and indication by the doctor, signed; follow-up in 2 days.
        clock(-9, 9)
        tooth = records.create_record(session, front, customer_id=people[0].id, branch_id=branch.id, model="dental",
                                      title="Điều trị tủy răng 36", owner_employee_id=employee("BS. Minh"),
                                      fields={"chief_complaint": "Đau nhức răng hàm dưới bên trái khi uống nước lạnh, 1 tuần nay",
                                              "teeth": "36"})
        clock(-9, 10)
        records.update_record(session, doctor, tooth.id, fields={
            "medical_history": "Không dị ứng thuốc. Huyết áp bình thường.",
            "examination": "Sâu lớn mặt nhai 36, gõ đau (+)", "xray_taken": True,
            "diagnosis": "Viêm tủy không hồi phục răng 36", "indication": "Điều trị tủy 2 lần hẹn, sau đó bọc sứ",
            "anesthesia": "Lidocain 2% 1 ống"})
        records.add_entry(session, doctor, tooth.id, kind="visit", body="Lần 1: mở tủy, lấy tủy, đặt thuốc tạm.")
        clock(-2, 15)
        records.add_entry(session, doctor, tooth.id, kind="visit", body="Lần 2: trám bít ống tủy. Hết đau.")
        records.add_follow_up(session, doctor, tooth.id, due_on=today + timedelta(days=2),
                              note="Kiểm tra, lấy dấu bọc sứ")

        # Aesthetic: 3 laser sessions; follow-up paused because the customer is travelling.
        clock(-28, 14)
        laser = records.create_record(session, front, customer_id=people[1].id, branch_id=branch.id, model="aesthetic",
                                      title="Laser trị nám 6 buổi", owner_employee_id=employee("Mai"),
                                      fields={"concern": "Nám mảng hai bên gò má", "treatment_area": "Hai gò má",
                                              "skin_type": "III", "photos_before": True, "consent_signed": True})
        clock(-28, 15)
        records.update_record(session, doctor, laser.id, fields={
            "allergies": "Không", "contraindications": "Không mang thai, không dùng isotretinoin",
            "indication": "Laser Toning 1064nm, 1,2 J/cm², 2 tuần/lần"})
        for n, days in enumerate((-28, -14, -1), start=1):
            clock(days, 16)
            records.add_entry(session, mai, laser.id, kind="visit",
                              body=f"Buổi {n}/6: laser toning, da hơi đỏ, chườm lạnh 10 phút. Dặn chống nắng.")
        follow = records.add_follow_up(session, mai, laser.id, due_on=today + timedelta(days=13), note="Buổi 4/6")
        records.update_follow_up(session, front, follow.id, status="paused")
        records.add_entry(session, front, laser.id, kind="note", body="Khách đi công tác 2 tuần, tạm dừng nhắc, khách tự gọi lại.")

        # Therapy: handed over from Hoa to Ngọc; the follow-up is late.
        clock(-12, 10)
        neck = records.create_record(session, front, customer_id=people[2].id, branch_id=branch.id, model="therapy",
                                     title="Trị liệu cổ vai gáy 10 buổi", owner_employee_id=employee("Hoa"),
                                     fields={"complaint": "Mỏi cổ vai gáy, tê tay phải khi ngồi máy tính lâu",
                                             "pain_score": 7, "pressure": "Vừa"})
        records.update_record(session, doctor, neck.id, fields={
            "history": "Thoái hóa đốt sống cổ nhẹ (đã chụp phim tại bệnh viện)",
            "contraindications": "Không nắn chỉnh mạnh vùng cổ",
            "assessment": "Co cứng cơ thang, cơ nâng vai bên phải", "protocol": "Nhiệt + massage + kéo giãn, 10 buổi, 2 buổi/tuần"})
        records.add_entry(session, hoa, neck.id, kind="visit", body="Buổi 1: chườm nóng, massage cơ thang. Mức đau sau buổi 5/10.")
        clock(-8, 10)
        records.add_entry(session, hoa, neck.id, kind="visit", body="Buổi 2: thêm kéo giãn cơ nâng vai. Đau 4/10.")
        records.update_record(session, hoa, neck.id, fields={"pain_score": 4})
        records.update_record(session, front, neck.id, set_owner=True, owner_employee_id=employee("Ngọc"),
                              transfer_note="KTV Hoa nghỉ phép 2 tuần, khách đang ở buổi 3/10")
        records.add_follow_up(session, front, neck.id, due_on=today - timedelta(days=1),  # set 8 days ago: now late
                              note="Buổi 3/10")

        # A finished one.
        clock(-40, 10)
        done = records.create_record(session, front, customer_id=people[3].id, branch_id=branch.id, model="dental",
                                     title="Lấy cao răng, đánh bóng", owner_employee_id=employee("BS. Minh"),
                                     fields={"chief_complaint": "Cao răng, chảy máu chân răng khi đánh răng"})
        records.update_record(session, doctor, done.id, fields={"diagnosis": "Viêm nướu do cao răng",
                                                                  "indication": "Lấy cao răng 2 hàm, hướng dẫn chải răng"})
        records.add_entry(session, doctor, done.id, kind="visit", body="Lấy cao răng siêu âm 2 hàm, đánh bóng.")
        records.update_record(session, doctor, done.id, status="closed")
    finally:
        timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_records_demo(session, owner, date.today())
    print("Demo records added." if added else "Records already exist; skipped.")


if __name__ == "__main__":
    main()
