# Đưa hệ thống lên Raspberry Pi 5

CRM, website Danama, website APEC và website massage chạy trên một Pi đặt tại phòng khám, ra Internet qua Cloudflare Tunnel (có HTTPS, không mở cổng modem). Máy Windows cũ vẫn chạy bình thường cho đến ngày chuyển (mục 8).

App khách hàng APEC **chưa** nằm trong bộ này: app còn chạy dữ liệu mẫu và chưa có dịch vụ gửi SMS.

## 1. Chuẩn bị

- Raspberry Pi 5 8GB, nguồn chính hãng 27W, quạt tản nhiệt, **dây LAN** vào cùng mạng với Wi-Fi nhân viên dùng.
- SSD 240GB: loại SATA cần hộp USB 3.0, loại M.2 NVMe cần mạch gắn M.2.
- Bộ lưu điện (UPS) cho Pi và modem.
- Tên miền, quản lý DNS trong một tài khoản Cloudflare (gói miễn phí). Mua ở nhà cung cấp khác thì đổi máy chủ tên miền (nameserver) sang Cloudflare. Nếu tên miền đang dùng cho email, kiểm tra Cloudflare đã chép đủ các dòng MX và TXT rồi mới đổi.
- Một tài khoản Google Drive để chứa bản sao lưu (đã mã hóa trước khi gửi).

## 2. Cài hệ điều hành lên SSD

1. Trên Windows mở Raspberry Pi Imager, cắm SSD, chọn **Raspberry Pi 5** và **Raspberry Pi OS Lite (64-bit)**. Imager xóa sạch ổ được chọn, nên kiểm tra đúng ổ SSD.
2. Trong phần tùy chỉnh: đặt tên máy `danama`, tên người dùng và mật khẩu riêng, bật SSH.
3. Gắn SSD vào Pi, rút thẻ nhớ, cắm dây LAN rồi bật nguồn.
4. Trong modem, **đặt cố định địa chỉ IP** cho Pi (DHCP reservation).

## 3. Cài Docker

Từ Windows: `ssh <tên người dùng>@<IP của Pi>`. Trên Pi:

```bash
sudo apt update && sudo apt full-upgrade -y
curl -fsSL https://get.docker.com -o cai-docker.sh
sudo sh cai-docker.sh
```

## 4. Cài hệ thống

