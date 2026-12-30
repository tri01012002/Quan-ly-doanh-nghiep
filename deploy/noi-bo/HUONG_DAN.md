# CRM dùng thật trong mạng nội bộ (Windows)

Dùng bản này khi nhân viên nhập **khách thật**. Bản demo (`deploy\lan`, `deploy\demo`) chỉ để xem thử: mọi người chung một mật khẩu, tự sinh dữ liệu giả, không tự sao lưu.

| | Demo | Bản dùng thật |
|---|---|---|
| Địa chỉ | `http://<IP>:8010` | `http://<IP>:8020` |
| Dữ liệu | Giả, tự sinh mỗi ngày | Trống, chỉ có những gì mọi người nhập |
| Mật khẩu | Chung một mật khẩu | Mỗi người một mật khẩu |
| Sao lưu | Không | 02:00 mỗi đêm, có mã hóa |

Hai bản chạy song song, dữ liệu tách hẳn nhau.

## Cài lần đầu

Mở Docker Desktop, rồi trong PowerShell:

```powershell
git pull
cd deploy\noi-bo
powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1
```

Script hỏi họ tên chủ spa rồi tạo tài khoản chủ. Lần đăng nhập đầu, chủ phải bật xác thực hai lớp bằng ứng dụng trên điện thoại.

## Tạo tài khoản

```powershell
powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 them -Ten "Tên 1, Tên 2" -VaiTro telesale
```

Vai trò: `telesale`, `receptionist`, `technician`, `doctor`, `assistant`, `marketing`. Quản lý và kế toán thì chủ tạo trong **Cấu hình → Tài khoản đăng nhập**. Tên và mật khẩu nằm trong `deploy\noi-bo\tai-khoan.txt`: gửi riêng từng người rồi **xóa file**. Mỗi người đổi mật khẩu ở mục **Tài khoản**.

## Chuyển mọi người từ bản dùng thử sang đây

Sau khi đã tạo tài khoản cho mọi người:

```powershell
powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 chuyen
```

Lệnh này lần lượt:

1. Sao lưu bản dùng thật.
2. Đóng CRM dùng thử. Ai mở địa chỉ cũ (cổng 8010) được dẫn sang bản dùng thật. Hai website vẫn chạy.
3. Cất toàn bộ dữ liệu giả vào một tệp `du-lieu-gia-<ngày giờ>.tar.gz` trong thư mục `Danama-sao-luu`.
4. Liệt kê khách do người nhập ở bản dùng thử, hỏi lại, rồi chuyển họ kèm ghi chú và lịch sử chăm sóc. Số điện thoại đã có thì giữ nguyên, nên chạy lại không bị trùng.

Lịch hẹn và tiền ở bản dùng thử được chép thành ghi chú, cần nhập lại nếu là thật. Dịch vụ, bảng giá, nhân viên không tự chuyển.

Dùng lại dữ liệu giả, trong `deploy\lan`:

- `lan.ps1 molai`: mở lại CRM dùng thử như lúc đóng.
- `lan.ps1 nap -Tep "C:\...\du-lieu-gia-....tar.gz"`: nạp một tệp đã cất. Dữ liệu demo đang có được giữ sang bên cạnh. Nạp trên máy khác thì chép cả `deploy\lan\.env`.

Tệp dữ liệu giả không mã hóa và có cả những khách mọi người đã nhập: đừng gửi ra ngoài.

## Trước khi nhập khách thật

- Chép `BACKUP_ENCRYPTION_KEY` trong `deploy\noi-bo\.env` vào nơi an toàn khác máy này. Mất khóa thì không khôi phục được bản sao lưu.
- Chép thư mục `Danama-sao-luu` (trong thư mục người dùng Windows) sang ổ khác mỗi tuần. Hỏng laptop mà chỉ có một bản là mất hết.
- Dùng Wi-Fi riêng của nhân viên, có mật khẩu, không phải Wi-Fi cho khách: bản này chưa có HTTPS nên dữ liệu đi trong mạng không được mã hóa.
- Đặt mật khẩu Windows và bật BitLocker cho laptop.

## Trợ lý AI

Chạy ngay, không cần khóa. Muốn AI viết lời và nhận xét: chủ nhập khóa Claude ở **Cấu hình → Trợ lý AI**. AI tự gọi điện cần tên miền HTTPS và tổng đài, bản nội bộ chưa gọi được. Chi tiết: [docs/TRO_LY_AI.md](../../docs/TRO_LY_AI.md).

## Website massage

Chạy cùng hệ thống ở `http://<IP>:8017`. Đổi cổng: dòng `WEB_MASSAGE_PORT` trong `deploy\noi-bo\.env`. Khách vào cơ sở **Danama**, cơ sở này phải bật mảng Massage.

Đưa dịch vụ massage vào bảng giá để khách đặt được giờ trống (hỏi lại trước khi thêm, dịch vụ đã có giữ nguyên):

```powershell
powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 dichvu
```

Sau đó chọn dịch vụ cho từng kỹ thuật viên ở **Nhân viên** và xếp ca. Chưa làm thì website vẫn nhận yêu cầu, lễ tân gọi lại. Chi tiết: [websites/massage/README.md](../../websites/massage/README.md).

## Dịch vụ nha khoa

58 dịch vụ theo bảng giá in của APEC. Không dịch vụ nào có giá cố định (trừ khám và tư vấn miễn phí): lễ tân nhập giá khi đặt lịch, mức giá in chỉ là gợi ý. Lệnh đầu chỉ xem, lệnh sau mới thêm; dịch vụ đã có giữ nguyên:

```powershell
docker exec danama-that-api-1 python scripts/dental_menu.py
docker exec danama-that-api-1 python scripts/dental_menu.py --add
```

Bảng giá in không ghi thời lượng nên số phút là tạm đặt: sửa ở **Cấu hình → Dịch vụ & bảng giá**.

## Lệnh khác

`saoluu`: sao lưu ngay. `info`: xem địa chỉ. `stop`: tắt, dữ liệu vẫn giữ. Không có lệnh xóa dữ liệu.

**Không chạy** `docker volume prune` hay bấm *Clean / Purge data*, *Reset to factory defaults* trong Docker Desktop: các lệnh đó xóa dữ liệu thật.

Khi có tên miền, chuyển sang bản chính thức có HTTPS: [docs/VAN_HANH.md](../../docs/VAN_HANH.md).
