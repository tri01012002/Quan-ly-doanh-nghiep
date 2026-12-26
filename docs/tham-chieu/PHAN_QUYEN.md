# Quyền mặc định theo vai trò

> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.

- `✓` có sẵn; `–` không có nhưng chủ spa cấp được; `✕` không cấp được cho vai trò này.
- Chủ spa có mọi quyền, trừ hai quyền chuyên môn y khoa: `records.clinical`, `marketing.review`.
- Quyền đang áp dụng thật xem ở **Cấu hình → Phân quyền** (chủ spa có thể đã đổi). Máy chủ kiểm quyền ở từng lệnh API, không chỉ ẩn nút.

## Khách hàng

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem danh sách và hồ sơ khách hàng (`customers.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm, sửa khách hàng; ghi chú chăm sóc; đổi trạng thái (`customers.edit`) | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ | – | – |
| Giao khách cho người phụ trách, đổi chi nhánh của khách (`customers.assign`) | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Xem số điện thoại, email, ngày sinh, ghi chú của khách (không có: chỉ thấy số đã che) (`customers.contact`) | ✓ | ✓ | ✓ | – | ✓ | – | ✓ | ✓ | ✓ | – |
| Tải danh sách khách hàng (CSV) (`customers.export`) | ✓ | – | – | – | – | – | – | – | – | – |
| Xem danh sách nghi trùng, duyệt gộp hồ sơ khách (`customers.merge`) | ✓ | – | – | – | – | – | – | – | – | – |
| Xóa (ẩn) và phục hồi hồ sơ khách (`customers.delete`) | ✓ | – | – | – | – | – | – | – | – | – |
| Thấy khách của mọi chi nhánh (tài khoản không bị giới hạn chi nhánh) (`customers.all_branches`) | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | ✓ | – |
| Gắn, đổi mã CTV (cộng tác viên) giới thiệu khách (`customers.collaborator`) | ✓ | ✓ | – | – | – | – | ✓ | ✓ | – | – |
| Quản lý cộng tác viên: thêm, sửa, khóa CTV và mã giới thiệu (`collaborators.manage`) | ✓ | – | – | – | – | – | ✓ | ✓ | – | – |
| Xem mọi khách của cơ sở (không có: chỉ khách mình được giao, mình làm dịch vụ hoặc mình mang về) (`customers.everyone`) | ✓ | – | – | – | – | – | – | – | – | – |
| Thấy thêm khách đã có lịch hẹn, phiếu thu hoặc kế hoạch ở cơ sở, để thu tiền và đối soát (`customers.money`) | – | – | – | – | – | – | ✓ | ✓ | ✓ | – |
| Xem nhiệm vụ chăm sóc và hiệu quả telesales của mọi người (không có: chỉ thấy của mình) (`care.view_all`) | ✓ | – | – | – | – | – | – | – | – | – |

## Báo cáo

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Tải báo cáo (hoa hồng, chấm công…) ra file (`reports.export`) | ✓ | – | – | – | – | – | ✓ | ✓ | – | – |
| Lập chỉ tiêu KPI theo tháng (chủ spa duyệt mới có hiệu lực) (`kpi.propose`) | ✓ | – | – | – | – | – | – | – | – | – |
| Hỏi trợ lý AI nội bộ (chỉ trả lời trong phạm vi dữ liệu được xem) (`assistant.use`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## Kế toán

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Ghi nhận doanh thu: số tiền thu, giảm giá, nhân viên tư vấn / thực hiện / giới thiệu / phụ tá và tỷ lệ chia (`revenue.record`) | ✓ | ✓ | – | – | – | – | ✓ | ✓ | – | – |
| Thu tiền (tiền mặt, chuyển khoản, thẻ, đặt cọc, tạm ứng), tạo và in phiếu thu, chốt két (`payments.collect`) | – | – | – | – | – | – | ✓ | ✓ | ✓ | – |
| Lập phiếu hoàn tiền (chờ phê duyệt) (`refunds.request`) | ✕ | ✕ | – | – | – | – | ✓ | ✓ | ✕ | – |
| Phê duyệt hoàn tiền (`refunds.approve`) | ✕ | ✕ | – | – | – | – | – | ✓ | ✕ | – |
| Cấu hình chính sách hoa hồng (tỷ lệ, cách tính, ngày hiệu lực) (`commissions.configure`) | – | ✕ | – | – | – | – | – | ✓ | ✕ | – |
| Xem báo cáo kế toán: doanh thu ngày / tháng, theo nhân viên, theo CTV, hoa hồng, công nợ, lãi lỗ (`reports.accounting`) | ✓ | – | – | – | – | – | ✓ | ✓ | – | – |
| Khóa sổ kế toán: chốt kỳ, không sửa được tiền và hàng của các ngày đã chốt (`books.lock`) | ✕ | ✕ | – | – | – | – | ✓ | ✓ | ✕ | – |
| Chốt bảng hoa hồng tháng (không đổi theo tỷ lệ mới nữa) (`commissions.close`) | ✓ | – | – | – | – | – | ✓ | ✓ | – | – |
| Xem lịch sử thao tác (ai sửa gì, lúc nào) (`audit.view`) | – | ✕ | – | – | – | – | ✓ | ✓ | – | – |
| Kiểm tra, sửa bảng công (ngày công, nửa công, loại nghỉ), bắt buộc ghi lý do (`timesheet.manage`) | – | – | – | – | – | – | ✓ | ✓ | – | – |
| Duyệt hoặc trả lại bảng tổng hợp công & hoa hồng đã chốt (`commissions.approve`) | ✓ | ✕ | – | – | – | – | – | ✓ | ✕ | – |
| Ghi nhận đã thanh toán hoa hồng cho nhân viên / CTV (`commissions.pay`) | – | – | – | – | – | – | ✓ | ✓ | – | – |
| Điều chỉnh hoa hồng (cộng / trừ, bắt buộc lý do) trong tháng chưa chốt (`commissions.adjust`) | – | ✕ | – | – | – | – | ✓ | ✓ | ✕ | – |
| Mở lại tháng hoa hồng đã chốt (bắt buộc lý do, lưu lịch sử; không mở khi đã trả) (`commissions.reopen`) | – | ✕ | – | – | – | – | – | ✓ | ✕ | – |
| Xem giá vốn và tổng giá trị tồn kho (`stock.value`) | ✓ | – | – | – | – | – | ✓ | ✓ | – | – |

## Quản trị

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Thêm, sửa nhân viên và tạo tài khoản cho nhân viên cấp dưới (trong phạm vi chi nhánh của mình) (`staff.manage`) | – | – | – | – | – | – | – | – | – | – |
| Xem, tạm dừng, chạy lại các quy trình tự động (`automation.manage`) | ✓ | – | – | – | – | – | – | – | – | – |
| Theo dõi nghiệm thu: lỗi, yêu cầu thay đổi, bàn giao, sự cố (`tickets.manage`) | ✓ | – | – | – | – | – | – | – | – | – |
| Duyệt yêu cầu thay đổi, xác nhận nghiệm thu (`tickets.approve`) | – | – | – | – | – | – | – | – | – | – |

## Truyền thông

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Lập kế hoạch truyền thông, soạn nội dung, trang đăng ký, nhập kết quả, xử lý bình luận (`marketing.manage`) | ✓ | – | – | – | – | ✓ | – | – | – | – |
| Phê duyệt kế hoạch truyền thông và nội dung trước khi xuất bản (`marketing.approve`) | ✓ | – | – | – | – | – | – | – | – | – |
| Kiểm duyệt chuyên môn nội dung y khoa (Điều 9.4) (`marketing.review`) | ✕ | ✕ | ✕ | ✕ | ✓ | ✕ | ✕ | ✕ | ✕ | ✕ |

## Bảo mật

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem nhật ký truy cập dữ liệu khách và cảnh báo bảo mật (`security.view`) | – | – | – | – | – | – | – | – | – | – |

## Hồ sơ dịch vụ

| Quyền | Quản lý | Lễ tân | Telesale | KTV | Bác sĩ | Marketing | Kế toán | Kế toán trưởng | Thu ngân | Phụ tá |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem hồ sơ dịch vụ / điều trị và lịch tái khám (`records.view`) | ✓ | ✓ | – | ✓ | ✓ | – | – | – | – | ✓ |
| Mở hồ sơ, ghi buổi làm, ghi chú, chuyển người phụ trách, hẹn tái khám (`records.edit`) | ✓ | ✓ | – | ✓ | ✓ | – | – | – | – | ✓ |
| Ghi chẩn đoán, chỉ định, chống chỉ định, phác đồ; đóng hồ sơ (quyết định chuyên môn) (`records.clinical`) | – | – | – | – | ✓ | – | – | – | – | – |
| Xem, tải lên tệp đính kèm hồ sơ (phim, ảnh trước/sau, cam kết) (`records.files`) | ✓ | – | – | ✓ | ✓ | – | – | – | – | ✓ |
