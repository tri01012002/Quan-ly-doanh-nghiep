# Kết quả kiểm thử

Chạy ngày 25/12/2026 trên máy phát triển, với dữ liệu mẫu và SQLite. Mã nguồn: bản `223301c` cộng phần bổ sung theo hợp đồng cùng ngày (migration `0035`).

## 1. Tóm tắt

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử tự động máy chủ | 348 đạt, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Chrome | 511 màn hình và tab, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Edge | 511 màn hình và tab, 0 lỗi |
| Cỡ điện thoại 390 px, 7 vai trò | 348 màn hình và tab, không tràn ngang |
| Bấm thử biểu mẫu mới đúng vai trò trên trình duyệt | 6 luồng đạt |
| Nâng cấu trúc dữ liệu 0034 lên 0035 trên bản sao dữ liệu mẫu | Đạt |
| Sao lưu rồi khôi phục dữ liệu mẫu | Đạt, dưới 1 giây mỗi bước |

## 2. Luồng đã bấm thử trên trình duyệt

| Luồng | Vai trò | Kiểm tra gì |
|---|---|---|
| Xin giảm giá | Lễ tân, quản lý | Không gửi được khi thiếu lý do; quản lý mở từ thông báo; từ chối kèm lý do hiện lại |
| Chăm sóc khách | Telesale, lễ tân | Ghi "không nghe máy"; việc chuyển sang đã xong; lời nhắn từ trang đăng ký hiện trong hồ sơ khách |
| Truyền thông | Marketing, quản lý | Kế hoạch thiếu mục bị chặn; trả lại để sửa; bước làm nội dung; trang đăng ký chờ duyệt |
| Cấu hình | Chủ spa | Giờ mở cửa, quy tắc chia khách, duyệt thang điểm, duyệt và thêm kịch bản, nhật ký truy cập |
| Điều hành và trợ lý | Chủ spa | Xem danh sách sau một con số, tải CSV, duyệt cách tính, hỏi trợ lý và mở nguồn |
| Trang đăng ký công khai | Khách | Hiện đúng ở 1280 và 390 px; không gửi được khi chưa đồng ý về dữ liệu; gửi xong báo thành công |

## 3. Kiểm thử bảo mật tự động (Điều 12.4)

- Quyền kiểm tại máy chủ: vai trò không có quyền nhận mã 403 dù gọi thẳng API.
- Tài khoản một cơ sở không thấy khách của cơ sở khác.
- Khóa khi sai mật khẩu nhiều lần; xác thực hai lớp; thu hồi phiên.
- Trang đăng ký: chặn chèn mã, giới hạn số đơn từ một địa chỉ, không lộ số điện thoại đã có trong hệ thống hay chưa.
- Trợ lý nội bộ không trả lời ngoài quyền; số do AI viết mà không có trong báo cáo bị bỏ.
- Tệp CSV không chứa công thức chạy được.
- Bản sao lưu: sai khóa hoặc sửa một byte đều bị phát hiện.

## 4. Chưa kiểm thử

| Việc | Vì sao |
|---|---|
| Safari, Firefox, điện thoại thật | Máy kiểm thử không có |
| PostgreSQL và bộ cài Docker trên máy chủ thật | Chưa có máy chủ |
| Messenger, Zalo, tổng đài, SMS, AI, chuyển giọng nói thật | Chưa có tài khoản và khóa |
| Phần mềm kế toán và hóa đơn điện tử thật | Bên A chưa chọn nhà cung cấp |
| Bộ đo 33 hội thoại với AI thật | Chưa có khóa AI |
| Kiểm thử xâm nhập độc lập | Cần bên thứ ba |
| Tải đồng thời nhiều người dùng | Cần máy chủ thật |

## 5. Chạy lại

```powershell
.\.venv\Scripts\python -m pytest -q
```

## 6. Kiểm lại sau khi gộp hai bản làm song song (25/12/2026, migration `0036`)

