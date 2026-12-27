# Chạy demo website Danama và CRM 24/7 trên laptop Windows

Một lần cài chạy cả hai, mỗi bên một link: **website Danama** cho khách xem và đặt lịch, **CRM** cho nhân viên. Khách đặt trên
website thì lịch và thông tin vào CRM ngay.

Bản này chỉ có **dữ liệu giả**. Không nhập thông tin khách thật: mã đăng nhập app khách hiện ngay trên màn hình, và dữ liệu
được làm mới mỗi đêm. Chạy thật thì dùng máy chủ thuê và `docker-compose.prod.yml`.

## 1. Chuẩn bị laptop (một lần)

1. Windows 10 hoặc 11 bản 64-bit, RAM từ 8 GB, trống khoảng 20 GB. Cắm sạc liên tục, nên dùng mạng dây.
2. Cài **Docker Desktop**: https://www.docker.com/products/docker-desktop (bản Windows AMD64 cho máy Intel/AMD). Giữ các lựa
   chọn mặc định, khởi động lại máy khi được hỏi. Miễn phí cho công ty dưới 250 người và doanh thu dưới 10 triệu USD/năm.
3. Mở Docker Desktop → Settings → General → bật **Start Docker Desktop when you sign in**.
4. Lấy mã nguồn về `C:\danama`, một trong hai cách:
   - Git (https://git-scm.com): `git clone https://github.com/tri01012002/Quan-ly-doanh-nghiep.git C:\danama`.
     Lấy bản mới về sau: `git pull` trong `C:\danama`, rồi chạy lại `demo.ps1`.
   - Hoặc giải nén `demo-crm-windows.zip` vào `C:\danama`.

## 2. Chọn kiểu link

| | Link tạm | Link cố định |
|---|---|---|
| Địa chỉ | `https://…trycloudflare.com` | `https://crm.tenmien.vn` |
| Cần | Không cần gì | Tên miền và tài khoản Cloudflare miễn phí |
| Hạn chế | Đổi mỗi lần laptop hoặc Docker khởi động lại, không có cam kết ổn định | Không |

Link cố định, làm trước khi cài:

1. Tạo tài khoản tại https://dash.cloudflare.com, bấm thêm tên miền, rồi đổi máy chủ tên miền (nameserver) ở nơi mua theo
   hướng dẫn của Cloudflare. Chờ đến khi Cloudflare báo Active.
2. Vào phần **Tunnels** (thuộc Zero Trust / Networks) → tạo tunnel loại **Cloudflared**, đặt tên `danama-demo`.
3. Ở bước cài đặt, chọn Docker và chép **chuỗi dài sau `--token`**. Không cần chạy lệnh đó. Giữ kín chuỗi này.
4. Thêm 2 **Public hostname**, Service đều chọn loại **HTTP**:
   - Website: để trống subdomain (hoặc `www`), chọn tên miền, địa chỉ **`crm:8001`**.
   - Website bản 2 (nếu muốn cho xem): subdomain `v2`, địa chỉ **`crm:8002`**, rồi ghi `WEB2_LINK=https://v2.tenmien.vn` vào `.env`.
   - CRM: subdomain `crm`, địa chỉ **`crm:8000`**.

Tên các mục trên trang Cloudflare có thể thay đổi đôi chút.

## 3. Cài và bật

Mở thư mục `C:\danama\deploy\demo`, gõ `powershell` vào thanh địa chỉ rồi Enter, chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\demo.ps1
```

Script hỏi mã tunnel (Enter nếu dùng link tạm) và hỏi có tắt chế độ ngủ khi cắm sạc không. Lần đầu mất khoảng 5–10 phút.
Xong, màn hình hiện **link website bản 1, link website bản 2, link CRM, tài khoản và mật khẩu**. Hai bản website dùng chung nội dung và cùng gửi lịch vào CRM, chỉ khác giao diện, để ban điều hành chọn. Website không cần đăng nhập. Mật khẩu được tạo riêng cho máy này, dùng chung cho mọi vai trò.

## 4. Kiểm tra trước khi gửi ban điều hành

1. Mở link CRM bằng điện thoại dùng 4G, đăng nhập `owner@spa.demo`.
   Mở link website, chọn Tẩy trắng răng, ngày mai, một giờ trống, gửi form. Trong CRM: **Lịch hẹn** có lịch mới (kênh Web),
   **Marketing → Form trên web** có thông tin khách.
2. Khởi động lại laptop, đăng nhập Windows, đợi 3 phút, mở lại link. Link tạm sẽ đổi: xem link mới bằng lệnh `link`.

## 5. Hằng ngày

| Việc | Lệnh |
|---|---|
| Xem link, mật khẩu, trạng thái | `powershell -ExecutionPolicy Bypass -File .\demo.ps1 link` |
| Tắt hẳn, ngắt link | `powershell -ExecutionPolicy Bypass -File .\demo.ps1 stop` |

- **3 giờ sáng** dữ liệu được làm mới theo ngày hôm đó, mọi thứ mọi người bấm thử sẽ mất, và mọi người phải đăng nhập lại.
  Muốn giữ lại: mở tệp `.env`, đổi `DEMO_RESET_NIGHTLY=false`, chạy lại `demo.ps1`. Ca làm và lịch hẹn vẫn
  được xếp thêm mỗi ngày nên dùng lâu được.
- **Dữ liệu tự chạy tiếp trong ngày**: khách tới, trả tiền, có hóa đơn, nhân viên chấm công, két được chốt. Muốn dữ liệu
  đứng yên: đổi `DEMO_LIVE=false` trong `.env`, chạy lại `demo.ps1`.
- Sau khi Windows cập nhật và khởi động lại, **phải đăng nhập Windows** thì Docker mới chạy. Vào Windows Update → Active hours
  để máy không tự khởi động lại trong giờ xem.
- Đổi mật khẩu: sửa `DEMO_PASSWORD` trong `.env`, chạy lại `demo.ps1`; mật khẩu mới có từ lần làm mới 3 giờ sáng.
- Không có lệnh xóa dữ liệu. Bản này chỉ chứa dữ liệu giả; khách thật nhập ở bản dùng thật (`deploy\noi-bo\HUONG_DAN.md`).
- Chuyển từ link tạm sang link cố định: chạy `demo.ps1 stop`, điền `TUNNEL_TOKEN`, `DEMO_LINK`, `WEB_LINK` trong `.env`, chạy lại `demo.ps1`.
- Tệp `.env` chứa khóa và mật khẩu: không gửi cho ai.

## 6. Khi có lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| "Docker Desktop chưa chạy" | Mở Docker Desktop, đợi báo Running, chạy lại |
| Docker báo thiếu WSL hoặc ảo hóa | Chạy `wsl --install` trong PowerShell quyền quản trị, khởi động lại; bật Virtualization trong BIOS |
| Link báo lỗi 502 hoặc 1033 | Đợi 2 phút (đang khởi động), rồi chạy lệnh `link`; vẫn lỗi thì chạy lại `demo.ps1` |
| Cổng 8000 đã dùng | Đổi `DEMO_PORT=8010` trong `.env`, chạy lại (website: `WEB_PORT`, bản 2: `WEB2_PORT`) |
| Đăng nhập báo khóa | Sai mật khẩu 5 lần: đợi 15 phút |
