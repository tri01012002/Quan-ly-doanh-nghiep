# Định nghĩa chỉ số điều hành

> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.

Đây là cách tính đang chạy trong phần mềm (Điều 2.9). Chủ spa duyệt ở **Điều hành → Cách tính chỉ số**; khi công thức trong mã đổi, phần mềm báo phải duyệt lại. Bấm vào một con số để xem danh sách tạo ra nó.

| Chỉ số | Cách tính | Lấy từ | Đơn vị |
|---|---|---|---|
| Khách hàng mới | Số hồ sơ khách được tạo trong kỳ, không tính hồ sơ đã xóa hoặc đã gộp | Khách hàng | Số lượng |
| Khách mới chưa được chăm sóc | Khách mới trong kỳ còn ở trạng thái Mới và chưa có cuộc gọi, tin nhắn, lần gặp nào được ghi | Khách hàng | Số lượng |
| Khách quá hạn gọi lại | Khách chưa chốt có ngày hẹn gọi lại trước hôm nay (tính tại thời điểm xem) | Khách hàng | Số lượng |
| Lịch hẹn được đặt | Số lịch hẹn tạo trong kỳ, không tính lịch giữ chỗ đã hết hạn | Lịch hẹn | Số lượng |
| Tỷ lệ khách đến | Lịch khách đã đến ÷ (lịch khách đã đến + lịch khách không đến), theo ngày hẹn trong kỳ; lịch hủy và lịch chưa tới giờ không tính | Lịch hẹn | Phần trăm |
| Tỷ lệ chuyển đổi | Khách mới trong kỳ đã làm ít nhất một dịch vụ (tính tới lúc xem) ÷ khách mới trong kỳ | Khách hàng, Lịch hẹn, Kế hoạch điều trị | Phần trăm |
| Doanh thu | Tiền dịch vụ đã làm trong kỳ sau giảm giá: lịch hẹn hoàn thành ngoài kế hoạch + dòng kế hoạch điều trị đã làm | Báo cáo kế toán (Phải thu phát sinh) | Tiền (đ) |
| Thực thu | Tiền thu trong kỳ − tiền hoàn trong kỳ, không tính phiếu đã hủy | Phiếu thu, phiếu hoàn | Tiền (đ) |
| Công nợ khách hàng | Cộng số còn nợ của từng khách đến hết kỳ: dịch vụ đã làm − tiền đã trả; khách trả trước không bù cho khách còn nợ | Báo cáo kế toán | Tiền (đ) |
| Khách đã phục vụ | Số khách khác nhau có dịch vụ đã làm trong kỳ | Lịch hẹn, Kế hoạch điều trị | Số lượng |
| Khách quay lại | Khách đã phục vụ trong kỳ và đã từng làm dịch vụ vào một ngày trước đó | Lịch hẹn, Kế hoạch điều trị | Số lượng |
| Báo giá đã lập | Số báo giá lập trong kỳ, không tính gói bán sẵn | Báo giá | Số lượng |
| Tỷ lệ chốt báo giá | Báo giá lập trong kỳ mà khách đã đồng ý ÷ báo giá lập trong kỳ | Báo giá | Phần trăm |
| Chăm sóc đúng hạn | Nhiệm vụ chăm sóc đến hạn trong kỳ làm xong trước hoặc đúng hạn ÷ nhiệm vụ đến hạn trong kỳ, không tính nhiệm vụ đã hủy | Nhiệm vụ chăm sóc | Phần trăm |
