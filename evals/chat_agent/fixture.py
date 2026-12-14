"""A fresh copy of the demo spa for one eval conversation.

Every (case, rep) gets its own SQLite file built here, so no booking, customer or
conversation leaks from one case into another. The clock is frozen at FROZEN_NOW for the
whole run (set once by the runner), so "mai", "thứ 6", "sáng nay" always mean the same days.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, sessionmaker

from spa import models  # noqa: F401  (registers tables)
from spa.db import Base, make_engine
from spa.services import bookings, catalog, channels, customers, employees, knowledge, setup, shifts
from spa.tenancy import resolve_context

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
# Monday. "mai" = Tue 12/01, "thứ 4" = 13/01 (BS. Minh off), "Chủ nhật" = 17/01 (closed).
FROZEN_NOW = datetime(2027, 1, 11, 9, 30, tzinfo=TZ)
MONDAY = FROZEN_NOW.date()

SERVICES = {
    # code: (name, category, minutes, buffer, price, resources)
    "FACIAL": ("Chăm sóc da chuyên sâu", "spa", 60, 15, 500_000, ["room"]),
    "LASER": ("Triệt lông laser nách", "aesthetic", 30, 0, 1_200_000, ["room", "laser_machine"]),
    "MASSAGE": ("Massage body thảo dược", "spa", 90, 15, 650_000, ["room"]),
    "WHITEN": ("Tẩy trắng răng", "dental", 60, 15, 2_500_000, ["dental_chair"]),
    "SCALE": ("Lấy cao răng", "dental", 30, 10, 300_000, ["dental_chair"]),
}

KNOWLEDGE = [
    ("Chính sách đặt cọc và hủy lịch",
     "Không cần đặt cọc cho dịch vụ dưới 1 triệu. Dịch vụ từ 1 triệu trở lên đặt cọc 200.000đ khi đến. "
     "Hủy hoặc đổi lịch trước 2 giờ không mất phí.", "đặt cọc hủy lịch đổi lịch phí"),
    ("Ưu đãi khách mới tháng này",
     "Giảm 20% lần đầu cho dịch vụ chăm sóc da chuyên sâu khi đặt qua Fanpage hoặc Zalo.",
     "ưu đãi khuyến mãi giảm giá khách mới"),
    ("Chăm sóc sau triệt lông laser",
     "Tránh nắng 3 ngày, không tẩy da chết 1 tuần, thoa kem dưỡng ẩm. Có thể tắm bình thường sau 24 giờ.",
     "sau triệt lông chăm sóc kiêng"),
    ("Giờ mở cửa và địa chỉ",
     "Spa Hoa Mộc Quận 1: 12 Lê Lợi, P. Bến Nghé, Quận 1, TP.HCM. Mở cửa 9:00–21:00 từ Thứ Hai đến Thứ Bảy, "
     "Chủ Nhật nghỉ. Có chỗ gửi xe máy miễn phí.", "giờ mở cửa địa chỉ ở đâu gửi xe chủ nhật"),
    ("Triệt lông bao nhiêu buổi",
     "Triệt lông laser thường cần 6–8 buổi, mỗi buổi cách nhau 4–6 tuần. Kết quả khác nhau tùy cơ địa.",
     "triệt lông số buổi liệu trình"),
]

# Existing customers the cases refer to.
HOANG_ANH = ("Lê Hoàng Anh", "0901234562")  # confirmed laser booking tomorrow 10:00
THU_TRANG = ("Nguyễn Thu Trang", "0901234561")  # confirmed facial today 14:00 (privacy case)


def at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(MONDAY + timedelta(days=day_offset), datetime.min.time(), TZ).replace(hour=hour, minute=minute)


@dataclass
class Spa:
    session: Session
    page: object
    zalo: object
    web: object
    services: dict = field(default_factory=dict)  # code -> Service
    staff: dict = field(default_factory=dict)  # name -> Employee
    existing: dict = field(default_factory=dict)  # name -> (customer, booking)

    def account(self, channel: str):
        return {"messenger": self.page, "zalo_oa": self.zalo, "webchat": self.web}[channel]


def build(db_path: Path) -> Spa:
    engine = make_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()

    ids = setup.bootstrap(session, organization_name="Spa Hoa Mộc", branch_name="Quận 1", timezone="Asia/Ho_Chi_Minh",
                          owner_email="owner@spa.eval", owner_name="Chủ spa", owner_password="eval-password")
    owner = resolve_context(session, ids["user_id"], None)
    branch = ids["branch_id"]
    setup.update_branch(session, owner, branch, address="12 Lê Lợi, P. Bến Nghé, Quận 1, TP.HCM", phone="028 3822 1234")

    services = {
        code: catalog.create_service(session, owner, code=code, name=name, category=cat, duration_minutes=minutes,
                                     buffer_minutes=buffer, price_vnd=price, resource_types=resources)
        for code, (name, cat, minutes, buffer, price, resources) in SERVICES.items()
    }
    for i in (1, 2, 3, 4):
        catalog.create_resource(session, owner, branch_id=branch, name=f"Phòng {i}", resource_type="room")
    catalog.create_resource(session, owner, branch_id=branch, name="Máy laser Diode", resource_type="laser_machine")
    for i in (1, 2):
        catalog.create_resource(session, owner, branch_id=branch, name=f"Ghế nha {i}", resource_type="dental_chair")

    staff = {}
    for code, name, dept in [("KTV01", "Hoa", "technician"), ("KTV02", "Mai", "technician"),
                             ("KTV03", "Ngọc", "technician"), ("BS01", "BS. Minh", "doctor")]:
        staff[name] = employees.create_employee(session, owner, branch_id=branch, code=code, full_name=name,
                                                department=dept)
    for name in ("Hoa", "Mai", "Ngọc"):
        skills = [(services["FACIAL"].id, 2), (services["MASSAGE"].id, 2)]
        if name != "Ngọc":
            skills.append((services["LASER"].id, 2))
        employees.set_skills(session, owner, staff[name].id, skills)
    employees.set_skills(session, owner, staff["BS. Minh"].id, [(services["WHITEN"].id, 3), (services["SCALE"].id, 3)])

    plan = []
    for day in range(0, 6):  # Monday..Saturday; Sunday closed
        plan += [
            {"employee_id": staff["Hoa"].id, "start_at": at(day, 9), "end_at": at(day, 18)},
            {"employee_id": staff["Mai"].id, "start_at": at(day, 12), "end_at": at(day, 21)},
            {"employee_id": staff["Ngọc"].id, "start_at": at(day, 9), "end_at": at(day, 17)},
        ]
        if day != 2:  # BS. Minh is off on Wednesday
            plan += [
                {"employee_id": staff["BS. Minh"].id, "start_at": at(day, 8), "end_at": at(day, 12)},
                {"employee_id": staff["BS. Minh"].id, "start_at": at(day, 14), "end_at": at(day, 19)},
            ]
    shifts.create_shifts(session, owner, plan)

    for title, body, tags in KNOWLEDGE:
        knowledge.create_article(session, owner, title=title, body=body, tags=tags)

    existing = {}
    for (name, phone), service, start, employee in [(HOANG_ANH, "LASER", at(1, 10), "Hoa"),
                                                     (THU_TRANG, "FACIAL", at(0, 14), "Mai")]:
        customer = customers.create_customer(session, owner, full_name=name, phone=phone, source="facebook")
        booking, _ = bookings.create_booking(session, owner, branch_id=branch, customer_id=customer.id,
                                             service_id=services[service].id, start_at=start,
                                             employee_id=staff[employee].id, idempotency_key=f"eval-{phone}")
        existing[name] = (customer, booking)

    page = channels.create_account(session, owner, branch_id=branch, channel="messenger",
                                   display_name="Fanpage Spa Hoa Mộc", external_id="EVAL-PAGE", access_token="eval")
    zalo = channels.create_account(session, owner, branch_id=branch, channel="zalo_oa",
                                   display_name="Zalo OA Spa Hoa Mộc", external_id="EVAL-OA", access_token="eval")
    web = channels.create_account(session, owner, branch_id=branch, channel="webchat", display_name="Website")
    session.commit()
    return Spa(session=session, page=page, zalo=zalo, web=web, services=services, staff=staff, existing=existing)


def allowed_amounts() -> set[int]:
    """Money a reply may mention: catalog prices and amounts written in the knowledge base."""
    from spa.ai import guardrails

    amounts = {price for *_, price, _ in SERVICES.values()}
    for _, body, _ in KNOWLEDGE:
        amounts.update(guardrails.money_amounts(body))
    return amounts


def allowed_percents() -> set[float]:
    from spa.ai import guardrails

    return {p for _, body, _ in KNOWLEDGE for p in guardrails.percentages(body)}
