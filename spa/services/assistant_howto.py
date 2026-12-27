"""What the chat bot knows about using the system: which screen, which buttons, and who may.

Names of menus, tabs and buttons stand between « » exactly as on the screen; tests/test_assistant_chat.py checks that each
of them is still there, so a renamed button cannot leave the bot sending people to one that is gone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from spa.services.textsearch import fold


@dataclass(frozen=True)
class HowTo:
    title: str  # as a question a person would ask
    phrases: tuple[str, ...]  # folded; a phrase weighs its number of words
    steps: tuple[str, ...]
    link: str
    needs: tuple[str, ...] = ()  # any of these permissions; none: everybody
    who: str = "quản lý hoặc chủ spa"


HOWTOS: dict[str, HowTo] = {
    # ---- mọi người
    "password": HowTo("Đổi mật khẩu thế nào?", ("doi mat khau", "thay mat khau", "mat khau moi"),
                      ("Mở «Tài khoản» ở góc trên bên phải (trên điện thoại: «Menu» rồi «Tài khoản»).", "Ở phần «Đổi mật khẩu», nhập mật khẩu đang dùng và mật khẩu mới từ 10 ký tự."), "account"),
    "forgot": HowTo("Quên mật khẩu thì làm sao?", ("quen mat khau", "mat mat khau", "khong dang nhap duoc", "bi khoa tai khoan", "nhap sai mat khau"),
                    ("Nhờ quản lý hoặc chủ spa đặt lại ở «Cấu hình», mục «Tài khoản đăng nhập».", "Nhập sai nhiều lần thì chờ đủ số phút trong thông báo rồi thử lại."), "account"),
    "mfa": HowTo("Bật xác thực hai lớp thế nào?", ("xac thuc hai lop", "xac thuc 2 lop", "ma otp", "google authenticator", "bao mat hai lop"),
                 ("Mở «Tài khoản», bấm «Bật xác thực hai lớp».", "Quét mã bằng ứng dụng Google Authenticator hoặc tương tự, nhập 6 số hiện ra.", "Cất các mã dự phòng ở nơi an toàn."), "account"),
    "phone": HowTo("Dùng CRM trên điện thoại thế nào?", ("tren dien thoai", "bang dien thoai", "ma qr", "cai len dien thoai", "man hinh chinh"),
                   ("Vào cùng Wi-Fi, mở CRM trên máy tính, vào «Tài khoản».", "Quét mã QR bằng điện thoại rồi đăng nhập như bình thường."), "account"),
    "message": HowTo("Nhắn tin cho đồng nghiệp ở đâu?", ("nhan tin cho", "tin nhan noi bo", "nhom chat", "nhan dong nghiep"),
                     ("Mở «Tin nhắn».", "Bấm «+ Nhắn tin» để nhắn một người, «+ Nhóm mới» để lập nhóm."), "chat", ("chat.use",)),
    "drive": HowTo("Tài liệu nội bộ để ở đâu?", ("tai lieu noi bo", "tai tep len", "tai file len", "luu tai lieu", "tim tai lieu"),
                   ("Mở «Tài liệu», chọn thư mục rồi tải tệp lên.", "Chỉ người được chia sẻ mới mở được."), "drive", ("drive.use",)),
    "leave": HowTo("Xin nghỉ phép thế nào?", ("xin nghi", "nghi phep", "don nghi", "xin nghi om", "tao don nghi"),
                   ("Mở «Nghỉ phép», bấm «Tạo đơn nghỉ».", "Chọn loại nghỉ và ngày, ghi lý do, rồi bấm «Gửi đơn».", "Quản lý duyệt xong thì có thông báo ở chuông."), "leave", ("leave.own_add",)),
    "payslip": HowTo("Xem phiếu lương của tôi ở đâu?", ("phieu luong", "luong cua toi", "xem luong"), ("Mở «Phiếu lương», chọn tháng.", "Phiếu hiện sau khi kế toán chốt bảng lương."), "payslips", ("payroll.own",)),
    "commission": HowTo("Xem hoa hồng của tôi ở đâu?", ("hoa hong cua toi", "xem hoa hong", "tien hoa hong"), ("Mở «Hoa hồng», chọn tháng để xem từng dòng.",), "commission", ("commissions.own", "commissions.view_all")),
    "my_week": HowTo("Xem ca làm của tôi ở đâu?", ("ca lam cua toi", "lich lam cua toi", "xem ca lam", "lich lam viec"), ("Mở «Lịch của tôi» để xem ca và khách theo tuần.",), "my-week", ("shifts.view",)),
    # ---- khách, lịch
    "add_customer": HowTo("Thêm khách mới thế nào?", ("them khach", "tao khach", "nhap khach", "ho so khach moi", "tao ho so khach"),
                          ("Mở «Danh sách khách», bấm «Thêm khách».", "Nhập tên, số điện thoại và chọn đúng nguồn, vì báo cáo nguồn khách lấy từ đây.", "Số đã có trong hệ thống thì phần mềm báo để không tạo trùng."), "customers", ("customers.add",), "lễ tân, telesale hoặc quản lý"),
    "find_customer": HowTo("Vì sao không tìm thấy một khách?", ("khong tim thay", "khong tim thay khach", "khong thay khach", "tim khach", "khong thuoc danh sach"),
                           ("Mỗi người chỉ thấy khách mình phụ trách hoặc mình làm dịch vụ. Nhờ quản lý giao lại khách nếu cần.", "Khi đặt lịch hoặc thu tiền cho khách của người khác, gõ đủ số điện thoại thì vẫn chọn được."), "customers", ("customers.view",)),
    "assign_customer": HowTo("Giao khách cho nhân viên thế nào?", ("giao khach", "chia khach", "nguoi phu trach", "chuyen khach cho"),
                             ("Mở hồ sơ khách từ «Danh sách khách», chọn «Người phụ trách».", "Muốn chia tự động: «Cấu hình», mục «Chăm sóc tự động»."), "customers", ("customers.assign",)),
    "merge": HowTo("Gộp hồ sơ khách trùng thế nào?", ("gop ho so", "gop khach", "khach trung", "ho so trung"), ("Mở «Danh sách khách», vào phần hồ sơ «Nghi trùng».", "Xem kỹ hai hồ sơ rồi đề nghị gộp; quản lý duyệt."), "customers", ("customers.merge", "customers.merge_request")),
    "delete_customer": HowTo("Xóa hồ sơ khách thế nào?", ("xoa khach", "xoa ho so"), ("Chỉ chủ spa xóa được, mỗi lần một người.", "Mở hồ sơ khách, bấm «Xóa hồ sơ» và ghi lý do. Hồ sơ chỉ bị ẩn, phục hồi lại được."), "customers", ("customers.delete",), "chủ spa"),
    "book": HowTo("Đặt lịch hẹn thế nào?", ("dat lich", "tao lich hen", "them lich hen", "dat hen"),
                  ("Mở «Lịch hẹn», bấm «+ Đặt lịch».", "Chọn dịch vụ, khách, nhân viên, ngày, rồi bấm một ô giờ còn trống.", "Ô mờ không bấm được và có ghi lý do: đã có lịch, không có ca, hết phòng."), "calendar", ("bookings.add",), "lễ tân, telesale hoặc quản lý"),
    "move_booking": HowTo("Đổi hoặc hủy lịch hẹn thế nào?", ("doi lich", "doi gio hen", "huy lich", "doi lich hen", "huy lich hen", "doi gio"),
                          ("Mở «Lịch hẹn», bấm vào lịch của khách.", "Bấm «Đổi lịch» để chọn giờ khác, hoặc «Hủy lịch» và ghi lý do."), "calendar", ("bookings.edit", "bookings.cancel"), "lễ tân hoặc quản lý"),
    "check_in": HowTo("Khách tới thì bấm gì?", ("khach toi", "khach den thi", "check in khach", "khach da den", "hoan thanh dich vu"),
                      ("Mở «Lịch hẹn», bấm vào lịch, bấm «Khách đã đến».", "Làm xong thì bấm «Hoàn thành»: lúc đó mới tính tiền và hoa hồng."), "calendar", ("bookings.check_in",), "lễ tân hoặc người làm dịch vụ"),
    "call_result": HowTo("Gọi khách xong ghi ở đâu?", ("ghi ket qua goi", "goi xong", "goi khach xong", "xong ghi", "ket qua cuoc goi", "ghi chu cuoc goi"),
                         ("Mở «Việc chăm sóc», tìm việc của khách, bấm «Ghi kết quả».", "Gõ ghi chú rồi bấm «Tự điền kết quả từ ghi chú» để phần mềm tự chọn kết quả và giờ gọi lại."), "care", ("care.work",), "telesale, lễ tân hoặc quản lý"),
    "guides": HowTo("Kịch bản gọi khách ở đâu?", ("kich ban", "loi thoai", "noi gi voi khach"), ("Mở «Việc chăm sóc», chọn «Kịch bản cuộc gọi».", "Hoặc «Trợ lý AI», phần «Nên gọi ai», bấm «Nói gì?» cạnh tên khách."), "care?view=guides", ("guides.view",)),
    # ---- tiền
    "collect": HowTo("Thu tiền của khách thế nào?", ("thu tien", "lap phieu thu", "in phieu thu", "khach tra tien", "thanh toan"),
                     ("Mở «Thu ngân», bấm «+ Thu tiền», tìm khách.", "Chọn hình thức, nhập số tiền rồi in phiếu thu.", "Chuyển khoản, thẻ cần được xác nhận đã về sau khi xem sao kê."), "cashier", ("payments.collect",), "thu ngân hoặc kế toán"),
    "drawer": HowTo("Chốt két thế nào?", ("chot ket", "dem ket", "cuoi ngay", "ket tien"), ("Mở «Thu ngân», chọn «Chốt két».", "Nhập tiền đếm được. Lệch với sổ thì ghi lý do."), "cashier?view=drawer", ("payments.close_drawer",), "thu ngân hoặc kế toán"),
    "refund": HowTo("Hoàn tiền cho khách thế nào?", ("hoan tien", "tra lai tien"), ("Mở «Thu ngân», chọn «Hoàn tiền», bấm «+ Tạo yêu cầu hoàn tiền».", "Phiếu chờ kế toán trưởng hoặc chủ spa duyệt rồi mới chi tiền."), "cashier?view=refunds", ("refunds.request", "refunds.approve"), "kế toán"),
    "discount": HowTo("Giảm giá cho khách thế nào?", ("giam gia", "xin giam gia", "duyet giam gia", "chiet khau"),
                      ("Người lập báo giá bấm giảm giá ở dòng dịch vụ và ghi lý do.", "Mức vượt cho phép nằm ở «Thu ngân», phần «Giảm giá», chờ quản lý duyệt. Khi chưa duyệt, giá báo khách giữ nguyên."), "cashier?view=discounts", ("discounts.request", "discounts.approve")),
    "expense": HowTo("Lập phiếu chi thế nào?", ("phieu chi", "ghi chi phi", "nhap chi phi", "lap phieu chi"),
                     ("Mở «Kho & chi», phần «Sổ chi», bấm «+ Phiếu chi».", "Có hóa đơn điện tử thì bấm «Đọc hóa đơn điện tử (file XML)» để tự điền."), "stock?view=expenses", ("expenses.add",), "kế toán hoặc quản lý"),
    "invoice": HowTo("Xuất hóa đơn điện tử thế nào?", ("xuat hoa don", "lap hoa don", "hoa don dien tu", "hoa don cho khach"), ("Mở «Hóa đơn điện tử», chọn khách hoặc lập hóa đơn tổng cuối ngày.", "Kiểm tra người mua, thuế suất rồi ký và gửi."), "invoices", ("invoices.create",), "kế toán, lễ tân hoặc quản lý"),
    "statement": HowTo("Đối chiếu sao kê ngân hàng thế nào?", ("sao ke", "doi chieu ngan hang", "xac nhan chuyen khoan", "tien chuyen khoan ve"), ("Mở «Trợ lý AI», phần «Đối chiếu sao kê», chọn file Excel hoặc CSV của ngân hàng.", "Xem các dòng khớp rồi bấm «Xác nhận tiền đã về»."), "assistant?view=statement", ("payments.confirm",), "kế toán"),
    "books": HowTo("Khóa sổ kế toán thế nào?", ("khoa so", "mo khoa so"), ("Mở «Thu ngân», chọn «Khóa sổ», chọn ngày.", "Khóa rồi thì tiền và hàng của các ngày đó không sửa được."), "cashier?view=period", ("books.lock",), "kế toán"),
    # ---- kho, người, cấu hình
    "stock_in": HowTo("Nhập hàng vào kho thế nào?", ("nhap hang", "nhap kho", "nhap vat tu"), ("Mở «Kho & chi», phần «Nhập hàng», bấm «+ Nhập hàng».", "Chọn nhà cung cấp, vật tư, số lượng, giá và hạn dùng."), "stock?view=receipts", ("stock.receive",)),
    "stock_out": HowTo("Xuất dùng vật tư thế nào?", ("xuat kho", "xuat dung", "xuat vat tu", "lay vat tu", "kiem ke"), ("Mở kho, phần «Tồn kho», tìm vật tư.", "Bấm «Xuất dùng» và nhập số lượng. Đếm lại kho thì bấm «Kiểm kê»."), "stock", ("stock.use", "stock.count")),
    "shift": HowTo("Xếp ca làm thế nào?", ("xep ca", "them ca", "chia ca", "phan ca"), ("Mở «Lịch nhân viên», bấm «Xếp ca».", "Chọn nhân viên, ngày và giờ."), "my-week", ("shifts.add",)),
    "assign_work": HowTo("Đổi người làm dịch vụ thế nào?", ("doi nguoi lam", "phan viec", "chot nguoi lam", "doi ky thuat vien"), ("Mở «Phân việc», tìm lịch của khách.", "Bấm «Đổi người…» và chọn người khác còn trống."), "work", ("bookings.assign",), "trưởng nhóm, lễ tân hoặc quản lý"),
    "attendance": HowTo("Xem chấm công ở đâu?", ("cham cong", "bang cong", "di tre", "quen cham cong"), ("Mở «Chấm công», chọn tuần hoặc tháng.", "Quên chấm công thì nhờ quản lý ghi bù, có lưu lại ai sửa."), "attendance", ("attendance.view",)),
    "new_account": HowTo("Tạo tài khoản cho nhân viên thế nào?", ("them nhan vien", "tao tai khoan", "cap tai khoan", "them tai khoan", "tai khoan nhan vien", "khoa tai khoan"),
                         ("Thêm hồ sơ ở «Nhân viên» trước, bấm «+ Thêm nhân viên».", "Rồi mở «Cấu hình», mục «Tài khoản đăng nhập», bấm «+ Tạo tài khoản», chọn vai trò và cơ sở."), "settings/accounts", ("accounts.create",)),
    "rights": HowTo("Phân quyền thế nào?", ("phan quyen", "cap quyen", "khong thay man hinh", "khong co quyen", "vai tro nao"),
                    ("Mở «Cấu hình», mục «Phân quyền», chọn vai trò rồi bật tắt từng quyền.", "Muốn đổi riêng một người thì chọn tài khoản đó."), "settings/permissions", ("permissions.configure", "permissions.view"), "chủ spa"),
    "price": HowTo("Đổi giá dịch vụ thế nào?", ("doi gia", "sua gia", "them dich vu", "bang gia dich vu"), ("Mở «Cấu hình», mục «Dịch vụ & bảng giá», chọn dịch vụ.", "Sửa giá rồi lưu. Lịch đã đặt giữ giá cũ."), "settings/services", ("services.price", "services.add"), "quản lý"),
    "hours": HowTo("Đổi giờ mở cửa thế nào?", ("doi gio mo cua", "sua gio mo cua", "them chi nhanh", "them co so"), ("Mở «Cấu hình», mục «Spa & chi nhánh».", "Chọn cơ sở, nhập giờ mở cửa từng ngày."), "settings/branches", ("branches.edit",), "chủ spa"),
    "who_saw": HowTo("Xem ai đã sửa hoặc xem dữ liệu ở đâu?", ("ai sua", "ai da sua", "nhat ky", "ai xem", "lich su thay doi"), ("Ai sửa gì: «Cấu hình», mục «Nhật ký thay đổi».", "Ai mở dữ liệu khách: «Cấu hình», mục «Truy cập dữ liệu»."), "settings/changes", ("audit.view",), "chủ spa"),
    "export": HowTo("Tải danh sách ra file thế nào?", ("tai danh sach", "xuat excel", "xuat file", "tai csv", "tai ve excel"), ("Mở màn hình cần tải, bấm nút tải CSV.", "Phần mềm hỏi lý do và ghi lại ai đã tải."), "customers", ("customers.export", "reports.export", "dashboard.export"), "quản lý, kế toán hoặc chủ spa"),
    "ai_calls": HowTo("Cho AI tự gọi khách thế nào?", ("ai tu goi", "ai goi", "goi tu dong", "tu dong goi"), ("Mở «Trợ lý AI», phần «AI tự gọi», bấm «Lập đợt gọi».", "Soạn lời nhắn, bấm «Nghe thử», lưu nháp rồi mới bắt đầu gọi."), "assistant?view=ai-calls", ("ai.calls_manage",)),
}

ASKING = re.compile(r"\b(lam sao|lam the nao|the nao|cach (?!tinh)|huong dan|o dau|cho nao|bam (gi|vao|nut)|vao dau|phai lam gi|nhu the nao|vi sao|tai sao|thi sao|bang cach)\b")


ALWAYS = ("password", "forgot", "mfa")  # said as a statement ("tôi quên mật khẩu") it is still a question of how


def find(question: str) -> tuple[str, int] | None:
    """The best entry and how many words of it were said."""
    q = f" {fold(question)} "
    best, score = None, 0
    for key, h in HOWTOS.items():
        points = max((len(p.split()) for p in h.phrases if re.search(rf"\b{re.escape(p)}\b", q)), default=0)
        if points > score:
            best, score = key, points
    return (best, score) if best else None


def asks_how(question: str) -> bool:
    return bool(ASKING.search(fold(question)))
