# Biểu mẫu

Chép từng mẫu ra tệp riêng, điền và ký. Chỗ trong ngoặc vuông là phần phải điền.

## 1. Phiếu cấp, đổi, thu hồi quyền

| Mục | Nội dung |
|---|---|
| Họ tên, chức danh, cơ sở | `[…]` |
| Loại yêu cầu | ☐ Cấp mới ☐ Đổi vai trò ☐ Thêm quyền ☐ Thu hồi |
| Vai trò, quyền cần | `[…]` |
| Lý do | `[…]` |
| Từ ngày, đến ngày | `[…]` |
| Người đề nghị, quản lý trực tiếp ký | `[…]` |
| Chủ spa duyệt, ngày thực hiện | `[…]` |
| Hai lớp đã bật | ☐ Rồi |

## 2. Phiếu yêu cầu thay đổi (Điều 17)

| Mục | Nội dung |
|---|---|
| Số phiếu, ngày | `[…]` |
| Người yêu cầu | `[…]` |
| Hiện tại | `[…]` |
| Muốn thay đổi | `[…]` |
| Lý do, lợi ích | `[…]` |
| Mức cần | ☐ Bắt buộc ☐ Nên có ☐ Khi rảnh |
| **Bên B đánh giá**: phần bị ảnh hưởng | `[…]` |
| Dữ liệu cũ, quyền, báo cáo bị ảnh hưởng | `[…]` |
| Thời gian, chi phí | `[…]` |
| Rủi ro, cách quay lại | `[…]` |
| **Bên A quyết định** | ☐ Đồng ý ☐ Từ chối ☐ Hoãn |
| Chữ ký hai bên | `[…]` |
| Nghiệm thu: ngày, kết quả | `[…]` |

## 3. Phiếu sự cố

| Mục | Nội dung |
|---|---|
| Số phiếu, giờ phát hiện, người báo | `[…]` |
| Mô tả | `[…]` |
| Mức | ☐ Nghiêm trọng ☐ Cao ☐ Trung bình ☐ Thấp |
| Dữ liệu bị ảnh hưởng, số khách | `[…]` |
| Đã chặn lúc, bằng cách | `[…]` |
| Bằng chứng đã giữ ở đâu | `[…]` |
| Đã báo cơ quan, khách lúc | `[…]` |
| Khôi phục xong lúc | `[…]` |
| Nguyên nhân | `[…]` |
| Việc sửa, người làm, hạn | `[…]` |

## 4. Biên bản thử khôi phục

| Mục | Nội dung |
|---|---|
| Ngày, người làm | `[…]` |
| Tệp sao lưu, thời điểm tạo | `[…]` |
| Lấy từ | ☐ Máy chủ ☐ Bản độc lập |
| Kết quả `restore_check.py` | ☐ Đạt ☐ Không đạt |
| Tệp đính kèm khôi phục được | `[số tệp]` |
| Mở thử 3 hồ sơ khách, 3 phiếu thu | ☐ Đúng ☐ Sai |
| Thời gian khôi phục (so với RTO) | `[…]` |
| Dữ liệu mất (so với RPO) | `[…]` |
| Việc phải sửa | `[…]` |

## 5. Biên bản bàn giao

**Bên A**: `[tên, đại diện, chức vụ]`  **Bên B**: `[tên, đại diện, chức vụ]`  **Ngày**: `[…]`

| # | Hạng mục | Tình trạng | Ghi chú |
|---|---|---|---|
| 1 | Mã nguồn, phiên bản `[mã commit]` | ☐ Đã nhận | |
| 2 | Cơ sở dữ liệu và tài liệu cấu trúc | ☐ Đã nhận | |
| 3 | Tài liệu trong thư mục `docs/` | ☐ Đã nhận | |
| 4 | Tài khoản chủ spa, đã đổi mật khẩu và bật hai lớp | ☐ Đã nhận | |
| 5 | Quyền quản trị máy chủ, tên miền, GitHub | ☐ Đã nhận | |
| 6 | Quyền quản trị fanpage, Zalo OA | ☐ Đã nhận | |
| 7 | Ba khóa: `SECRET_KEY`, `DATA_ENCRYPTION_KEYS`, `BACKUP_ENCRYPTION_KEY` | ☐ Đã nhận | Giao trực tiếp, không ghi vào biên bản |
| 8 | Bản sao lưu mới nhất và biên bản thử khôi phục | ☐ Đã nhận | |
| 9 | Kết quả kiểm thử | ☐ Đã nhận | |
| 10 | Đào tạo người dùng theo vai trò | ☐ Đã xong | Danh sách ký tên kèm theo |

Bên B xác nhận đã bàn giao mọi tài khoản và không giữ quyền quản trị riêng nào, trừ: `[ghi rõ, thời hạn]`.

Việc còn lại sau bàn giao: `[…]`

Chữ ký Bên A: `[…]`    Chữ ký Bên B: `[…]`
