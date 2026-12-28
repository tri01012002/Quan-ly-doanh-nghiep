# Kiến trúc và vận hành

Dành cho người quản trị máy chủ. Lý do thiết kế và chi tiết từng phần nằm ở [README.md](../README.md) thư mục gốc.

## 1. Sơ đồ hạ tầng

```mermaid
flowchart LR
  staff["Nhân viên: trình duyệt"] -->|HTTPS 443| caddy
  guest["Khách: app, web chat, trang đăng ký"] -->|HTTPS 443| caddy
  clock["Máy chấm công"] -->|HTTP 80, chỉ /iclock| caddy
  subgraph server["Máy chủ (docker-compose.prod.yml)"]
    caddy["Caddy: HTTPS, giao diện web"] --> api["API (FastAPI)"]
    api --> pg[("PostgreSQL, mạng kín")]
    jobs["Tiến trình nền"] --> pg
    api --- files[("Tệp: hồ sơ, tài liệu, ghi âm")]
    jobs --- files
    backup["Sao lưu 02:00"] --> pg
    backup --- files
  end
  backup --> copy[("Bản sao độc lập, nơi khác")]
  api --> ext["Zalo, Messenger, tổng đài, SMS, AI, kế toán, T-VAN"]
  jobs --> ext
```

- Chỉ Caddy mở cổng ra Internet. PostgreSQL nằm trong mạng không có đường ra ngoài.
- **API** trả lời giao diện. **Tiến trình nền** (`python -m spa.jobs`) làm việc tự động: chia khách, tạo việc chăm sóc, cảnh báo quá hạn, nhắc lịch, báo cáo hằng ngày, đồng bộ kế toán, kiểm tra đăng nhập bất thường. Tiến trình này dừng thì phần tự động dừng theo, phần còn lại vẫn chạy.
- Các dịch vụ bên ngoài chỉ hoạt động khi đã có hợp đồng và khóa kết nối. Danh sách ở [BAO_MAT.md](BAO_MAT.md).

## 2. Công nghệ

| Phần | Dùng |
|---|---|
| Máy chủ | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Giao diện | React 19, Vite, Tailwind CSS |
| Cơ sở dữ liệu | PostgreSQL 16 (chạy thật), SQLite (phát triển) |
| Triển khai | Docker Compose, Caddy |

| Thư mục | Nội dung |
|---|---|
| `spa/models/` | Bảng dữ liệu |
| `spa/services/` | Nghiệp vụ và kiểm quyền |
| `spa/api/routes/` | Lệnh API |
| `spa/ai/`, `evals/` | Trợ lý chat và bộ đo chất lượng |
| `web/src/features/` | Từng màn hình |
| `alembic/versions/` | Thay đổi cấu trúc dữ liệu, theo thứ tự |
| `tests/` | Kiểm thử tự động |

## 3. Cài đặt lần đầu

1. Chuẩn bị máy chủ Linux có Docker, ổ đĩa mã hóa, tên miền trỏ về máy.
2. Chép `.env.example` thành `.env`, điền theo ghi chú trong tệp. Tạo khóa:

   ```bash
   python scripts/rotate_secrets.py --new-key   # DATA_ENCRYPTION_KEYS
   python scripts/backup.py --new-key           # BACKUP_ENCRYPTION_KEY
   ```
3. Cất ba khóa `SECRET_KEY`, `DATA_ENCRYPTION_KEYS`, `BACKUP_ENCRYPTION_KEY` vào trình quản lý mật khẩu của chủ spa, **tách khỏi bản sao lưu**. Mất `BACKUP_ENCRYPTION_KEY` thì không khôi phục được.
4. Chạy:

   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env up -d --build
   ```
5. Kiểm tra `https://<tên miền>/health` trả `ok`, rồi đăng nhập và bật hai lớp.

API từ chối khởi động nếu thiếu khóa, dùng SQLite, tắt hai lớp hoặc địa chỉ không phải https. Đọc log để biết thiếu gì.

### Website phòng khám (cùng máy chủ, tên miền riêng)

1. Ở nơi mua tên miền, tạo hai bản ghi `A` trỏ về địa chỉ IP máy chủ: `nhakhoadanama.vn` và `www.nhakhoadanama.vn`. Cổng 80 và 443 phải mở. Đợi tên miền nhận IP rồi mới làm bước sau.
2. Điền vào `.env`:

   ```
   WEBSITE_DOMAIN=nhakhoadanama.vn
   WEBSITE_DESIGN=v2          # để trống: dùng thiết kế 1
   ```
3. Chạy lại `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`. HTTPS được cấp và gia hạn tự động.
4. Trong CRM cần có đúng một chi nhánh đang mở tên **Danama**, có giờ mở cửa, ca làm và bảng giá. Dịch vụ nào có trong bảng giá thì khách tự chọn giờ được, còn lại khách gửi yêu cầu. Chi nhánh tên khác thì điền `WEBSITE_BRANCH_ID`.
5. Kiểm tra: mở website, đặt thử một lịch, thấy lịch trong CRM rồi hủy. Gửi link qua Zalo phải hiện ảnh xem trước.
6. Đăng ký tên miền ở Google Search Console, gửi `https://<tên miền>/sitemap.xml`.

Để trống `WEBSITE_DOMAIN` thì website không mở ra ngoài. Từ tên miền website không vào được CRM hay API của CRM.

Bản tiếng Anh của thiết kế 2 ở `https://<tên miền>/en`. Câu chữ nằm trong `websites/danama-v2/en.js`: vế trái là câu tiếng Việt trên trang, vế phải là tiếng Anh. Sửa câu tiếng Việt thì sửa cả vế trái, nếu không trang tiếng Anh hiện tiếng Việt ở chỗ đó.

