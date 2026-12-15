"""Demo for the internal workspace: staff chats and documents.

    python scripts/seed_workspace.py      # adds to an existing demo database (seed_demo.py calls it too)

Adds:
- chat groups "Cả spa Danama" (everyone), "Nhóm massage – trị liệu" (Ngọc, Hoa, Mai) and "Quản lý" (owner, manager,
  accountant), a direct chat between the manager and Hoa, all with a few messages; one unread message for Hoa;
- shared folders: "Quy trình & biểu mẫu" (everyone views, managers edit), "Nhân sự" (manager and owner only),
  "Kế toán" (made by the accountant), "Massage – trị liệu" (the team edits), with a few small sample files;
- a personal file for Hoa.
Skipped if the organization already has a chat.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import ChatMember, ChatMessage, ChatRoom, Membership, User  # noqa: E402
from spa.services import workspace  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

PROCEDURE = """QUY TRÌNH ĐÓN KHÁCH – DANAMA (bản mẫu demo)

1. Chào khách trong 10 giây, mời nước, xác nhận tên và dịch vụ đã đặt.
2. Kiểm tra phiếu đồng ý xử lý dữ liệu và tiền sử dị ứng trước dịch vụ.
3. Đưa khách vào phòng đúng giờ; trễ quá 10 phút thì báo trưởng nhóm.
4. Sau dịch vụ: dặn chăm sóc tại nhà, hẹn buổi sau, mời khách chấm điểm trên app.
"""
MASSAGE = """PHÁC ĐỒ TRỊ LIỆU CỔ VAI GÁY 60 PHÚT (bản mẫu demo)

- 5 phút: hỏi vùng đau, mức đau 1–10, chống chỉ định (huyết áp, thai kỳ, chấn thương mới).
- 10 phút: chườm nóng thảo dược vùng vai gáy.
- 30 phút: day ấn huyệt Phong trì, Kiên tỉnh, Thiên tông; kéo giãn cơ thang.
- 10 phút: ấn điểm đau, xoa bóp thư giãn.
- 5 phút: hướng dẫn 3 bài giãn cơ tại nhà, ghi lại mức đau sau buổi.
"""
CHECKLIST = "Hạng mục,Sáng,Chiều,Người kiểm tra\nKhăn sạch đủ cơ số,,,\nDầu massage còn trên 30%,,,\nMáy xông đá nóng,,,\nPhòng đã khử khuẩn,,,\n"
LEAVE_FORM = """MẪU ĐƠN XIN NGHỈ (dùng khi không gửi được trên hệ thống)

