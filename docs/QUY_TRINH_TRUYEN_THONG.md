# Quy trình truyền thông

Áp dụng Điều 6.2, 6.3, 9 và 10. Phần mềm quản lý kế hoạch, nội dung, phê duyệt và kết quả. Việc quay, chụp, thiết kế và đăng bài do người làm.

## 1. Kế hoạch truyền thông

1. Marketing mở **Marketing → Chiến dịch → Lập kế hoạch**. Mỗi chiến dịch có mã `CD-năm-số`.
2. Bắt buộc điền trước khi gửi duyệt: mục tiêu, khách hướng tới, thông điệp, kênh, người phụ trách. Nên điền ngân sách, nguồn lực và chỉ tiêu (khách mới, lịch hẹn, doanh thu).
3. Người có quyền duyệt (mặc định quản lý, chủ spa) duyệt hoặc yêu cầu sửa kèm ghi chú.
4. Chiến dịch chỉ chạy sau khi duyệt. Sửa số liệu của kế hoạch đã duyệt thì phải duyệt lại.

## 2. Sản xuất nội dung: 12 bước

| # | Bước | Người làm | Kết quả cần ghi |
|---|---|---|---|
| 1 | Nghiên cứu | Marketing | Khách hỏi gì, nguồn tham khảo |
| 2 | Ý tưởng | Marketing | Ý tưởng, loại nội dung |
| 3 | Lập kế hoạch | Marketing | Chiến dịch, kênh, hạn, ngày dự kiến đăng |
| 4 | Viết nội dung, kịch bản | Người viết | Kịch bản, nội dung đăng |
| 5 | Thiết kế | Thiết kế | Mô tả hình ảnh, tệp |
| 6 | Quay, chụp, sản xuất | Đội sản xuất | Tệp gốc |
| 7 | Biên tập, hậu kỳ | Hậu kỳ | Tệp thành phẩm, định dạng |
| 8 | Kiểm duyệt | Bác sĩ, với nội dung y khoa | Kết luận chuyên môn |
| 9 | Phê duyệt | Quản lý hoặc chủ spa | Duyệt, hoặc điểm cần sửa |
| 10 | Xuất bản | Marketing | Đường dẫn bài đã đăng |
| 11 | Đo lường | Marketing | Tiếp cận, tương tác, chi phí theo ngày |
| 12 | Tối ưu | Marketing | Bài học, việc sửa cho lần sau |

Mỗi nội dung có mã `ND-năm-số`, người phụ trách và hạn từng bước, lịch sử sửa (giữ nguyên văn bản cũ) và người duyệt.

### Bảy trạng thái

```mermaid
flowchart LR
  a["Ý tưởng"] --> b["Đang thực hiện"]
  b -->|Nội dung y khoa| c["Chờ kiểm duyệt"]
  b -->|Nội dung khác| d["Chờ phê duyệt"]
  c -->|Bác sĩ đồng ý| d
  d -->|Duyệt| e["Đã duyệt"] --> f["Đã xuất bản"]
  c -->|Trả lại| g["Cần chỉnh sửa"]
  d -->|Trả lại| g
  g --> b
```

### Điều phần mềm không cho qua

- Nội dung y khoa chưa có bác sĩ kiểm duyệt.
- Hình bệnh nhân không có số văn bản đồng ý của bệnh nhân.
- Hình, video hoặc nội dung làm bằng AI mà không ghi nguồn và quyền sử dụng.
- Đăng khi chưa duyệt, hoặc khi kế hoạch của chiến dịch chưa duyệt.

Sửa nội dung đã duyệt thì phải duyệt lại.

## 3. Kho nội dung

**Marketing → Kho nội dung** tìm theo mã, tiêu đề, trạng thái. Đánh dấu **dùng lại được** cho nội dung có thể đăng lại hoặc cắt sang kênh khác. Tệp gốc để ở **Tài liệu**, dán đường dẫn vào nội dung.

## 4. Fanpage

1. **Lịch đăng**: **Marketing → Lịch đăng**, xem theo tháng.
2. **Tin nhắn**: vào **Hộp thư**. Trợ lý AI trả lời nếu đã bật, xem [CHATBOT.md](CHATBOT.md).
3. **Bình luận**: vào **Marketing → Bình luận**. Lễ tân, telesale nhận thông báo.

| Bình luận | Xử lý | Hạn đề xuất |
|---|---|---|
| Hỏi giá, dịch vụ | Trả lời trên fanpage, mời nhắn tin; tạo khách trong phần mềm khi có số điện thoại | 15 phút trong giờ làm |
| Hỏi về bệnh, thuốc | Không tư vấn dưới bình luận; giao cho bác sĩ | 1 giờ |
| Khiếu nại | Xin lỗi, chuyển sang tin nhắn riêng; giao cho quản lý | 30 phút |
| Quảng cáo rác | Đánh dấu bỏ qua, ẩn trên fanpage | Trong ngày |

Trả lời ở **Hộp thư** hoặc trên Facebook, ẩn bình luận làm trên Facebook; phần mềm tự đóng bình luận khi trang đã trả lời. Chỉ nhận bình luận sau khi nối fanpage thật và Meta duyệt quyền `pages_read_user_content`.

## 5. Trang đăng ký

1. **Marketing → Trang đăng ký → Tạo trang**. Chọn cơ sở hoặc công ty, dịch vụ, màu thương hiệu.
2. Bắt buộc có **Thông báo về dữ liệu cá nhân**. Nhờ luật sư đọc trước khi mở.
3. Người có quyền duyệt bấm mở trang. Sửa trang đang mở thì trang tạm đóng và phải duyệt lại.
4. Dùng địa chỉ `https://<tên miền>/l/<địa chỉ trang>?utm_source=facebook` cho từng kênh để biết đơn đến từ đâu.
5. Đơn đăng ký tự thành khách tiềm năng, gắn nguồn và chiến dịch, rồi được chia theo quy tắc.
6. Lượt xem đếm theo ngày, không dùng cookie và không lưu dữ liệu người xem.

Phần mềm có **trang đăng ký theo chiến dịch**, chưa phải một website nhiều trang với tin tức và trang riêng cho từng bác sĩ.

## 6. Đánh giá kết quả

**Chiến dịch** so kết quả thật với chỉ tiêu: khách mới, lịch hẹn, doanh thu, chi phí, chi phí trên mỗi khách. Doanh thu lấy từ dịch vụ đã làm của khách thuộc chiến dịch, không phải số ước tính. Khi hết chiến dịch, ghi bài học ở bước 12.
