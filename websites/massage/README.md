# Website Danama Spa & Massage

Giao diện lấy từ https://github.com/datcao-deli/Web_Massage (bản `0427597`, 29/12/2026), 6 ngôn ngữ, Next.js. Phần đặt lịch, tư vấn, giá và giờ trống nối vào CRM.

```
Khách ──> website (cổng 8017) ──> spa/massage_website.py (cổng 8004, không mở ra ngoài) ──> CRM
```

## Khách gửi gì, CRM nhận gì

| Khách làm | CRM |
|---|---|
| 1 khách, 1 dịch vụ, ngày đã có ca của kỹ thuật viên biết làm | Chỉ hiện giờ còn trống. Đặt xong là có lịch hẹn, giữ chỗ ngay |
| Nhóm, nhiều dịch vụ, dịch vụ chưa có trong bảng giá, ngày chưa xếp ca | Khách mới kèm đủ yêu cầu, lễ tân được báo để gọi lại. Website nói rõ là chưa giữ chỗ |
| Form tư vấn | Khách mới, ghi rõ muốn liên hệ qua Zalo, KakaoTalk… |
| Bấm "Hữu ích" ở bài viết | Đếm người thật, mỗi người một lần |

CRM tắt thì trang vẫn mở, form báo "chưa gửi được" kèm số điện thoại, không báo thành công giả.

## Giá và dịch vụ

36 lựa chọn trong `src/data/services.ts` ứng với mã `MS-...` trong bảng giá CRM (`spa/services/massage_menu.py`). Có trong CRM thì website hiện giá và thời lượng của CRM, chưa có thì hiện giá in sẵn. Thêm hoặc đổi lựa chọn thì sửa cả hai nơi, `tests/test_massage_site.py` sẽ báo nếu lệch.

`python scripts/massage_menu.py` xem dịch vụ nào chưa có, thêm `--add` để đưa vào bảng giá và tắt các dịch vụ của menu cũ. Dịch vụ đã có giữ nguyên.

## Chạy

- Hệ thống thật trong mạng nội bộ: `deploy/noi-bo/noi-bo.ps1` bật luôn website này ở cổng 8017.
- Riêng website: `docker build -t danama-massage websites/massage`, chạy với `DANAMA_BACKEND_URL`.
- Có tên miền: dựng với `--build-arg SITE_PUBLIC=1` để Google được đọc trang, và đổi `SITE_URL` trong `src/data/site-config.ts`.

## Phải thay trước khi mở ra Internet

- Lời khen của khách, bài báo, điểm Google 4,9 trong `src/data/home-content.ts` và `site-config.ts`: chỉ giữ cái có thật.
- Huy hiệu Bộ Công Thương, DMCA, Tripadvisor ở chân trang: chỉ giữ khi đã đăng ký.
- Các mục "(Demo)": WhatsApp, Line, Messenger, WeChat, KakaoTalk, mạng xã hội, mã QR.
- Giờ mở cửa in trên trang là 7:30–19:30, giờ đặt lịch theo CRM: hai nơi phải giống nhau.