Thêm ảnh, bác sĩ, feedback: sửa `websites/danama-v2/noi-dung.js`, chép ảnh vào `websites/danama-v2/photos`, rồi chạy lại lệnh ở bước 3. Website APEC làm giống vậy trong `websites/apec-v2` (`WEBSITE=apec`, `WEBSITE_DESIGN=v2`).

### Dùng CRM trên điện thoại

- Mở CRM trên máy tính bằng địa chỉ thật (không phải `localhost`), vào **Tài khoản**, quét mã QR bằng điện thoại. Mã chỉ chứa địa chỉ, ai mở cũng phải đăng nhập.
- Trên điện thoại, mục **Tài khoản** chỉ cách đưa biểu tượng "Danama QL" ra màn hình chính.
- Địa chỉ mạng nội bộ (`http://192.168...`) chỉ vào được khi cùng Wi-Fi và không có thông báo đẩy. Muốn dùng ngoài phòng khám và nhận thông báo thì cần tên miền có HTTPS (mục 3).
- Sửa giao diện trong `web/src` xong phải chạy `sh scripts/build_web.sh` để dựng lại `web/dist`.

## 4. Cập nhật phiên bản

1. Chạy một bản sao lưu và chờ dòng `Backup ok`.
2. Lấy mã mới, chạy lại lệnh `up -d --build`. API tự chạy `alembic upgrade head`.
3. Kiểm tra `/health`, đăng nhập, mở **Điều hành** và **Thu ngân**.
4. Có lỗi: quay về phiên bản mã trước **và** khôi phục bản sao lưu ở bước 1. Không chạy `alembic downgrade` trên dữ liệu thật.

## 5. Chính sách sao lưu

| Mục | Quy định |
|---|---|
| Nội dung | Cơ sở dữ liệu; tài liệu và tệp chat (`DRIVE_DIR`); phim, ảnh, cam kết trong hồ sơ điều trị (`RECORD_FILES_DIR`) |
| Không sao lưu | Ghi âm cuộc gọi: có hạn lưu riêng, bản sao sẽ tồn tại quá hạn đó. Tải lại được từ tổng đài trong thời hạn của nhà cung cấp |
| Lịch | Hằng ngày 02:00 |
| Mã hóa | Mọi tệp sao lưu được mã hóa bằng `BACKUP_ENCRYPTION_KEY` |
| Lưu giữ | 30 ngày với cơ sở dữ liệu (`BACKUP_KEEP_DAYS`); tệp đính kèm giữ lâu dài |
| Bản độc lập | `BACKUP_COPY_DIR`: ổ khác hoặc thư mục đám mây của tài khoản khác. **Phải đặt**, để trống là chỉ có một bản |
| Kiểm tra toàn vẹn | Mã SHA-256 từng bản, `integrity_check`, khóa ngoại, phiên bản và số dòng từng bảng |
| Thử khôi phục | Mỗi tháng một lần, ghi vào biên bản ở [BIEU_MAU.md](BIEU_MAU.md) |
| RPO (mất tối đa bao nhiêu dữ liệu) | **Đề xuất 24 giờ**, chờ Bên A duyệt |
| RTO (chạy lại trong bao lâu) | **Đề xuất 4 giờ**, chờ Bên A duyệt và diễn tập trên máy chủ thật |

Muốn RPO ngắn hơn: chạy `scripts/backup.py` nhiều lần trong ngày, hoặc bật lưu WAL liên tục của PostgreSQL.

### Khôi phục

```bash
python scripts/restore_check.py                                   # kiểm tra bản mới nhất, không đụng dữ liệu thật
python scripts/backup.py --restore-drive storage/drive_moi        # tài liệu, tệp chat
python scripts/backup.py --restore-records storage/record_files_moi   # phim, ảnh, cam kết
```

- PostgreSQL: `restore_check.py` khôi phục vào cơ sở dữ liệu nháp `RESTORE_CHECK_DATABASE_URL`. Khi có sự cố thật, khôi phục vào một cơ sở dữ liệu trống như vậy, kiểm tra, rồi trỏ `DATABASE_URL` sang đó.
- SQLite: `python scripts/restore_check.py <tệp> --restore-to storage/khoi-phuc.db`.
- Trỏ `DRIVE_DIR`, `RECORD_FILES_DIR` sang thư mục vừa khôi phục rồi khởi động lại.

## 6. Theo dõi và bảo trì

| Khi nào | Việc |
|---|---|
| Hằng ngày | Xem log sao lưu có `Backup ok`; xem **Kế toán** có mục chờ đồng bộ bị lỗi |
| Hằng tuần | Dung lượng ổ đĩa; **Cấu hình → Truy cập dữ liệu** còn cảnh báo chưa xử lý |
| Hằng tháng | Thử khôi phục; cập nhật bảo mật hệ điều hành; `pip-audit` và `npm audit` |
| Hằng quý | Rà tài khoản và quyền (xem [BAO_MAT.md](BAO_MAT.md)); xem lại sổ rủi ro |
| Hằng năm | Diễn tập dựng lại máy chủ từ bản sao lưu, đo RTO thật |

Xem log: `docker compose -f docker-compose.prod.yml logs --tail 200 api jobs backup`. Log tự che số điện thoại và token.

Ghi truy cập giữ 365 ngày (`ACCESS_LOG_DAYS`), lịch sử đăng nhập 180 ngày (`LOGIN_ATTEMPT_RETENTION_DAYS`).

## 7. Kiểm tra trước khi giao bản mới

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python scripts/make_reference_docs.py --check
cd web; npm run build
```
