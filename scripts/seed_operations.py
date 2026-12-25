"""Demo for automatic invoices, automations, the website form, marketing, content approval, acceptance and the internal
assistant (seed_demo.py calls it; all names, figures and campaigns are made up).

    python scripts/seed_operations.py    # adds to an existing demo database

The acceptance list is only the list of what to check: every line starts as "Chưa kiểm tra". Skipped if already there.
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, InvoiceSetting, Membership, Ticket, User  # noqa: E402
from spa.services import (  # noqa: E402
    automation, care, companies, customers, guides, invoices, knowledge, kpi, landing, marketing,
    permissions, setup, site_articles, source_report, tickets, web_leads, workspace,
)
from spa.tenancy import resolve_context  # noqa: E402

PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"
MODULES = [
    ("CRM & phân quyền", "2", "Tạo khách, tìm không dấu, gộp trùng, phân loại, phân quyền theo vai trò và cơ sở"),
    ("Kế toán & hóa đơn điện tử", "3", "Thu tiền, công nợ, hoàn tiền, khóa sổ, tự xuất hóa đơn, đối chiếu"),
    ("Chatbot chăm sóc khách hàng", "4.1", "Trả lời theo kho duyệt, chuyển nhân viên, ngoài giờ, chống lộ dữ liệu"),
    ("Trợ lý nội bộ", "4.2", "Trả lời kèm nguồn, đúng quyền, không dùng tài liệu hết hiệu lực"),
    ("Tự động hóa", "4.3", "Tạm dừng, chạy lại, không gửi trùng, có nhật ký"),
    ("Telesales", "5", "Chia khách, nhắc gọi lại, ghi âm theo quyền, báo cáo"),
    ("Website & form", "6", "Hiển thị trên máy tính và điện thoại, form vào CRM, chống gửi lặp và rác"),
    ("Khách quốc tế", "7", "Đa ngôn ngữ, số điện thoại quốc tế, múi giờ"),
    ("Hạ tầng & sao lưu", "8", "Khóa đăng nhập sai, thu hồi quyền, sao lưu và khôi phục"),
    ("Nội dung & kho tài nguyên", "9-11", "Duyệt hai cấp, bác sĩ duyệt, bản dịch, quyền tải tài liệu"),
    ("Hiệu năng", "12", "Đo theo ngưỡng trong hồ sơ kỹ thuật được duyệt"),
]
HANDOVER = [("Mã nguồn hệ thống", "Mã nguồn"), ("Tên miền website", "Tên miền"), ("Tài khoản máy chủ", "Máy chủ"),
            ("Chứng thư số ký hóa đơn", "Chữ ký số"), ("Tài khoản Fanpage và Zalo OA", "Tài khoản"),
            ("Tệp thiết kế gốc: logo, màu, phông chữ", "Thiết kế")]


def add_operations_demo(session, owner, today: date) -> bool:
    org = owner.organization_id
    if session.execute(select(Ticket.id).where(Ticket.organization_id == org)).first():
        return False
    everyday = {str(d): [["08:00", "21:00"]] for d in range(7)}
    branches = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().all()
    for b in branches:
        setup.update_branch(session, owner, b.id, opening_hours=everyday)
    main = next((b for b in branches if b.address), branches[0])

    # Automatic invoices, with the test certificate and the simulated tax authority set up by seed_invoices.py.
    if session.execute(select(InvoiceSetting.id).where(InvoiceSetting.organization_id == org)).first():
        invoices.save_settings(session, owner, auto_issue="paid", auto_summary=True, auto_summary_time="21:30")

    # The owner lets the manager add staff, and turns on sharing out new leads.
    permissions.set_matrix(session, owner, [{"permission": "staff.manage", "role": "manager", "allowed": True}])
    by_email = dict(session.execute(select(User.email, User.id).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == org)).all())
    for email, name, role in (("telesale@spa.demo", "Tuấn (telesale)", "telesale"), ("marketing@spa.demo", "Linh (marketing)", "marketing")):
        if email not in by_email:
            by_email[email] = setup.create_staff_account(session, owner, email=email, full_name=name, password=PASSWORD, role=role,
                                                         branch_id=main.id, employee_id=None).id
    automation.update_rule(session, owner, "lead_assign", enabled=True, config={
        "roles": ["telesale"], "language_users": {"en": [by_email["letan@spa.demo"]]} if "letan@spa.demo" in by_email else {}})
    automation.update_rule(session, owner, "callback_alert", config={"reassign_after_days": 3})

    for n, form in enumerate([
        dict(full_name="Nguyễn Hải Yến", phone="0901234581", interest="Chăm sóc da chuyên sâu", message="Cho mình hỏi lịch cuối tuần",
             utm_source="fb", utm_campaign="Tết 2027"),
        dict(full_name="Sarah Miller", phone="650 253 0101", country="US", language="en", interest="Cấy ghép Implant",
             message="I will be in Da Nang in January.", utm_source="google", utm_campaign="Dental tourism"),
        dict(full_name="Kim Min-ji", phone="010-1234-5601", country="KR", language="ko", interest="Tẩy trắng răng", utm_source="google",
             utm_campaign="Dental tourism"),
        dict(full_name="Promo", phone="0901234589", message="http://spam.example http://spam2.example", website="http://spam.example"),
    ]):
        web_leads.submit(session, org, ip=None, submission_key=f"demo-form-{n:04d}", consent=True, elapsed_seconds=30, page="/site", **form)

    month = today.strftime("%Y-%m")
    for source, reach, visits, cost in (("facebook", 48_000, 1_900, 6_500_000), ("google", 21_000, 1_150, 4_200_000), ("tiktok", 65_000, 800, 3_000_000)):
        source_report.save_metric(session, owner, month=month, source=source, reach=reach, visits=visits, cost_vnd=cost)

    knowledge.create_article(session, owner, title="Quy định đổi ca", audience="internal", tags="đổi ca nghỉ phép",
                             body="Muốn đổi ca phải báo quản lý trước ít nhất 1 ngày.", effective_to=today - timedelta(days=30))
    knowledge.create_article(session, owner, title="Quy định đổi ca của nhân viên", audience="internal", tags="đổi ca nghỉ phép",
                             body="Muốn đổi ca phải báo quản lý trước ít nhất 2 ngày và tự tìm người thay. Đổi trong ngày chỉ khi có lý do sức khỏe.",
                             effective_from=today - timedelta(days=29))
    knowledge.create_article(session, owner, title="Quy trình xử lý khi khách hủy lịch", audience="internal", tags="hủy lịch khách",
                             body="Khách hủy lịch: ghi lý do vào lịch hẹn, hỏi khách ngày muốn đổi, đặt ngày gọi lại nếu khách chưa chọn được.")
    knowledge.create_article(session, owner, title="Giới hạn giảm giá theo cấp", audience="internal", roles="accountant", tags="giảm giá",
                             body="Lễ tân được giảm tối đa 10%. Trên 10% phải có quản lý hoặc chủ spa duyệt.")

    folder = workspace.create_folder(session, owner, space="shared", name="Nhận diện thương hiệu")
    workspace.upload(session, owner, space="shared", folder_id=folder["id"], name="huong-dan-thuong-hieu.md", data=(
        "Màu chủ đạo của thương hiệu là xanh ngọc, mã #0F766E.\n\nLogo luôn chừa khoảng trống quanh bằng chiều cao chữ D.\n\n"
        "Không kéo giãn logo, không đặt logo trên ảnh rối.").encode())

    writer = resolve_context(session, by_email["marketing@spa.demo"], None)
    manager = resolve_context(session, by_email["quanly@spa.demo"], None)

    def piece(title: str, body: str, steps, **more) -> dict:
        item = site_articles.create(session, writer, title=title, body=body, brief="Giới thiệu dịch vụ cho khách mới", channel="Website",
                              kpi="20 khách để lại số điện thoại", deadline=today + timedelta(days=5), show_on_site=True, **more)
        for who, action in steps:
            item = site_articles.act(session, who, item["id"], action)
        return item

    to_review = [(writer, "plan"), (writer, "produce"), (writer, "submit")]
    approved = to_review + [(manager, "approve"), (owner, "approve")]
    published = piece("Lần đầu chăm sóc da cần chuẩn bị gì?",
                      "Bạn nên tẩy trang nhẹ trước khi đến và cho kỹ thuật viên biết các sản phẩm đang dùng.\n"
                      "Buổi đầu mất khoảng 60 phút. Sau khi làm, tránh nắng gắt trong ngày.", approved + [(owner, "publish")])
    english = site_articles.translate(session, writer, published["id"], "en")
    site_articles.update(session, writer, english["id"], title="Your first facial: how to prepare",
                   body="Please remove make-up gently before you come and tell our staff which products you use.\n"
                        "The first visit takes about 60 minutes. Stay out of strong sun for the rest of the day.")
    for who, action in ((writer, "submit"), (manager, "approve"), (owner, "approve"), (owner, "publish")):
        site_articles.act(session, who, english["id"], action)
    piece("Lấy cao răng định kỳ", "Lấy cao răng định kỳ giúp giữ nướu khỏe. Bác sĩ sẽ tư vấn khoảng cách giữa các lần theo tình trạng răng của bạn.",
          to_review + [(manager, "approve")], is_medical=True)
    piece("Video giới thiệu phòng khám", "Kịch bản: quay lễ tân, phòng điều trị, máy móc. Phụ đề tiếng Việt và tiếng Anh.", to_review[:2], kind="video")

    for module, clause, criteria in MODULES:
        tickets.create(session, owner, kind="acceptance", title=f"Nghiệm thu {module}", module=module, clause=clause,
                       details={"criteria": criteria, "version": "V01"})
    for title, category in HANDOVER:
        tickets.create(session, owner, kind="handover", title=title, clause="13", details={"category": category})
    bug = tickets.create(session, owner, kind="bug", title="Ví dụ: phiếu thu in lệch lề trên khổ A5", severity="minor", module="Thu ngân",
                         owner_user_id=by_email["quanly@spa.demo"], deadline=today + timedelta(days=3),
                         details={"steps": "Thu ngân → Phiếu → In, chọn khổ A5", "expected": "Chữ nằm trọn trong khổ giấy", "found_in": "V01"})
    tickets.move(session, owner, bug["id"], "fixing")
    change = tickets.create(session, manager, kind="change", title="Ví dụ: thêm báo cáo theo ca làm", module="Báo cáo", clause="17", details={
        "reason": "Quản lý muốn so doanh thu ca sáng và ca chiều", "impact": "Trang Báo cáo", "schedule": "Thêm 3 ngày", "cost_vnd": 0})
    tickets.move(session, manager, change["id"], "pending")

    # Company and brand, KPI targets, a campaign with its content and landing page, call guides, care tasks.
    company = companies.create(session, owner, name="Công ty TNHH Nha khoa & Spa Mẫu (DỮ LIỆU MẪU)", brand="Danama", tax_code="0000000000")
    for b in branches:
        setup.update_branch(session, owner, b.id, company_id=company["id"])
    for metric, target in (("revenue", 300_000_000), ("new_customers", 60), ("bookings", 150)):
        kpi.decide(session, owner, kpi.propose(session, manager, month=month, metric=metric, target_value=target).id, approve=True)
    guides.add_starters(session, owner)
    care.update_settings(session, owner, auto_tasks=True)
    plan = marketing.create_campaign(
        session, writer, name="Nụ cười đón Tết", branch_id=main.id, objective="Tăng khách làm răng trước Tết", audience="Khách 25-45 tuổi tại Đà Nẵng",
        message="Làm răng sớm, kịp đón Tết", platforms=["facebook", "website"], start_day=today - timedelta(days=5),
        end_day=today + timedelta(days=30), budget_vnd=20_000_000, target_leads=60, target_bookings=30, target_revenue_vnd=150_000_000)
    marketing.submit_campaign(session, writer, plan["id"])
    marketing.decide_campaign(session, owner, plan["id"], approve=True)
    marketing.move_campaign(session, writer, plan["id"], "running")
    post = marketing.create_content(session, writer, title="5 việc nên làm trước khi tẩy trắng răng", campaign_id=plan["id"], platforms=["facebook"],
                                    is_medical=True, body="Khám và lấy cao răng trước, báo bác sĩ nếu răng đang ê buốt.",
                                    publish_on=today + timedelta(days=2))
    marketing.move_content(session, writer, post["id"], "submit")
    marketing.create_content(session, writer, title="Video hậu trường phòng khám", kind="short_video", campaign_id=plan["id"], platforms=["facebook"],
                             due_on=today + timedelta(days=4))
    page = landing.save_page(session, writer, None, title="Nụ cười đón Tết", slug="don-tet", branch_id=main.id, campaign_id=plan["id"],
                             intro="Khám và tư vấn trước Tết, chọn giờ phù hợp với bạn.", show_prices=True,
                             privacy_text="Tôi đồng ý để cơ sở lưu thông tin này để liên hệ tư vấn.")
    landing.publish(session, owner, page["id"], True)

    # A call-back nobody made, for the overdue alert.
    late = customers.create_customer(session, owner, full_name="Hoàng Thị Lan", phone="0901234576", source="facebook",
                                     interest="Massage body thảo dược", branch_id=main.id, assigned_user_id=by_email["letan@spa.demo"],
                                     lead_status="follow_up", next_follow_up_on=today - timedelta(days=1))
    session.refresh(late)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    print("Added." if add_operations_demo(session, owner, date.today()) else "Already there; skipped.")


if __name__ == "__main__":
    main()
