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

## Trước khi nhập khách thật

- Chép `BACKUP_ENCRYPTION_KEY` trong `deploy\noi-bo\.env` vào nơi an toàn khác máy này. Mất khóa thì không khôi phục được bản sao lưu.
- Chép thư mục `Danama-sao-luu` (trong thư mục người dùng Windows) sang ổ khác mỗi tuần. Hỏng laptop mà chỉ có một bản là mất hết.
- Dùng Wi-Fi riêng của nhân viên, có mật khẩu, không phải Wi-Fi cho khách: bản này chưa có HTTPS nên dữ liệu đi trong mạng không được mã hóa.
- Đặt mật khẩu Windows và bật BitLocker cho laptop.

## Lệnh khác

`saoluu`: sao lưu ngay. `info`: xem địa chỉ. `stop`: tắt, dữ liệu vẫn giữ. Không có lệnh xóa dữ liệu.

**Không chạy** `docker volume prune` hay bấm *Clean / Purge data*, *Reset to factory defaults* trong Docker Desktop: các lệnh đó xóa dữ liệu thật.

Khi có tên miền, chuyển sang bản chính thức có HTTPS: [docs/VAN_HANH.md](../../docs/VAN_HANH.md).