Họ tên: ................................  Bộ phận: ......................
Nghỉ từ ngày ...../...../........ đến ngày ...../...../........
Loại nghỉ: phép năm / việc riêng / ốm / không lương
Lý do: .......................................................................
Người nhận bàn giao việc: .....................................................
"""
COSTS = "Tháng,Khoản,Số tiền (đ),Ghi chú\n{m},Tiền thuê mặt bằng,45000000,Chuyển khoản ngày 05\n{m},Điện nước,6800000,\n{m},Mỹ phẩm nhập,18500000,Hóa đơn GTGT đủ\n"
CERT = "Chứng chỉ hành nghề kỹ thuật viên xoa bóp – bản chụp demo (không phải giấy tờ thật)."


def _ctx(session, email: str):
    user_id = session.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
    return resolve_context(session, user_id, None) if user_id else None


def _talk(session, room_id: str, lines, start) -> None:
    """Send ``lines`` [(ctx, text, minutes after start)] and date them back, so the chat looks lived in."""
    for who, text, minutes in lines:
        msg = workspace.send(session, who, room_id, body=text)
        row = session.get(ChatMessage, msg["id"])
        row.created_at = start + timedelta(minutes=minutes)
    room = session.get(ChatRoom, room_id)
    for m in session.execute(select(ChatMessage).where(ChatMessage.room_id == room_id,
                                                       ChatMessage.sender_user_id.is_(None))).scalars():
        m.created_at = start - timedelta(minutes=5)
    room.last_message_at = start + timedelta(minutes=max(m for _, _, m in lines))
    session.commit()


def add_workspace_demo(session, owner, today) -> bool:
    if session.execute(select(ChatRoom.id).where(ChatRoom.organization_id == owner.organization_id)).first():
        return False
    people = {e: _ctx(session, f"{e}@spa.demo") for e in ("quanly", "ketoan", "ngoc", "hoa", "mai", "letan")}
    if any(c is None for c in people.values()):
        return False
    mgr, acc, ngoc, hoa, mai, letan = (people[k] for k in ("quanly", "ketoan", "ngoc", "hoa", "mai", "letan"))
    everyone = list(session.execute(select(Membership.user_id).where(
        Membership.organization_id == owner.organization_id, Membership.status == "active")).scalars())
    morning = timeutil.now().replace(hour=1, minute=0, second=0, microsecond=0)   # 08:00 in Vietnam
    yesterday = morning - timedelta(days=1)

    all_hands = workspace.create_group(session, owner, name="Cả spa Danama", user_ids=everyone)
    _talk(session, all_hands["id"], [
        (owner, "Chào cả nhà! Từ nay mình trao đổi công việc trong mục Tin nhắn này, tài liệu chung để ở mục Tài liệu nhé.", 0),
        (mgr, "Lịch ca tuần sau đã xếp xong, mọi người xem ở Lịch của tôi. Ai cần đổi ca nhắn riêng chị.", 12),
        (letan, "Dạ em nhận. Hôm nay có 3 khách đặt qua app, em đã xác nhận hết rồi ạ.", 30),
        (hoa, "Dạ em đã xem lịch ạ 👍", 41),
    ], yesterday)

    team = workspace.create_group(session, ngoc, name="Nhóm massage – trị liệu", user_ids=[hoa.user_id, mai.user_id])
    _talk(session, team["id"], [
        (ngoc, "Chiều nay khách Mỹ Linh trị liệu cổ vai gáy 16:00, Hoa làm nha. Phác đồ chị để trong Tài liệu › Massage – trị liệu.", 0),
        (hoa, "Dạ em nhận rồi chị.", 3),
        (mai, "Dầu massage phòng 2 sắp hết, em báo kho rồi ạ.", 20),
        (ngoc, "Ok em. Cuối ngày nhớ điền checklist phòng nha cả nhóm.", 25),
    ], morning)

    leaders = workspace.create_group(session, owner, name="Quản lý", user_ids=[mgr.user_id, acc.user_id])
    _talk(session, leaders["id"], [
        (acc, "Em đã chốt hoa hồng tháng trước, chiều nay em chốt bảng lương và ghi chi phí lương.", 0),
        (owner, "Ok em, chốt xong gửi anh bảng tổng để duyệt chuyển khoản.", 15),
        (mgr, "Tháng này có 2 đơn nghỉ phép chờ duyệt, em xử lý trong hôm nay.", 22),
    ], morning)

    direct = workspace.open_direct(session, mgr, hoa.user_id)
    _talk(session, direct["id"], [
        (mgr, "Hoa ơi, thứ 7 tuần sau em làm thêm ca chiều được không? Khách đặt kín.", 60),
    ], morning)
    # Everyone has read everything except Hoa's message from the manager (one unread in her badge).
    now = timeutil.now()
    for member in session.execute(select(ChatMember).join(ChatRoom, ChatRoom.id == ChatMember.room_id).where(
            ChatRoom.organization_id == owner.organization_id)).scalars():
        member.last_read_at = now
    hoa_direct = session.execute(select(ChatMember).where(ChatMember.room_id == direct["id"],
                                                          ChatMember.user_id == hoa.user_id)).scalar_one()
    hoa_direct.last_read_at = None
    session.commit()

    # Documents.
    month = (today.replace(day=1) - timedelta(days=1)).strftime("%m/%Y")
    proc = workspace.create_folder(session, owner, space="shared", name="Quy trình & biểu mẫu")
    workspace.set_access(session, owner, proc["id"], [{"kind": "everyone", "level": "view"},
                                                      {"kind": "role", "value": "manager", "level": "edit"}])
    workspace.upload(session, owner, space="shared", folder_id=proc["id"], name="Quy trình đón khách.txt",
                     data=PROCEDURE.encode())
    forms = workspace.create_folder(session, owner, space="shared", name="Biểu mẫu", parent_id=proc["id"])
    workspace.upload(session, mgr, space="shared", folder_id=forms["id"], name="Mẫu đơn xin nghỉ.txt",
                     data=LEAVE_FORM.encode())

    hr = workspace.create_folder(session, mgr, space="shared", name="Nhân sự")
    workspace.upload(session, mgr, space="shared", folder_id=hr["id"], name="Danh sách hợp đồng sắp hết hạn.csv",
                     data="Nhân viên,Hết hạn\nMai,30/06/2027\nTuấn,15/03/2027\n".encode("utf-8-sig"))

    books = workspace.create_folder(session, acc, space="shared", name="Kế toán")
    workspace.upload(session, acc, space="shared", folder_id=books["id"], name=f"Chi phí cố định {month.replace('/', '-')}.csv",
                     data=COSTS.format(m=month).encode("utf-8-sig"))

    therapy = workspace.create_folder(session, owner, space="shared", name="Massage – trị liệu")
    workspace.set_access(session, owner, therapy["id"], [
        {"kind": "user", "value": ngoc.user_id, "level": "edit"},
        {"kind": "user", "value": hoa.user_id, "level": "view"},
        {"kind": "user", "value": mai.user_id, "level": "view"},
        {"kind": "role", "value": "manager", "level": "view"},
    ])
    workspace.upload(session, ngoc, space="shared", folder_id=therapy["id"], name="Phác đồ trị liệu cổ vai gáy.txt",
                     data=MASSAGE.encode())
    workspace.upload(session, ngoc, space="shared", folder_id=therapy["id"], name="Checklist phòng trị liệu.csv",
                     data=CHECKLIST.encode("utf-8-sig"))

    workspace.upload(session, hoa, space="mine", name="Chứng chỉ hành nghề (bản chụp).txt", data=CERT.encode())
    return True


def main() -> None:
    from spa.models import Organization  # noqa: PLC0415
    with SessionLocal() as session:
        org = session.execute(select(Organization).order_by(Organization.created_at)).scalars().first()
        owner_id = session.execute(select(Membership.user_id).where(Membership.organization_id == org.id,
                                                                    Membership.role == "owner")).scalars().first()
        owner = resolve_context(session, owner_id, org.id)
        today = timeutil.now().date()
        print("Workspace demo added" if add_workspace_demo(session, owner, today) else "Workspace demo already there")


if __name__ == "__main__":
    main()