Các mục 1 đến 4 là kết quả của bản trước khi gộp. Trên bản gộp, chạy ở máy Mac với dữ liệu mẫu:

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử tự động máy chủ | 465 đạt, 0 lỗi |
| Tạo mới, thêm dữ liệu mẫu, chạy tác vụ nền, hạ về 0034 rồi nâng lại, trên PostgreSQL 16 | Đạt |
| Chủ spa: 27 màn hình chính và 23 tab con | 0 lỗi |
| Lễ tân, telesale, marketing, bác sĩ, kế toán, kỹ thuật viên: mọi màn hình trong menu | 0 lỗi |
| Sao lưu rồi khôi phục (SQLite) | Đạt |
| Đặt lịch từ đầu đến cuối qua chat trên web, không dùng AI | Đạt |

Chưa mở lại từng tab của mọi vai trò trên Edge và cỡ điện thoại như mục 1; mới xem Marketing và trang đăng ký ở cỡ điện thoại.

## 7. Kiểm lại sau khi sửa theo danh sách góp ý (26/12/2026, không có migration mới)

Sửa: tên nhóm menu, hộp Đặt lịch mới, Phân việc, Lịch nhân viên, màn hình tự cập nhật, dữ liệu demo tự chạy tiếp. Chạy ở máy Windows với dữ liệu mẫu và SQLite.

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử tự động máy chủ | 489 đạt, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Chrome | 609 màn hình và tab, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Edge | 609 màn hình và tab, 0 lỗi |
| Cỡ điện thoại 390 px, 7 vai trò | 410 màn hình và tab, không tràn ngang |
| Đặt lịch: ô giờ đã có lịch bị khóa kèm lý do, đặt 9h–10h ngày hôm sau, mở lại thì ô đó khóa | Đạt |
| Phân việc: đổi ngày xem, mở danh sách người thay | Đạt |
| Lịch nhân viên: tuần, tháng, cả cơ sở, một người, tháng đã qua và tháng tới | Đạt |
| Thu ngân mở sẵn, ghi phiếu thu từ nơi khác: phiếu tự hiện trong 1 phút, không tải lại trang | Đạt |
| Dữ liệu demo tạo vào ngày 26/12, 1/1 và 10/1: cả hai cơ sở có lịch và phiếu thu | Đạt |
| Dữ liệu demo bù 4 ngày tắt máy; chạy lại cùng lúc không sinh trùng | Đạt |
| Dựng bản Docker mới từ đầu, khởi động, dữ liệu tự chạy tiếp | Đạt |

Chưa chạy lại trên PostgreSQL và chưa chạy lại kịch bản `demo.sh` trên máy Mac. Bản cài mạng nội bộ đang chạy chưa được nâng cấp trong lần này.

## 8. Kiểm lại sau khi giới hạn khách theo vai trò (26/12/2026, không có migration mới)

Sửa: chủ spa thấy toàn bộ khách, quản lý thấy khách của cơ sở mình, nhân viên chỉ thấy khách của mình; ô nhóm, tab và nút dùng chung màu xanh dương. Chạy ở máy Windows với dữ liệu mẫu và SQLite.

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử tự động máy chủ | 496 đạt, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Chrome | 609 màn hình và tab, 0 lỗi |
| Mở mọi màn hình của 11 vai trò, Edge | 609 màn hình và tab, 0 lỗi |
| Cỡ điện thoại 390 px, 7 vai trò | 410 màn hình và tab, không tràn ngang |
| Gọi thẳng 163 đường dẫn bằng 11 tài khoản, tìm tên và số của khách không thuộc tài khoản đó | Không lộ ngoài các chỗ chủ ý bên dưới |
| Lễ tân, telesale gõ đủ số điện thoại khách của người khác khi đặt lịch | Ra tên và số đã che; gõ tên thì không ra |
| Lễ tân giao khách cho người khác ở Danh sách khách và Khách 360 | Báo đã giao, khách rời danh sách |
| Thu ngân mở tài khoản tiền của khách qua số điện thoại | Đạt |
| Nút Xem thêm khi danh sách dài | Đạt |

Những chỗ chủ ý vẫn hiện tên khách của người khác: lịch hẹn trong ngày và Phân việc với lễ tân, thu ngân; thông báo đã gửi cho chính người đó; tài khoản tiền của khách với người thu tiền và kế toán.

Bản cài mạng nội bộ và bản demo Docker đang chạy chưa được nâng cấp trong lần này.