Trên Windows, tại thư mục dự án:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\pi\dong-goi.ps1
scp $env:USERPROFILE\Danama-len-pi\danama-ma-<giờ>.tar.gz <tên>@<IP của Pi>:
```

Trên Pi:

```bash
tar -xzf danama-ma-*.tar.gz
sudo bash danama/deploy/pi/danama.sh cai-dat
rm -r danama danama-ma-*.tar.gz
```

Lệnh này hỏi các tên miền (chưa có thì Enter, có rồi thì chạy `sudo danama ten-mien`), dựng hệ thống, bật tường lửa và tự cập nhật bảo mật. Lúc này CRM chưa có đường ra Internet.

## 5. Tập dượt với dữ liệu thật

Trên Windows (CRM vẫn chạy):

```powershell
powershell -ExecutionPolicy Bypass -File deploy\pi\dong-goi.ps1 dulieu
scp -r $env:USERPROFILE\Danama-len-pi\du-lieu-<giờ> <tên>@<IP của Pi>:
```

Trên Pi:

```bash
sudo danama nap-du-lieu du-lieu-<giờ>
sudo danama sao-luu
sudo danama thu-khoi-phuc
sudo danama trang-thai
```

Lệnh nạp tự so số dòng từng bảng với máy cũ, lệch là dừng. Thư mục `du-lieu-...` có dữ liệu khách và khóa: xóa ở cả hai máy khi xong.

## 6. Tạo đường ra Internet trong Cloudflare

Trong Cloudflare, mục **Networking > Tunnels** (giao diện cũ: Zero Trust > Networks > Tunnels), bấm **Create Tunnel**, tên `danama`. Chép chuỗi dài bắt đầu bằng `eyJ` trong lệnh cài mà trang đó đưa ra. **Đây là chìa khóa, không gửi cho ai.** Không cần chạy lệnh đó.

Trong thẻ **Routes** của tunnel, bấm **Add route > Published application** (giao diện cũ: Public hostname) cho từng tên dưới đây. **Tất cả** đều là loại `HTTP`, địa chỉ `caddy:80`:

| Tên | Dùng cho |
|---|---|
| `crm.tenmien.vn` | CRM |
| `tenmien.vn`, `www.tenmien.vn` | Website Danama |
| tên miền APEC, có và không có `www` | Website APEC |
| tên miền massage, có và không có `www` | Website massage |

**Website massage chỉ mở ra Internet sau khi thay lời khen, huy hiệu và các mục "(Demo)" bằng thông tin thật** ([danh sách](../../websites/massage/README.md)). Chưa thay thì để trống tên miền massage lúc cài.

Trong **SSL/TLS > Edge Certificates** của từng tên miền, bật **Always Use HTTPS**.

**Mở website trước, CRM sau:** khi chưa ghi tên miền CRM, `sudo danama mo-internet` chỉ mở các website. Ghi tên miền CRM bằng `sudo danama ten-mien` rồi chạy lại lệnh đó thì CRM mới mở, sau khi không còn ai dùng mật khẩu mặc định (`sudo danama doi-mat-khau` cấp mật khẩu riêng) và đã có nơi chép bản sao lưu (mục 7).

## 7. Sao lưu ra nơi khác

Trên Pi: `sudo rclone config`, tạo remote tên đúng là **`danama-ngoai`**, loại Google Drive, quyền `drive.file`. Khi được hỏi mở trình duyệt, chọn **No** rồi làm theo hướng dẫn trên màn hình để đăng nhập từ máy Windows.

CRM sao lưu lúc 02:00, bản đã mã hóa được chép ra ngoài lúc 02:30. **Khóa `BACKUP_ENCRYPTION_KEY`** nằm trong `/srv/danama/.env`: cất thêm một bản ở nơi khác, không để cùng Google Drive đó. Mất khóa là không mở được bản sao lưu.

## 8. Ngày chuyển

Chọn lúc phòng khám nghỉ. Trước đó mọi người phải đổi mật khẩu mặc định trên CRM cũ, vì lệnh mở Internet từ chối khi còn tài khoản dùng mật khẩu đó.

1. Windows: `dong-goi.ps1 chuyenhan`, gõ `CHUYEN`. CRM cũ dừng để không ai nhập thêm; dữ liệu ở đó vẫn nguyên.
2. Chép thư mục `du-lieu-...` mới sang Pi, chạy `sudo danama nap-du-lieu du-lieu-<giờ>`, gõ `THAY`.
3. `sudo danama bo-do`
4. `sudo danama mo-internet`
5. Đăng nhập thử bằng 4G. Chủ spa, quản lý, kế toán được yêu cầu cài **xác thực hai lớp**: cần ứng dụng như Google Authenticator, và cất các mã dự phòng.
6. Báo mọi người địa chỉ mới. Địa chỉ `http://192.168...:8010` cũ không dùng nữa.

**Quay lại máy cũ** (khi chưa nhập gì trên Pi): `sudo danama dong-internet`, rồi trên Windows:

```powershell
docker start danama-that-api-1 danama-that-jobs-1 danama-that-website-1 danama-that-website-apec-1 danama-that-caddy-1
docker start danama-that-massage-crm-1 danama-that-massage-1   # nếu máy có website massage
Enable-ScheduledTask -TaskName 'Danama cham cong Wi-Fi'; Start-ScheduledTask -TaskName 'Danama cham cong Wi-Fi'
```

Không để hai bên cùng nhận dữ liệu: khách và lịch hẹn sẽ bị tách làm hai.

## 9. Hằng ngày

| Việc | Lệnh trên Pi |
|---|---|
| Ghi hoặc đổi tên miền | `sudo danama ten-mien` |
| Xem tình trạng, nhiệt độ, nguồn, sao lưu | `sudo danama trang-thai` |
| Sao lưu ngay | `sudo danama sao-luu` |
| Thử bản sao lưu có mở được không (mỗi tháng) | `sudo danama thu-khoi-phuc` |
| Cập nhật phiên bản mới | làm lại mục 4, dữ liệu giữ nguyên |
| Ngắt Internet khẩn cấp | `sudo danama dong-internet` |

**Khi Internet của phòng khám mất, CRM và website cũng không mở được**, kể cả trong phòng khám.

Dữ liệu qua Tunnel được Cloudflare giải mã rồi mã hóa lại trên máy chủ của họ, có thể ở nước ngoài. Cần được chủ phòng khám đồng ý, và nêu trong chính sách dữ liệu cá nhân của các website.
