# Quyền mặc định theo vai trò

> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.

- `✓` có sẵn; `–` không có nhưng chủ spa cấp được; `✕` không cấp được cho vai trò này.
- Chủ spa có mọi quyền, trừ các quyền chuyên môn y khoa: `marketing.review`, `records.clinical`, `records.close`, `records.reopen`.
- Quyền đang áp dụng thật xem ở **Cấu hình → Phân quyền** (chủ spa có thể đã đổi). Máy chủ kiểm quyền ở từng lệnh API, không chỉ ẩn nút.

## Tổng quan

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem bảng điều hành (`dashboard.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | ✓ | ✓ |
| Tải bảng điều hành ra file (`dashboard.export`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem báo cáo tổng hợp (`reports.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | ✓ | ✓ |
| Tải báo cáo (hoa hồng, chấm công, công nợ…) ra file (`reports.export`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem chỉ tiêu và kết quả KPI (`kpi.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | ✓ | ✓ |
| Lập, sửa chỉ tiêu KPI theo tháng (chủ spa duyệt mới có hiệu lực) (`kpi.propose`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Duyệt chỉ tiêu KPI (`kpi.approve`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Từ chối chỉ tiêu KPI (`kpi.reject`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Thu hồi chỉ tiêu đã duyệt (`kpi.withdraw`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem công thức các chỉ số (`metrics.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | ✓ | ✓ |
| Duyệt công thức các chỉ số (`metrics.approve`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem báo cáo hằng ngày toàn hệ thống (`daily_report.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình giờ gửi, người nhận báo cáo (`daily_report.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |

## Khách hàng

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem khách hàng (`customers.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm khách hàng (`customers.add`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | ✓ |
| Sửa thông tin khách hàng (`customers.edit`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | ✓ |
| Xóa (ẩn) hồ sơ khách, từng người một (chỉ chủ) (`customers.delete`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Phục hồi hồ sơ khách đã ẩn (`customers.restore`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Giao khách cho người phụ trách (`customers.assign`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – |
| Tải danh sách khách hàng ra file (`customers.export`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem thông tin liên hệ của khách (`customers.contact`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | – | – | ✓ | ✓ | ✓ |
| Thêm ghi chú chăm sóc (`customers.notes_add`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ |
| Sửa ghi chú do mình tạo (`customers.notes_edit`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ |
| Đổi trạng thái, hạng, nhu cầu của khách (`customers.status`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | ✓ | ✓ |
| Đổi cơ sở phụ trách khách (`customers.transfer`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – |
| Xem danh sách nghi trùng (`customers.merge`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Đề nghị gộp hồ sơ khách (`customers.merge_request`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | ✓ |
| Duyệt gộp hồ sơ khách (`customers.merge_approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Từ chối gộp hồ sơ khách (`customers.merge_reject`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Gắn, đổi người giới thiệu khách (`customers.collaborator`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem danh sách cộng tác viên (`collaborators.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Thêm cộng tác viên (`collaborators.add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa cộng tác viên, mức hoa hồng của CTV (`collaborators.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Khóa cộng tác viên (`collaborators.lock`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Mở khóa cộng tác viên (`collaborators.unlock`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Mở Khách 360, phễu khách, lịch sử chăm sóc (`crm.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | – | ✓ | – | – | – |
| Ghi nhận khách đồng ý xử lý dữ liệu sức khỏe (`crm.consent`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | – | – |
| Xem phiếu phục vụ, ảnh của khách (`crm.charts`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | – | – | – | – | – |
| Ghi phiếu phục vụ, thêm ảnh (`crm.charts_add`) | – | – | – | – | – | ✓ | ✓ | ✓ | – | – | – | – | – |
| Xem khách đăng ký từ website, trang đăng ký (`leads.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | ✓ |
| Xử lý, bỏ đánh dấu rác (`leads.handle`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | ✓ |
| Xem cấu hình, mã QR và số liệu app khách (`customer_app.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình app khách hàng (`customer_app.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |

## Lịch hẹn

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem lịch hẹn (`bookings.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Đặt lịch (`bookings.add`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Sửa, đổi lịch, đổi người làm (`bookings.edit`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Phân công người thực hiện (Phân việc) (`bookings.assign`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | – | ✓ | – | – | – | – | – |
| Xác nhận lịch (`bookings.confirm`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Hủy lịch (`bookings.cancel`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Ghi khách đã đến, khách không đến (`bookings.check_in`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – |
| Xem phòng, giường, ghế, máy (`resources.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm phòng, giường, ghế, máy (`resources.add`) | – | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Ngừng dùng phòng, giường, ghế, máy (`resources.lock`) | – | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Dùng lại phòng, giường, ghế, máy (`resources.unlock`) | – | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |

## Dịch vụ

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem danh mục dịch vụ (`services.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm dịch vụ vào danh mục (`services.add`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Sửa thông tin dịch vụ (tên, mô tả, thời lượng, phòng máy) (`services.edit`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Ngừng hoạt động dịch vụ (`services.deactivate`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Cho dịch vụ hoạt động lại (`services.restore`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Đổi giá bán, thuế suất trong bảng giá và gói (`services.price`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Đổi nhóm, tỷ lệ hoa hồng gắn với dịch vụ (`services.commission`) | – | – | – | – | – | – | – | – | – | – | – | – | ✓ |
| Xem giá vốn, giá trị tồn kho (`stock.value`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa định mức vật tư của dịch vụ (`services.materials`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem gói, liệu trình (`packages.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ |
| Thêm gói, liệu trình (`packages.add`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Sửa, ngừng bán gói, liệu trình (`packages.edit`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Bán gói, liệu trình cho khách (`packages.sell`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – |
| Xem dịch vụ, kế hoạch của khách (`customer_services.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ |
| Thêm dịch vụ cho khách (`customer_services.add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Sửa dịch vụ của khách (`customer_services.edit`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Đổi người thực hiện dịch vụ của khách (`customer_services.performer`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Xác nhận khách đồng ý dịch vụ phát sinh tiền (`customer_services.confirm`) | ✓ | ✓ | ✓ | ✓ | – | – | – | ✓ | – | – | – | ✓ | ✓ |
| Hủy dịch vụ của khách (`customer_services.cancel`) | ✓ | ✓ | ✓ | ✓ | – | – | – | ✓ | – | – | – | ✓ | ✓ |
| Đổi đơn giá, giảm giá trên dịch vụ của khách (`customer_services.price`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Ghi nhận buổi thực hiện (`sessions.add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | ✓ |
| Sửa ghi chú, kết quả buổi thực hiện (`sessions.edit`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Xác nhận hoàn thành dịch vụ (`sessions.complete`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Bỏ xác nhận hoàn thành (ghi nhầm) (`sessions.undo`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xin giảm giá vượt mức cho phép (`discounts.request`) | ✓ | ✓ | ✓ | ✓ | – | – | – | ✓ | – | – | – | ✓ | ✓ |
| Duyệt giảm giá vượt mức (`discounts.approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Từ chối giảm giá vượt mức (`discounts.reject`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Ghi nhận doanh thu: tiền thu, giảm giá, người tham gia và tỷ lệ chia (`revenue.record`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem chính sách hoa hồng (`commissions.policy_view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Cấu hình chính sách hoa hồng (tỷ lệ, cách tính, ngày hiệu lực) (`commissions.configure`) | – | – | – | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |

## Hồ sơ dịch vụ

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem hồ sơ dịch vụ, điều trị (`records.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Mở hồ sơ mới (`records.add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Sửa thông tin hồ sơ (`records.edit`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Chuyển người phụ trách hồ sơ (`records.assign`) | ✓ | ✓ | ✓ | ✓ | – | – | – | ✓ | – | – | – | – | – |
| Xem hồ sơ massage, vật lý trị liệu (`records.therapy`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Xem hồ sơ thẩm mỹ (`records.aesthetic`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Xem hồ sơ nha khoa (`records.dental`) | ✓ | – | ✓ | ✓ | – | – | – | ✓ | ✓ | – | – | – | – |
| Thêm ghi chú vào hồ sơ (`records.notes_add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Xem tệp đính kèm hồ sơ (phim, ảnh trước/sau, cam kết) (`records.files`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Tải tệp lên hồ sơ (`records.files_add`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Gỡ tệp khỏi hồ sơ (vẫn lưu lịch sử) (`records.files_delete`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Xem chẩn đoán, chỉ định, phác đồ (`records.clinical_view`) | ✓ | ✓ | ✓ | – | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Ghi chẩn đoán, chỉ định, chống chỉ định, phác đồ (`records.clinical`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✓ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Đóng hồ sơ (quyết định chuyên môn) (`records.close`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✓ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Mở lại hồ sơ đã đóng (`records.reopen`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✓ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Xem lịch tái khám (`follow_ups.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Hẹn tái khám (`follow_ups.add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Dời, hoãn, hủy, ghi đã tái khám (`follow_ups.edit`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ | – | – | – | – |

## Chăm sóc khách hàng

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem việc chăm sóc (`care.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | – | ✓ | – | – | – |
| Tạo việc chăm sóc (`care.add`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Ghi kết quả chăm sóc, hẹn gọi lại (`care.work`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | ✓ | – | ✓ | – | – | – |
| Giao lại, đổi việc chăm sóc của người khác (`care.assign`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem cấu hình chăm sóc tự động (`care.settings_view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình chia khách, tạo việc tự động (`care.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem hộp thư (`inbox.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Trả lời, nhận xử lý hội thoại (`inbox.reply`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Xem cuộc gọi, nghe ghi âm (`calls.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Sửa bản chép lời, chấm lại cuộc gọi (`calls.score`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình tổng đài, kịch bản chấm (`calls.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem cấu hình tổng đài (`calls.settings_view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem kịch bản cuộc gọi (`guides.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – |
| Thêm, sửa kịch bản (`guides.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xóa kịch bản (`guides.delete`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Duyệt kịch bản để dùng (`guides.approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem danh sách khách cần nhắc (`recalls.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Ghi kết quả nhắc, gửi tin nhắc (`recalls.contact`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Cấu hình chu kỳ nhắc (`recalls.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem kết quả nhắc tái khám (`recalls.results`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | ✓ | ✓ |
| Xem đánh giá của khách (`feedback.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | ✓ | ✓ |
| Ghi xử lý đánh giá thấp (`feedback.handle`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |

## Tiền và hàng

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem tiền thu trong ngày, két (`payments.view`) | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ | ✓ |
| Thu tiền (tiền mặt, chuyển khoản, thẻ, đặt cọc, tạm ứng) (`payments.collect`) | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ | ✓ |
| Xác nhận tiền chuyển khoản, thẻ đã về (`payments.confirm`) | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ | ✓ |
| Hủy phiếu thu ghi nhầm (`payments.void`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | ✓ |
| In phiếu thu (`payments.print`) | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ | ✓ |
| Chốt két (`payments.close_drawer`) | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ | ✓ |
| Lập phiếu hoàn tiền (chờ phê duyệt) (`refunds.request`) | ✕ | ✕ | ✕ | ✕ | – | – | – | – | – | – | ✕ | ✓ | ✓ |
| Phê duyệt hoàn tiền (`refunds.approve`) | ✕ | ✕ | ✕ | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Từ chối hoàn tiền (`refunds.reject`) | ✕ | ✕ | ✕ | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Xem phiếu chi (`expenses.view`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Lập phiếu chi (`expenses.add`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Chi khoản lớn, chuyển khoản, mọi loại chi (không có: chỉ khoản nhỏ tiền mặt) (`expenses.large`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Hủy phiếu chi (`expenses.void`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Khai chi phí định kỳ (`expenses.recurring`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem nhà cung cấp (`suppliers.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Thêm nhà cung cấp (`suppliers.add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa nhà cung cấp (`suppliers.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem hóa đơn (`invoices.view`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Lập hóa đơn nháp (`invoices.create`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa, bỏ hóa đơn nháp (`invoices.edit`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Phát hành hóa đơn (`invoices.issue`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Hủy, thay thế, điều chỉnh hóa đơn đã phát hành (`invoices.correct`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Cấu hình hóa đơn, chữ ký số, thuế suất (`invoices.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Thêm vật tư (`materials.add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa vật tư (`materials.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem tồn kho (`stock.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Nhập kho (`stock.receive`) | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | ✓ | ✓ |
| Xuất dùng vật tư (`stock.use`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Kiểm kê, điều chỉnh tồn (`stock.count`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xuất hủy (`stock.write_off`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Hủy phiếu nhập (`stock.void`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem đơn labo (`labo.view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Đặt labo (`labo.add`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Nhận, gắn, làm lại labo (`labo.edit`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Hủy đơn labo (`labo.cancel`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | ✓ | ✓ | – | – | – | ✓ | ✓ |
| Xem chứng từ, đồng bộ, đối soát (`accounting.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Đồng bộ, đối soát, xử lý lỗi (`accounting.operate`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa môi trường thử của phần mềm kế toán (`accounting.sandbox`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem doanh thu ngày, tháng, theo nhân viên, theo CTV (`reports.accounting`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem công nợ khách hàng (`debts.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem lãi lỗ, lợi nhuận (`profit.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem trạng thái khóa sổ (`books.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Khóa sổ: không sửa được tiền và hàng của các ngày đã chốt (`books.lock`) | ✕ | ✕ | ✕ | ✕ | – | – | – | – | – | – | ✕ | ✓ | ✓ |
| Mở lại ngày đã khóa sổ (`books.unlock`) | ✕ | ✕ | ✕ | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Xem số liệu thuế (`tax.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Lập số liệu thuế của kỳ (`tax.prepare`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Kiểm tra số liệu thuế (`tax.check`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Duyệt số liệu thuế (`tax.approve`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Mở lại kỳ thuế đã duyệt (`tax.reopen`) | – | – | – | – | – | – | – | – | – | – | – | – | – |

## Nhân sự

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem hồ sơ nhân viên (`staff.view`) | ✓ | ✓ | ✓ | – | – | ✓ | – | – | – | – | – | ✓ | ✓ |
| Thêm nhân viên (`staff.add`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Sửa thông tin nhân viên (`staff.edit`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Cho nhân viên nghỉ việc (khóa) (`staff.lock`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Cho nhân viên làm lại (mở khóa) (`staff.unlock`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Gán, đổi chức danh (`staff.title`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Gán, đổi phòng ban (`staff.department`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Chuyển nhân viên sang cơ sở khác (`staff.transfer`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Sửa kỹ năng, chứng chỉ của nhân viên (`staff.skills`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Xem nhóm nhân viên (`teams.view`) | ✓ | ✓ | ✓ | – | – | ✓ | – | – | – | – | – | – | – |
| Thêm nhóm (`teams.add`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Đổi tên, ngừng dùng nhóm (`teams.edit`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Phân nhân viên vào nhóm, chọn trưởng nhóm (`teams.assign`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Xem tài khoản đăng nhập (`accounts.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Tạo tài khoản cho nhân viên cấp dưới (`accounts.create`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Sửa tài khoản cấp dưới (nhân viên gắn với tài khoản) (`accounts.edit`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Khóa tài khoản cấp dưới (`accounts.lock`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Mở khóa tài khoản cấp dưới (`accounts.unlock`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Đặt lại mật khẩu, xác thực hai lớp cho cấp dưới (`accounts.password`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Đổi vai trò, cơ sở của tài khoản cấp dưới (`accounts.role`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem ca làm việc (`shifts.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Xếp ca (`shifts.add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Hủy ca (`shifts.cancel`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Duyệt đăng ký lịch tuần (`shifts.week_approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Từ chối đăng ký lịch tuần (`shifts.week_reject`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem lịch làm việc của người khác (`schedule.team_view`) | ✓ | ✓ | ✓ | ✓ | – | ✓ | – | – | – | – | – | – | – |
| Xem chấm công của nhân viên (`attendance.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Tự check-in, check-out (`attendance.self`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Ghi, sửa giờ chấm công cho người khác (`attendance.manual`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Nhập dữ liệu từ máy chấm công (`attendance.import`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình máy chấm công, Wi-Fi chấm công (`attendance.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem bảng công (`timesheet.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa bảng công (bắt buộc ghi lý do) (`timesheet.manage`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Nhập số công chuẩn của tháng (`timesheet.standard`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem đơn nghỉ phép, phép còn lại của mình (`leave.own_view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm đơn nghỉ phép của mình (`leave.own_add`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Sửa đơn của mình (nháp, chờ duyệt, bị trả lại) (`leave.own_edit`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Gửi đơn nghỉ phép của mình (`leave.own_send`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thu hồi đơn của mình khi chưa duyệt (`leave.own_withdraw`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Xem đơn nghỉ phép của nhân viên (`leave.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Thêm đơn nghỉ phép cho nhân viên (`leave.staff_add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Sửa đơn nghỉ phép của nhân viên khi chưa duyệt (`leave.staff_edit`) | – | ✓ | – | – | – | – | – | – | – | – | – | – | – |
| Duyệt nghỉ phép (`leave.approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Từ chối, trả lại đơn nghỉ phép (`leave.reject`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Hủy, điều chỉnh đơn đã duyệt (`leave.cancel_approved`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình chính sách, số ngày phép (`leave.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem bảng lương (`payroll.view`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Nhập, sửa lương cơ bản, phụ cấp (`payroll.salary`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Chốt bảng lương (`payroll.close`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Mở lại bảng lương đã chốt (`payroll.reopen`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Ghi nhận đã chi lương (`payroll.pay`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Cài đặt cách tính lương, bảo hiểm, ngày lễ (`payroll.configure`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Thêm khoản thưởng, phạt (`payroll.adjust`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Bỏ khoản thưởng, phạt (`payroll.adjust_delete`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem phiếu lương của mình (`payroll.own`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Xem hoa hồng của nhân viên (`commissions.view_all`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Điều chỉnh hoa hồng tháng chưa chốt (bắt buộc lý do) (`commissions.adjust`) | – | – | – | ✕ | – | – | – | – | – | – | ✕ | ✓ | ✓ |
| Ghi nhận đã trả hoa hồng (`commissions.pay`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Duyệt bảng hoa hồng đã chốt (`commissions.approve`) | ✓ | ✓ | ✓ | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Trả lại bảng hoa hồng đã chốt (`commissions.reject`) | ✓ | ✓ | ✓ | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Chốt bảng hoa hồng tháng (`commissions.close`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Mở lại tháng hoa hồng đã chốt (`commissions.reopen`) | – | – | – | ✕ | – | – | – | – | – | – | ✕ | – | ✓ |
| Xem hoa hồng của mình (`commissions.own`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## Nội bộ

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Nhắn tin nội bộ (`chat.use`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Mở tài liệu được chia sẻ, tài liệu của mình (`drive.use`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Tạo thư mục dùng chung (`drive.folders`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Hỏi trợ lý AI (chỉ trả lời trong phạm vi được xem) (`assistant.use`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Xem AI gợi ý gọi ai, nói gì (`ai.sales`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Xem các đợt AI gọi và kết quả (`ai.calls_view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – |
| Lập, bật, dừng đợt AI gọi (`ai.calls_manage`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Dùng AI hỗ trợ kế toán (thêm quyền xem của từng phần) (`ai.accounting`) | – | – | – | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem bản tin điều hành và dự báo (`ai.brief`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Giao việc từ bản tin (`ai.assign`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Nhập khóa AI, bật tắt từng phần (`ai.settings`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Xem lỗi, yêu cầu thay đổi, bàn giao (`tickets.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Ghi, cập nhật lỗi và yêu cầu thay đổi (`tickets.manage`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Duyệt yêu cầu thay đổi, xác nhận nghiệm thu (`tickets.approve`) | – | – | – | – | – | – | – | – | – | – | – | – | – |

## Marketing

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem kế hoạch, chiến dịch, nội dung (`marketing.view`) | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | ✓ | – | – | – |
| Lập kế hoạch, soạn nội dung mới (`marketing.add`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | – | – |
| Sửa kế hoạch, nội dung, nhập kết quả (`marketing.manage`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | – | – |
| Đánh dấu đã đăng nội dung đã duyệt (`marketing.publish`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | – | – |
| Phê duyệt kế hoạch và nội dung (`marketing.approve`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Trả lại kế hoạch và nội dung (`marketing.reject`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Kiểm duyệt chuyên môn nội dung y khoa (`marketing.review`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✓ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Soạn landing page, bài website (`landing.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | – | – |
| Đưa landing page lên mạng (`landing.publish`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem bình luận (`comments.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | – | – |
| Xử lý bình luận (`comments.handle`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | – | – |
| Xem hiệu quả nguồn khách, quảng cáo (`sources.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – | – | ✓ | – | ✓ | ✓ |
| Nhập chi phí, số liệu quảng cáo (`sources.edit`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | ✓ | – | – | – |

## Cấu hình

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem doanh nghiệp, thương hiệu (`companies.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm doanh nghiệp (`companies.add`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Sửa doanh nghiệp, thương hiệu (`companies.edit`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem cơ sở (`branches.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm cơ sở (`branches.add`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Sửa cơ sở, giờ mở cửa, loại hình (`branches.edit`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xóa (ẩn) cơ sở (`branches.delete`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Phục hồi cơ sở đã xóa (`branches.restore`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem tổng quan theo mô hình (`business_models.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | ✓ | ✓ |
| Sửa trường hồ sơ theo mô hình (`business_models.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem trưởng hạng mục (`category_leads.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Chọn trưởng hạng mục (`category_leads.assign`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem bảng phân quyền (`permissions.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | ✓ |
| Đổi vai trò, quyền, phạm vi dữ liệu (`permissions.configure`) | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ | ✕ |
| Xem kênh chat, ZNS (`channels.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Cấu hình kênh chat, ZNS (`channels.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem tri thức, chính sách (`knowledge.view`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm, sửa tri thức cho AI (`knowledge.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem quy trình tự động và nhật ký (`automation.view`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Tạm dừng, chạy lại quy trình tự động (`automation.manage`) | ✓ | ✓ | ✓ | – | – | – | – | – | – | – | – | – | – |
| Xem tình trạng hệ thống (`system.view`) | ✓ | – | ✓ | – | – | – | – | – | – | – | – | – | – |
| Chạy sao lưu (`system.backup`) | – | – | – | – | – | – | – | – | – | – | – | – | – |

## Bảo mật

| Quyền | Quản lý nhiều cơ sở | Quản lý Spa | Quản lý Nha khoa | Lễ tân | Telesale | Trưởng nhóm | Kỹ thuật viên | Bác sĩ | Phụ tá | Marketing | Thu ngân | Kế toán viên | Kế toán trưởng |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Xem lịch sử thao tác (ai sửa gì, lúc nào) (`audit.view`) | – | – | – | ✕ | – | – | – | – | – | – | – | ✓ | ✓ |
| Xem ai mở dữ liệu khách, cảnh báo bảo mật (`security.view`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Cấu hình cảnh báo bảo mật (`security.configure`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Xem nhật ký đăng nhập (`logins.view`) | ✓ | – | – | – | – | – | – | – | – | – | – | – | – |
| Mở khóa đăng nhập sớm (`logins.unlock`) | – | – | – | – | – | – | – | – | – | – | – | – | – |
