"""Demo data for trying the management UI: one spa, staff, shifts for today and tomorrow, bookings, chats.

    python -m alembic upgrade head
    python scripts/seed_demo.py

Only runs on an empty database. Logins (password Demo-spa-2026), as in the acceptance test sheet:
    owner@spa.demo       chủ spa (toàn hệ thống)
    quanly@spa.demo      quản lý (chi nhánh Danama)
    letan@spa.demo       lễ tân
    hoa@spa.demo         kỹ thuật viên (chỉ thấy lịch của mình)
    mai@spa.demo         kỹ thuật viên
    ngoc@spa.demo        kỹ thuật viên, trưởng massage
    bacsi@spa.demo       bác sĩ
    ketoan@spa.demo      kế toán trưởng (toàn hệ thống): duyệt hoàn tiền, cấu hình hoa hồng, khóa sổ, xem lịch sử
    ketoanvien@spa.demo  kế toán (toàn hệ thống)
    thungan@spa.demo     thu ngân (chi nhánh Danama): thu tiền, phiếu thu, chốt két
    bacsi.apec@spa.demo  bác sĩ chi nhánh APEC (chỉ nha khoa)
    letan.apec@spa.demo  lễ tân chi nhánh APEC
    telesale@spa.demo    telesale (nhận khách mới tự chia)
    marketing@spa.demo   marketing (soạn nội dung, chi phí quảng cáo)
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, update  # noqa: E402

from spa import models, timeutil  # noqa: E402,F401
from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Conversation, Message, Organization, OutboundMessage  # noqa: E402
from spa.services import (  # noqa: E402
    bookings, catalog, channels, conversations, customers, employees, knowledge, setup, shifts,
)
from spa.tenancy import resolve_context  # noqa: E402

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"


def main() -> None:
    session = SessionLocal()
    if session.execute(select(Organization.id)).first():
        print("Database already has data; seed skipped.")
        return
    real_now = datetime.now(TZ)
    today = real_now.date()

    def at(hour: int, minute: int = 0, days: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=days), datetime.min.time(), TZ).replace(hour=hour, minute=minute)

    # Write the day's earlier bookings as if it were 6:00, then replay check-ins and completions.
    timeutil.set_clock(lambda: at(6).astimezone(ZoneInfo("UTC")))
    ids = setup.bootstrap(session, organization_name="Danama", branch_name="Danama",
                          timezone="Asia/Ho_Chi_Minh", owner_email="owner@spa.demo", owner_name="Chủ spa",
                          owner_password=PASSWORD)
    owner = resolve_context(session, ids["user_id"], None)
    branch = ids["branch_id"]
    session.get(Branch, branch).created_at = at(9, days=-400)  # the first branch: before APEC, added further down
    session.commit()

    svc = {
        "facial": catalog.create_service(session, owner, code="FACIAL", name="Chăm sóc da chuyên sâu", category="spa",
                                         description="Làm sạch sâu, tẩy tế bào chết, đắp mặt nạ và massage mặt, giúp da sáng mịn.",
                                         duration_minutes=60, buffer_minutes=15, price_vnd=500_000,
                                         resource_types=["room"]),
        "laser": catalog.create_service(session, owner, code="LASER", name="Triệt lông laser nách",
                                        category="aesthetic", description="Công nghệ laser Diode, nhẹ nhàng, hạn chế lông mọc lại.",
                                        duration_minutes=30, price_vnd=1_200_000,
                                        resource_types=["room", "laser_machine"]),
        "massage": catalog.create_service(session, owner, code="MASSAGE", name="Massage body thảo dược",
                                          category="massage", description="Massage toàn thân với túi thảo dược ấm, giảm mỏi cơ.", duration_minutes=90, buffer_minutes=15, price_vnd=650_000,
                                          resource_types=["room"]),
        "whitening": catalog.create_service(session, owner, code="WHITEN", name="Tẩy trắng răng", category="dental",
                                            description="Tẩy trắng tại phòng khám bằng đèn chuyên dụng, răng trắng sáng sau một buổi.",
                                            duration_minutes=60, buffer_minutes=15, price_vnd=2_500_000,
                                            resource_types=["dental_chair"]),
        "scaling": catalog.create_service(session, owner, code="SCALE", name="Lấy cao răng", category="dental",
                                          description="Lấy sạch cao răng, đánh bóng, giúp nướu khỏe và hơi thở thơm mát.",
                                          duration_minutes=30, buffer_minutes=10, price_vnd=300_000,
                                          resource_types=["dental_chair"]),
        "implant": catalog.create_service(session, owner, code="IMPLANT", name="Cấy ghép Implant", category="dental",
                                          description="Cấy trụ implant thay răng mất, phục hình sứ trên trụ.",
                                          duration_minutes=90, buffer_minutes=15, price_vnd=15_000_000,
                                          resource_types=["dental_chair"]),
    }
    for i in (1, 2, 3, 4):
        catalog.create_resource(session, owner, branch_id=branch, name=f"Phòng {i}", resource_type="room")
    catalog.create_resource(session, owner, branch_id=branch, name="Máy laser Diode", resource_type="laser_machine")
    for i in (1, 2):
        catalog.create_resource(session, owner, branch_id=branch, name=f"Ghế nha {i}", resource_type="dental_chair")

    staff = {}
    for code, name, dept in [("KTV01", "Hoa", "technician"), ("KTV02", "Mai", "technician"),
                             ("KTV03", "Ngọc", "technician"), ("BS01", "BS. Minh", "doctor"),
                             ("LT01", "Thảo", "reception"), ("TS01", "Tuấn", "telesale")]:
        staff[name] = employees.create_employee(session, owner, branch_id=branch, code=code, full_name=name,
                                                department=dept)
    for name in ("Hoa", "Mai", "Ngọc"):
        employees.set_skills(session, owner, staff[name].id,
                             [(svc["facial"].id, 2), (svc["massage"].id, 2)] + ([(svc["laser"].id, 2)]
                                                                                 if name != "Ngọc" else []))
    employees.set_skills(session, owner, staff["BS. Minh"].id,
                         [(svc["whitening"].id, 3), (svc["scaling"].id, 3), (svc["implant"].id, 3)])
    setup.update_branch(session, owner, branch, address="274 đường 2 tháng 9, Đà Nẵng")
    accounts = {}
    for email, full_name, role, branch_id, employee in [
        ("quanly@spa.demo", "Quản lý Hà", "manager", branch, None),
        ("letan@spa.demo", "Thảo", "receptionist", branch, "Thảo"),
        ("thungan@spa.demo", "Bảo (thu ngân)", "cashier", branch, None),
        ("hoa@spa.demo", "Hoa", "technician", branch, "Hoa"),
        ("bacsi@spa.demo", "BS. Minh", "doctor", branch, "BS. Minh"),
        # From the start: they look after some of this month's customers (scripts/demo_live.py, IN_CHARGE).
        ("telesale@spa.demo", "Tuấn (telesale)", "telesale", branch, None),
        ("marketing@spa.demo", "Linh (marketing)", "marketing", branch, None),
    ]:  # mai@, ngoc@ and ketoan@ come with their employees and payroll in scripts/seed_roles.py
        accounts[email] = setup.create_staff_account(
            session, owner, email=email, full_name=full_name, password=PASSWORD, role=role, branch_id=branch_id,
            employee_id=staff[employee].id if employee else None)

    plan = []
    for days in (0, 1, 2):
        plan += [
            {"employee_id": staff["Hoa"].id, "start_at": at(9, days=days), "end_at": at(18, days=days)},
            {"employee_id": staff["Mai"].id, "start_at": at(12, days=days), "end_at": at(21, days=days)},
            {"employee_id": staff["Ngọc"].id, "start_at": at(9, days=days), "end_at": at(17, days=days)},
            {"employee_id": staff["BS. Minh"].id, "start_at": at(8, days=days), "end_at": at(12, days=days)},
            {"employee_id": staff["BS. Minh"].id, "start_at": at(14, days=days), "end_at": at(19, days=days)},
            {"employee_id": staff["Thảo"].id, "start_at": at(8, days=days), "end_at": at(17, days=days)},
        ]
    shifts.create_shifts(session, owner, plan)

    people = [("Nguyễn Thu Trang", "0901234561", "facebook"), ("Lê Hoàng Anh", "0901234562", "zalo"),
              ("Phạm Mỹ Linh", "0901234563", "facebook"), ("Trần Quốc Bảo", "0901234564", "website"),
              ("Võ Ngọc Hân", "0901234565", "referral"), ("Đỗ Minh Thư", "0901234566", "tiktok"),
              ("Bùi Thanh Vân", "0901234567", "walk_in"), ("Hồ Gia Huy", "0901234568", "facebook")]
    cust = [customers.create_customer(session, owner, full_name=n, phone=p, source=s, marketing_consent=True)
            for n, p, s in people]
    seq = iter(range(1, 1000))

    def book(service, customer, start, employee=None, hold=False, channel="phone"):
        booking, _ = bookings.create_booking(
            session, owner, branch_id=branch, customer_id=cust[customer].id, service_id=svc[service].id,
            start_at=start, employee_id=staff[employee].id if employee else None, hold=hold, channel=channel,
            idempotency_key=f"seed-{next(seq):04d}")
        return booking

    todays = [
        book("facial", 0, at(9), "Hoa", channel="messenger"),
        book("laser", 1, at(10, 30), "Hoa", channel="zalo"),
        book("massage", 2, at(9, 30), "Ngọc", channel="walk_in"),
        book("scaling", 3, at(8, 30), "BS. Minh", channel="phone"),
        book("whitening", 4, at(15), "BS. Minh", channel="website"),
        book("facial", 5, at(13), "Mai", channel="messenger"),
        book("massage", 6, at(16), "Mai", channel="phone"),
        book("facial", 7, at(14), "Ngọc", channel="tiktok"),
        book("laser", 0, at(10, 0, days=1), "Hoa", channel="messenger"),
        book("facial", 2, at(14, 0, days=1), "Mai", channel="zalo"),
        book("whitening", 1, at(9, 0, days=1), "BS. Minh", channel="phone"),
    ]
    # Replay the morning up to the real time: who arrived, who finished, who did not come.
    for booking in todays[:8]:
        if booking.end_at.astimezone(TZ) <= real_now:
            timeutil.set_clock(lambda b=booking: b.start_at)
            if booking is todays[3]:
                timeutil.set_clock(lambda b=booking: b.start_at + timedelta(minutes=20))
                bookings.mark_no_show(session, owner, booking.id)
                continue
            bookings.check_in(session, owner, booking.id)
            timeutil.set_clock(lambda b=booking: b.end_at)
            bookings.complete(session, owner, booking.id)
        elif booking.start_at.astimezone(TZ) <= real_now:
            timeutil.set_clock(lambda b=booking: b.start_at)
            bookings.check_in(session, owner, booking.id)
    timeutil.set_clock(None)

    knowledge.create_article(session, owner, title="Chính sách đặt cọc và hủy lịch",
                             body="Không cần đặt cọc cho dịch vụ dưới 1 triệu. Hủy hoặc đổi lịch trước 2 giờ không mất phí.",
                             tags="đặt cọc hủy lịch đổi lịch")
    knowledge.create_article(session, owner, title="Ưu đãi khách mới tháng này",
                             body="Giảm 20% lần đầu cho dịch vụ chăm sóc da chuyên sâu khi đặt qua Fanpage hoặc Zalo.",
                             tags="ưu đãi khuyến mãi giảm giá khách mới")
    knowledge.create_article(session, owner, title="Chăm sóc sau triệt lông laser",
                             body="Tránh nắng 3 ngày, không tẩy da chết 1 tuần, thoa kem dưỡng ẩm.",
                             tags="sau triệt lông chăm sóc")

    page = channels.create_account(session, owner, branch_id=branch, channel="messenger", display_name="Fanpage Danama",
                                   external_id="DEMO-PAGE", access_token="demo")
    zalo = channels.create_account(session, owner, branch_id=branch, channel="zalo_oa", display_name="Zalo OA Danama",
                                   external_id="DEMO-OA", access_token="demo")
    web = channels.create_account(session, owner, branch_id=branch, channel="webchat", display_name="Website")

    def chat(account, user, name, lines):
        conversation = None
        for sender, text in lines:
            if sender == "customer":
                conversation = channels.receive_customer_message(session, account, external_user_id=user, text=text,
                                                                 external_message_id=None, display_name=name).conversation
            else:
                conversations.add_outbound(session, conversation, text=text, sender_type=sender)
                session.commit()
        session.execute(update(Message).where(Message.conversation_id == conversation.id).values(processed_at=timeutil.now()))
        session.commit()
        return conversation

    c1 = chat(page, "psid-1", "Trang Nguyễn", [
        ("customer", "Chị muốn hỏi chăm sóc da giá sao em"),
        ("ai", "Dạ em là trợ lý ảo của Danama ạ. Chăm sóc da chuyên sâu bên em 500.000đ, 60 phút ạ. "
               "Khách mới đặt qua Fanpage được giảm 20% lần đầu. Chị muốn đặt hôm nào ạ?"),
        ("customer", "Chiều mai 2h được không em, chị tên Trang sđt 0901234561"),
        ("ai", "Dạ em giữ chỗ cho chị 14:00 ngày mai, chăm sóc da chuyên sâu 500.000đ. Chị xác nhận giúp em nhé?"),
    ])
    c1.customer_id = cust[0].id
    ai_booking = book("facial", 0, at(14, 0, days=1), "Hoa", channel="messenger")
    ai_booking.conversation_id = c1.id
    c2 = chat(zalo, "zalo-2", "Hoàng Anh", [
        ("customer", "Em vừa triệt lông hôm qua giờ bị sưng đỏ, có sao không ạ"),
        ("ai", "Dạ câu hỏi này cần bác sĩ/chuyên viên trả lời trực tiếp để đảm bảo an toàn cho anh/chị. "
               "Em đã chuyển cho chuyên viên, anh/chị chờ ít phút ạ."),
    ])
    c2.mode, c2.needs_human, c2.handoff_reason, c2.customer_id = "human", True, "medical_question", cust[1].id
    c3 = chat(page, "psid-3", "Gia Huy", [
        ("customer", "Cho mình gặp nhân viên tư vấn"),
        ("ai", "Dạ em đã báo nhân viên tư vấn, anh/chị chờ em một chút để nhân viên trả lời trực tiếp ạ."),
    ])
    c3.mode, c3.needs_human, c3.handoff_reason = "human", True, "customer_requested_human"
    chat(web, "web-4", "Khách web", [
        ("customer", "Spa mở cửa mấy giờ vậy?"),
        ("ai", "Dạ em là trợ lý ảo của Danama ạ. Spa mở cửa từ 8:00 đến 21:00 hằng ngày ạ."),
    ])
    session.commit()
    # Demo channels are not real: mark queued sends as delivered so the job worker does not try to send them.
    session.execute(update(OutboundMessage).values(status="sent", sent_at=timeutil.now()))
    session.execute(update(Message).where(Message.delivery_status == "pending").values(delivery_status="sent"))
    session.commit()
    from scripts.seed_commission import add_commission_demo

    add_commission_demo(session, owner, today)  # rates + last month, ready to close
    from scripts.seed_calls import add_call_demo

    add_call_demo(session, owner, today)  # hotline, a week of calls, three sample scored calls
    from scripts.seed_time_clock import add_time_clock_demo

    add_time_clock_demo(session, owner, today)  # fingerprint device, four days of shifts and punches
    from scripts.seed_leave import add_leave_demo

    add_leave_demo(session, owner, today)  # two approved leaves, two waiting for a decision
    from scripts import demo_live

    demo_live.add_history(session, owner, today)  # this month's visits so far; the steps below pay and stock them
    from scripts.seed_feedback import add_feedback_demo

    add_feedback_demo(session, owner, today)  # customer scores for recent visits, one low
    from scripts.seed_finance import add_finance_demo

    add_finance_demo(session, owner, today)  # treatment plans, payments, drawer closings, one debt
    from scripts.seed_stock import add_stock_demo

    add_stock_demo(session, owner, today)  # suppliers, stock and usage, lab orders, a month of expenses
    from scripts.seed_recalls import add_recall_demo

    add_recall_demo(session, owner, today)  # recall rules, customers due for their 6-month check-up
    from scripts.seed_commission import add_assistant_demo

    add_assistant_demo(session, owner, today)  # dental assistant and collaborator on recent dental visits
    from scripts.seed_roles import add_roles_demo

    add_roles_demo(session, owner, today)  # department heads, more staff logins, customer app on, payroll month
    from scripts.seed_workspace import add_workspace_demo

    add_workspace_demo(session, owner, today)  # staff chats and shared documents
    from scripts.seed_crm import add_crm_demo

    add_crm_demo(session, owner, today)  # leads at every stage, notes, a dentist login, service records
    from scripts.seed_records import add_records_demo

    add_records_demo(session, owner, today)  # service records per business model, follow-ups (Hồ sơ tab)
    from scripts.seed_branches import add_branches_demo

    add_branches_demo(session, owner, today)  # APEC: dental only; Danama staff limited to their models
    from spa.services import commission_policy

    commission_policy.apply_dental(session, owner)  # dental services added above get their commission group
    # APEC's own month: visits, payments, drawer, stock, expenses, punches and leave up to last night.
    apec = session.execute(select(Branch.id).where(Branch.name == "APEC")).scalar_one()
    demo_live.catch_up(session, owner, until=at(0).astimezone(ZoneInfo("UTC")), branch_ids=[apec])
    from scripts.seed_invoices import add_invoice_demo

    add_invoice_demo(session, owner, today)  # invoice settings, a test certificate, this month's invoices so far
    # Last, so the add-ons above (which book for every customer) leave these as leads.
    # Leads not booked yet, to try classification, hand-over and call-backs (Khách hàng tab).
    reception_id = accounts["letan@spa.demo"].id
    # The first customers get somebody who looks after them (staff only see their own); two stay for the manager to give.
    for customer, email in zip(cust, ("letan", "letan", "letan", "letan", "telesale", "telesale")):
        customers.update_customer(session, owner, customer.id, assigned_user_id=accounts[f"{email}@spa.demo"].id)
    leads = [
        ("Phan Thị Kim Ngân", "0901234571", "facebook", "Massage cổ vai gáy", "new", "normal", None, None),
        ("Lý Văn Tài", "0901234572", "tiktok", "Tẩy trắng răng", "contacted", "potential", reception_id, None),
        ("Mai Thanh Hương", "0901234573", "zalo", "Triệt lông nách", "follow_up", "potential", reception_id, 0),
        ("Đỗ Quốc Việt", "0901234574", "google", "Lấy cao răng", "declined", "normal", None, None),
        ("Trương Bảo Ngọc", "0901234575", "referral", "Gói massage VIP", "follow_up", "vip", reception_id, 2),
    ]
    for name, phone, source, interest, status, tier, assignee, follow_days in leads:
        lead = customers.create_customer(
            session, owner, full_name=name, phone=phone, source=source, interest=interest, tier=tier,
            assigned_user_id=assignee, branch_id=branch, marketing_consent=source != "google",
            notes=f"Khách hỏi về {interest.lower()} qua {source}.")
        if status != "new":
            customers.add_note(session, owner, lead.id, kind="call",
                               body="Đã gọi tư vấn giá, khách hẹn suy nghĩ thêm." if status != "declined"
                               else "Khách báo đã làm ở nơi khác, không cần nữa.",
                               lead_status=status,
                               next_follow_up_on=today + timedelta(days=follow_days) if follow_days is not None else None)

    # A second record of one person (another phone, one digit off), with a merge request waiting for a manager
    # (Khách hàng → Gộp / Đã xóa), and a lead record entered by mistake, removed (soft) with its reason.
    from spa.services import customer_lifecycle

    twin = customers.create_customer(session, owner, full_name="Tran Quoc Bao", phone="0901234594", source="facebook",
                                     interest="Niềng răng", branch_id=branch, assigned_user_id=reception_id,
                                     notes="Khách nhắn Facebook hỏi niềng răng, số mới.")
    reception_ctx = resolve_context(session, reception_id, None)
    customer_lifecycle.request_merge(session, reception_ctx, keep_id=cust[3].id, merge_id=twin.id,
                                     reason="Cùng tên, số điện thoại khác một chữ số: khách đổi số")
    typo = customers.create_customer(session, owner, full_name="Khách thử nhập nhầm", phone="0901234599",
                                     source="other", branch_id=branch)
    customer_lifecycle.hide(session, owner, typo.id, "Nhập nhầm khi tập huấn lễ tân")
    from scripts.seed_accounting import add_accounting_demo

    add_accounting_demo(session, owner, today)  # accounting sync, a hand-changed entry, a refused e-invoice, VAT to approve

    from scripts.seed_operations import add_operations_demo

    add_operations_demo(session, owner, today)  # automatic invoices, automations, website forms, content, acceptance

    demo_live.catch_up(session, owner)  # today so far, both branches; scripts/demo_live.py goes on from here
    demo_live.settle_customer_dates(session)

    print(f"Demo data created for {today}. Log in as owner@spa.demo / {PASSWORD}")


if __name__ == "__main__":
    main()
