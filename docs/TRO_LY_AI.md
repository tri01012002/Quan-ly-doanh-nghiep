# Trợ lý AI cho nhân viên

Mở **Nội bộ → Trợ lý AI**. Mỗi người chỉ thấy phần mình có quyền; chủ spa đổi ở **Cấu hình → Phân quyền**, nhóm Nội bộ.

| Phần | Mặc định ai dùng | Làm gì |
|---|---|---|
| **Bản tin** | Chủ, quản lý | So với cùng kỳ tháng trước, dự báo cuối tháng, việc chờ duyệt, điểm cần để ý, giao việc |
| **Nên gọi ai** | Quản lý, lễ tân, telesale | Xếp khách cần gọi trước, gợi ý lời thoại, giá, giờ trống |
| **AI tự gọi** | Quản lý lập và bật; lễ tân, telesale xem | Gọi tự động, khách trả lời bằng phím |
| **Rà sổ** | Kế toán | Tìm phiếu trùng, tiền chưa về, két lệch, hóa đơn lỗi, chi thiếu chứng từ |
| **Đối chiếu sao kê** | Kế toán, người được xác nhận tiền về | Khớp sao kê ngân hàng với phiếu thu |
| **Hỏi đáp** | Mọi người | Hỏi số liệu và tài liệu, trong phạm vi được xem |
| **Việc được giao** | Mọi người | Việc chủ hoặc quản lý giao từ bản tin |

Kế toán còn có **Đọc hóa đơn điện tử (file XML)** trong **Kho & chi → + Phiếu chi**.

## Bong bóng hỏi đáp

Bấm **bong bóng** ở góc màn hình hoặc **nút hình robot** trên thanh công cụ, cạnh chuông. Ở mọi màn hình đều hỏi được, cuộc trò chuyện vẫn giữ khi chuyển trang.

- **Số liệu**: "Doanh thu tuần này?", "còn tuần trước thì sao?", "Hôm nay có bao nhiêu lịch hẹn?", "Vật tư nào sắp hết?"
- **Cách dùng phần mềm**: "Đặt lịch thế nào?", "Tôi quên mật khẩu", "Chốt két ở đâu?". Trả lời đúng tên nút trên màn hình, có đường dẫn mở luôn
- **Quy định, giá, tài liệu**: lấy từ **Tri thức cho AI**, bảng giá và **Tài liệu**

Mỗi người chỉ nhận câu trả lời trong quyền của mình. Trợ lý không tự đặt, sửa, xóa; không đọc số điện thoại, hồ sơ khách, lương người khác, mật khẩu; không tư vấn y khoa. Câu hỏi được lưu 365 ngày.

Kéo bong bóng để dời chỗ, hoặc bấm **Ẩn bong bóng** ở cuối khung chat để chỉ dùng nút trên thanh công cụ. Màn **Tin nhắn** và **Hộp thư** không hiện bong bóng để khỏi che nút gửi.

Câu nào trợ lý chưa biết: thêm bài ở **Cấu hình → Tri thức cho AI**.

## 1. Có cần khóa AI không

Không. Mọi danh sách, kiểm tra và dự báo ở trên chạy bằng số liệu trong phần mềm, **không gửi gì ra ngoài**. Khóa Claude chỉ thêm phần viết lời thoại và nhận xét.

Chủ spa nhập khóa ở **Cấu hình → Trợ lý AI**, bấm **Thử kết nối**, rồi bật từng phần. Nhập khóa xong mọi phần vẫn tắt cho tới khi bật. Mỗi dòng ghi rõ dữ liệu gửi đi; xem thêm [BAO_MAT.md](BAO_MAT.md), phần 5. Khóa được mã hóa, không hiện lại. Có giới hạn số lượt mỗi ngày.

Số nào AI viết mà không có trong số liệu thì cả đoạn nhận xét bị bỏ.

Claude Opus 5.6 yêu cầu lưu dữ liệu 30 ngày phía Anthropic. Cần chế độ không lưu thì trao đổi trước với Anthropic.

## 2. AI tự gọi điện

Cuộc gọi đọc lời nhắn đã được người duyệt, khách bấm phím:

- **1, 2**: tùy mục đích (xác nhận hoặc đổi giờ, hài lòng hoặc chưa ổn, muốn tư vấn hoặc để sau)
- **0**: gặp nhân viên. Có khai số thì nối máy, không thì tạo việc gọi lại trong 10 phút
- **9**: ngừng gọi. Khách được đánh dấu không liên hệ ngay

Phần mềm **chưa trò chuyện tự do bằng giọng nói**: tài liệu của tổng đài Stringee chỉ có đọc văn bản, nhận phím và nối máy.

Luật chặn trong mã, không tắt được:

- Luôn nói trước đây là trợ lý tự động và của cơ sở nào.
- Cuộc gọi quảng cáo (nhắc quay lại, khách mới): chỉ khách đã đồng ý, 8h đến 17h, một lần trong 24 giờ (Nghị định 91/2020/NĐ-CP). Văn bản này đang có dự thảo thay thế: kiểm tra lại quy định trước khi chạy.
- Cuộc gọi dịch vụ (xác nhận lịch, hỏi thăm): 8h đến 20h, không gọi người đã yêu cầu ngừng.
- Không nêu tên dịch vụ vì người khác có thể nghe máy. Không nêu giá, không hứa kết quả.

**Để gọi thật cần đủ ba thứ:**

1. Tài khoản Stringee có khóa API, khai ở **Cấu hình → Tổng đài**.
2. Số tổng đài hiện cho khách, khai ở **Cấu hình → Trợ lý AI**.
3. CRM có tên miền HTTPS (`PUBLIC_BASE_URL`), vì tổng đài phải báo phím bấm về. Bản chỉ chạy trong mạng nội bộ chưa gọi được.

Trước đó vẫn soạn và **Nghe thử** được. Lần đầu có tổng đài: chạy thử với số của nhân viên trước khi gọi khách.

## 3. Rà sổ và đối chiếu sao kê

- Mỗi điểm nêu lý do, số tiền và nút mở đúng màn hình. Phần mềm không tự sửa sổ.
- Sao kê nhận `.xlsx` hoặc `.csv`, cần có cột ngày, nội dung, số tiền ghi có. File đọc xong bỏ, không lưu.
- **Khớp**: có số phiếu thu, hoặc tên khách và đúng số tiền. Chỉ nhóm này được đánh dấu sẵn; kế toán xem rồi bấm **Xác nhận tiền đã về**.
- Hóa đơn XML: phần mềm kiểm tra mã số thuế người mua, phép cộng, hóa đơn đã ghi chưa. **Không kiểm tra chữ ký số**: tra ở hoadondientu.gdt.gov.vn.

## 4. Cách dự báo

Doanh thu đã có trong tháng, cộng trung bình 8 tuần gần nhất của từng thứ trong tuần cho những ngày còn lại. Khoảng thấp và cao lấy từ mức dao động của các tuần đó. Chưa đủ hai tuần có doanh thu thì chưa dự báo. Nghỉ lễ và khuyến mãi không được tính trước.

## 5. Chưa kiểm chứng

- Chưa chạy với khóa Claude thật và chưa gọi qua tổng đài thật: cần tài khoản của cơ sở.
- Mẫu sao kê của từng ngân hàng khác nhau: thử file thật của ngân hàng đang dùng.
