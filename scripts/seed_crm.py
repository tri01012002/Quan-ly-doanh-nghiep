"""Demo for customer 360 and leads.

    python scripts/seed_crm.py      # adds to an existing demo database (seed_demo.py calls it too)

Adds:
- a login for the dentist, BS. Minh (bacsi@spa.demo), who writes dental service records;
- 10 leads from Facebook, TikTok, Zalo, Google, Instagram, the website and referrals over the last two months, at every
  stage (new, contacted, consulting, lost with a reason), given to the receptionist Thảo or the manager Hà, some with a
  call-back due today, with notes of the calls and messages;
- consent to keep health data and service records for two customers: one dental (BS. Minh), one skin care (Hoa),
  the older ones already locked.
Skipped if the organization already has customer notes.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import (  # noqa: E402
    Booking, Branch, Customer, CustomerNote, Employee, Membership, Service, ServiceRecord, User,
)
from spa.services import crm, customers, setup  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"

# name, phone, source, interest, stage, owner (letan / quanly / None), days ago, follow-up (days from today), lost reason
LEADS = [
    ("Ngô Thị Kim Chi", "0938111201", "facebook", "Niềng răng trong suốt", "consulting", "letan", 3, 0, None),
    ("Trương Minh Khoa", "0938111202", "tiktok", "Tẩy trắng răng", "contacted", "letan", 6, 0, None),
    ("Lâm Bảo Ngọc", "0938111203", "instagram", "Laser trẻ hóa da", "new", None, 0, None, None),
    ("Phan Thùy Dung", "0938111204", "referral", "Trị liệu cổ vai gáy", "consulting", "quanly", 9, 1, None),
    ("Đặng Quốc Việt", "0938111205", "google", "Cạo vôi răng, khám tổng quát", "new", None, 1, None, None),
    ("Huỳnh Mai Anh", "0938111206", "facebook", "Triệt lông nách", "contacted", "letan", 12, -2, None),
    ("Vũ Hải Yến", "0938111207", "zalo", "Chăm sóc da mụn", "lost", "letan", 35, None, "Giá cao"),
    ("Tạ Đức Thắng", "0938111208", "website", "Bọc răng sứ", "lost", "quanly", 48, None, "Chọn nơi khác"),
    ("Mai Phương Thảo", "0938111209", "tiktok", "Laser trẻ hóa da", "new", None, 0, None, None),
    ("Kiều Anh Tuấn", "0938111210", "referral", "Trị liệu đau lưng", "contacted", "quanly", 20, 3, None),
]
NOTES = {
    "0938111201": [("message", "Khách nhắn fanpage hỏi giá niềng trong suốt, gửi bảng giá và ảnh ca trước/sau.", 3),
                   ("call", "Gọi tư vấn 10 phút: khách răng hơi chen chúc hàm dưới, muốn làm trước Tết. "
                            "Hẹn qua khám miễn phí, khách xin suy nghĩ thêm.", 1)],
    "0938111202": [("call", "Khách hỏi tẩy trắng có ê buốt không. Giải thích quy trình, khách muốn đi cùng bạn.", 5)],
    "0938111204": [("call", "Chị Dung được chị Hân giới thiệu. Đau vai gáy 3 tháng do ngồi máy tính. "
                            "Tư vấn liệu trình 5 buổi, khách hỏi có giảm giá cho người quen không.", 8),
                   ("meeting", "Khách ghé xem phòng trị liệu, rất thích không gian. Chờ khách chốt lịch.", 1)],
    "0938111206": [("call", "Gọi lần 1 không nghe máy.", 12), ("message", "Đã nhắn Zalo giới thiệu gói triệt lông.", 11)],
    "0938111207": [("call", "Khách thấy giá liệu trình mụn cao hơn nơi khác 20%.", 30)],
    "0938111208": [("call", "Khách đã làm răng sứ ở nơi khác gần nhà.", 40)],
    "0938111210": [("call", "Khách đau lưng dưới, làm văn phòng. Hẹn gọi lại sau khi khách xếp lịch công tác.", 18)],
}


def _ctx(session, email: str):
    user_id = session.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
    return resolve_context(session, user_id, None) if user_id else None


def add_crm_demo(session, owner, today) -> bool:
    org = owner.organization_id
    if session.execute(select(CustomerNote.id).where(CustomerNote.organization_id == org).limit(1)).first():
        return False
    tz = timeutil.zone(session.execute(select(Branch.timezone).where(Branch.organization_id == org)).scalars().first())
    now = timeutil.now()

    def at(days_ago: int, hour: int = 10):
        return datetime.combine(today - timedelta(days=days_ago), time(hour), tzinfo=tz)

    # The dentist's login.
    minh = session.execute(select(Employee).where(Employee.organization_id == org,
                                                  Employee.full_name == "BS. Minh")).scalars().first()
    if minh is not None and _ctx(session, "bacsi@spa.demo") is None:
        setup.create_staff_account(session, owner, email="bacsi@spa.demo", full_name="BS. Minh", password=PASSWORD,
                                   role="doctor", branch_id=minh.branch_id, employee_id=minh.id)
    staff = {"letan": _ctx(session, "letan@spa.demo"), "quanly": _ctx(session, "quanly@spa.demo")}

    # Leads.
    for name, phone, source, interest, stage, who, days_ago, follow, reason in LEADS:
        if session.execute(select(Customer.id).where(Customer.organization_id == org, Customer.phone == phone)).first():
            continue
        c = customers.create_customer(session, owner, full_name=name, phone=phone, source=source,
                                      marketing_consent=source != "website")
        c.created_at = at(days_ago, 9)
        c.interest = interest
        ctx = staff.get(who) or owner
        if who:  # given out first: staff only work with their own customers
            crm.update_lead(session, owner, c.id, assigned_user_id=staff[who].user_id if staff.get(who) else None)
        for kind, body, ago in NOTES.get(phone, []):
            crm.add_note(session, ctx, c.id, kind=kind, body=body)
            note = session.execute(select(CustomerNote).where(CustomerNote.customer_id == c.id)
                                   .order_by(CustomerNote.created_at.desc())).scalars().first()
            note.created_at = at(ago, 15)
            c.last_contacted_at = at(ago, 15)
        if stage != c.lead_stage:
            crm.update_lead(session, ctx, c.id, stage=stage, lost_reason=reason)
        if follow is not None:
            c.follow_up_at = datetime.combine(today + timedelta(days=follow), time(9 if follow else 15), tzinfo=tz)
        # The automatic stage notes happened when the contacts did, not now.
        for n in session.execute(select(CustomerNote).where(CustomerNote.customer_id == c.id,
                                                            CustomerNote.created_at >= now)).scalars():
            n.created_at = at(max(days_ago - 1, 0), 16)
        session.commit()

    # Existing customers: hand the open ones to the front desk.
    for c in session.execute(select(Customer).where(Customer.organization_id == org,
                                                    Customer.lead_stage == "booked",
                                                    Customer.assigned_user_id.is_(None))).scalars():
        c.assigned_user_id = staff["letan"].user_id if staff.get("letan") else None
    session.commit()

    add_record_demo(session, org, today, at)
    return True


def add_record_demo(session, org: str, today, at) -> None:
    """Service records with their trade's chart: a dental customer (BS. Minh: tooth chart), a skin care customer
    (Hoa: skin type and concerns) and a neck-and-shoulder therapy customer (Mai: pain scale), with consent."""
    doctor, hoa, mai = (_ctx(session, f"{n}@spa.demo") for n in ("bacsi", "hoa", "mai"))
    branch_tz = timeutil.zone(session.execute(select(Branch.timezone).where(Branch.organization_id == org)).scalars().first())
    for ctx, entries, category, kinds in ((doctor, DENTAL, "dental", ("dental",)),
                                          (hoa, SKIN, "aesthetic", ("spa", "aesthetic")),
                                          (mai, THERAPY, "therapy", ("massage", "therapy"))):
        if ctx is None or not ctx.employee_id:
            continue
        booking = session.execute(select(Booking).join(Service, Service.id == Booking.service_id)
                                  .where(Booking.organization_id == org, Booking.employee_id == ctx.employee_id,
                                         Booking.status == "completed", Service.category.in_(kinds))
                                  .order_by(Booking.start_at.desc())).scalars().first()
        if booking is None:
            continue
        customer = session.get(Customer, booking.customer_id)
        # Earlier visits are counted back from the linked (latest) visit, so the series stays in order; consent
        # was given at the first one.
        start = booking.start_at if booking.start_at.tzinfo else booking.start_at.replace(tzinfo=timezone.utc)
        base = (today - start.astimezone(branch_tz).date()).days
        first = base + max(d for d, *_ in entries if d is not None)
        customer.health_consent_at = at(first, 8)
        session.commit()
        for days_before, title, findings, treatment, advice, chart in entries:
            days_ago = None if days_before is None else base + days_before
            rec = crm.create_record(session, ctx, customer.id, title=title, findings=findings, treatment=treatment,
                                    advice=advice, category=category, chart=chart,
                                    booking_id=booking.id if days_ago is None else None,
                                    record_day=None if days_ago is None else today - timedelta(days=days_ago))
            if category == "aesthetic":  # a made-up skin photo per visit, for the before / after compare
                spots = SKIN_SPOTS[: max(2, len(SKIN_SPOTS) - 7 * entries.index(
                    (days_before, title, findings, treatment, advice, chart)))]
                crm.add_record_file(session, ctx, rec["id"], name=f"da-{title[-6:].strip().replace(' ', '-')}.png",
                                    data=demo_photo(spots))
            row = session.get(ServiceRecord, rec["id"])
            if days_ago is not None:
                row.created_at = at(days_ago, 17)
        session.commit()


SKIN_SPOTS = [(120, 140, 9), (150, 170, 7), (260, 150, 10), (230, 190, 6), (200, 320, 8), (170, 350, 6),
              (250, 340, 9), (140, 250, 5), (280, 260, 7)]


def demo_photo(spots, width: int = 400, height: int = 500) -> bytes:
    """A plain PNG of skin-coloured background with darker spots (no image library needed). Demo only."""
    import struct
    import zlib
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            dark = any((x - cx) ** 2 + (y - cy) ** 2 <= r * r for cx, cy, r in spots)
            row += bytes((217, 160, 140) if dark else (241, 211, 199))
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


DENTAL = [
    (180, "Khám tổng quát, chụp phim", "Cao răng độ 2, sâu men răng 36 mặt nhai. Lợi viêm nhẹ vùng răng cửa dưới.",
     "Cạo vôi, đánh bóng. Hẹn trám 36.", "Chải răng 2 lần/ngày, dùng chỉ nha khoa. Tái khám 6 tháng.",
     {"teeth": {"36": {"state": "caries", "surfaces": "O"}, "46": {"state": "root_canal"},
                "18": {"state": "extract", "note": "Răng khôn mọc lệch"}, "26": {"state": "crown"},
                "41": {"state": "watch", "note": "Lợi viêm"}, "31": {"state": "watch", "note": "Lợi viêm"}}}),
    (170, "Trám răng 36", "Sâu men mặt nhai 36, chưa vào ngà.", "Trám composite A2, kiểm tra khớp cắn.",
     "Không ăn nhai mạnh bên trái trong 24 giờ.", {"teeth": {"36": {"state": "filled", "surfaces": "O"}}}),
    (None, "Khám định kỳ 6 tháng, cạo vôi", "Miếng trám 36 tốt. Cao răng độ 1.", "Cạo vôi, đánh bóng, bôi fluor.",
     "Tái khám sau 6 tháng.", {"teeth": {"41": {"state": "sound"}, "31": {"state": "sound"},
                                          "37": {"state": "watch", "note": "Vết đen rãnh nhai"}}}),
]
SKIN = [
    (21, "Chăm sóc da buổi 1", "Da hỗn hợp thiên dầu, mụn ẩn vùng trán và cằm, lỗ chân lông to vùng mũi.",
     "Làm sạch sâu, lấy nhân mụn, đắp mặt nạ đất sét, điện di vitamin C.",
     "Tránh nắng, dùng sữa rửa mặt dịu nhẹ, không tự nặn mụn. Hẹn buổi 2 sau 2 tuần.",
     {"skin_type": "combination", "fitzpatrick": 3, "concerns": {"acne": 4, "pores": 4, "dehydration": 2}}),
    (None, "Chăm sóc da buổi 2", "Mụn ẩn giảm khoảng một nửa, da bớt dầu.",
     "Làm sạch, tẩy da chết enzyme, mặt nạ cấp ẩm.", "Tiếp tục chống nắng SPF 50. Buổi 3 sau 2 tuần.",
     {"skin_type": "combination", "concerns": {"acne": 2, "pores": 3, "dehydration": 1}}),
]
THERAPY = [
    (28, "Trị liệu cổ vai gáy buổi 1", "Căng cơ thang hai bên, đau khi xoay cổ sang phải. Ngồi máy tính 9 giờ/ngày.",
     "Day ấn, kéo giãn cơ thang, chườm nóng.", "Nghỉ 5 phút mỗi giờ ngồi máy, bài tập xoay vai.",
     {"pain_before": 7, "pain_after": 4, "areas": ["neck", "shoulders"], "pressure": "medium"}),
    (21, "Trị liệu cổ vai gáy buổi 2", "Xoay cổ đỡ đau hơn, còn điểm đau vai phải.",
     "Day ấn điểm đau, giác hơi vai phải.", "Tiếp tục bài tập, chườm ấm buổi tối.",
     {"pain_before": 6, "pain_after": 3, "areas": ["neck", "shoulders", "upper_back"], "pressure": "firm"}),
    (14, "Trị liệu cổ vai gáy buổi 3", "Đau giảm rõ, ngủ ngon hơn.", "Day ấn, kéo giãn, chườm nóng.",
     "Giữ bài tập hằng ngày.", {"pain_before": 4, "pain_after": 2, "areas": ["neck", "shoulders"], "pressure": "medium"}),
    (None, "Trị liệu cổ vai gáy buổi 4", "Còn mỏi nhẹ cuối ngày.", "Thư giãn cơ toàn vùng lưng trên.",
     "Có thể giãn lịch 2 tuần/lần.", {"pain_before": 3, "pain_after": 1, "areas": ["shoulders", "upper_back"],
                                      "pressure": "light"}),
]


def main() -> None:
    with SessionLocal() as session:
        membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
        if membership is None:
            print("No spa yet: run scripts/seed_demo.py first.")
            return
        owner = resolve_context(session, membership.user_id, membership.organization_id)
        branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)).scalars().first()
        today = timeutil.local_today(branch.timezone)
        print("Customer 360 demo added" if add_crm_demo(session, owner, today) else "Customer 360 demo already there")


if __name__ == "__main__":
    main()
