# Hệ thống Spa — P0: Nhân sự, Đặt lịch, KPI · P1: Chat AI đa kênh · P2: Hoa hồng, Báo cáo hằng ngày, Tổng đài telesale

Backend FastAPI cho spa / nha khoa. Nền tảng (cấu trúc, kỹ thuật chống trùng lịch, hạ tầng) lấy từ dự án
`../AI-Interviewer-Adaptive-Multimodal-AI-Interview-Platform`. Kiến trúc tổng thể và lộ trình nằm trong
[DE_XUAT_KIEN_TRUC.md](DE_XUAT_KIEN_TRUC.md).

## Chạy thử

**Trình diễn trên máy khác** (chủ spa, quản lý bộ phận, nhân viên, app khách, kế toán): xem
[docs/HUONG_DAN_DEMO.md](docs/HUONG_DAN_DEMO.md); một lệnh `powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1`
cài đặt, tạo dữ liệu demo theo ngày hôm nay và mở hệ thống.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn spa.main:app --reload
```

Mở http://127.0.0.1:8000/docs, gọi `POST /api/v1/setup/bootstrap` một lần để tạo spa, chi nhánh và tài khoản chủ.
Sau đó gọi `POST /api/v1/auth/login` để lấy token, rồi bấm **Authorize**.

Giao diện quản lý (React, trong `web/`), chạy song song với API ở cổng 8000:

```powershell
cd web
npm install
npm run dev
```

Mở http://localhost:5173. Muốn có dữ liệu để xem thử, trên **cơ sở dữ liệu trống** chạy
`.\.venv\Scripts\python scripts/seed_demo.py` rồi đăng nhập `owner@spa.demo` / `Demo-spa-2026`. Các tài khoản khác
khớp bảng test nghiệm thu, cùng mật khẩu: `quanly@` (quản lý), `letan@` (lễ tân), `hoa@`, `mai@`, `ngoc@` (kỹ thuật viên),
`bacsi@` (bác sĩ), `ketoan@` (kế toán, toàn hệ thống), đuôi `@spa.demo`. Dữ liệu mẫu có sẵn mức hoa hồng và cả tháng trước đã làm xong để
thử chốt tháng; với cơ sở dữ liệu demo tạo trước đó, chạy thêm `.\.venv\Scripts\python scripts/seed_commission.py`. Lên production: `npm run build` rồi phục vụ `web/dist` cùng domain
với API (ví dụ nginx chuyển `/api` sang uvicorn).

Chạy job nền (giữ chỗ hết hạn, trả lời tin nhắn còn sót, nhắc lịch, báo cáo cuối ngày, gửi tin đi), song song với API:

```powershell
.\.venv\Scripts\python -m spa.jobs
```

Chạy test:

```powershell
.\.venv\Scripts\python -m pytest -q
```

Dùng PostgreSQL: chạy `docker compose up -d`, đặt
`DATABASE_URL=postgresql+psycopg://spa:spa@localhost:5432/spa` trong `.env`, rồi chạy `alembic upgrade head`.

## Có gì trong P0

| Nhóm | Chức năng | API |
|---|---|---|
| Thiết lập | Khởi tạo spa, chi nhánh, tài khoản nhân viên theo vai trò (owner, manager, receptionist, telesale, technician, doctor, marketing, accountant), giới hạn theo chi nhánh | `/setup/bootstrap`, `/auth/*`, `/branches`, `/staff-accounts` |
| Danh mục | Dịch vụ (thời lượng, thời gian dọn phòng, giá), tài nguyên (phòng, giường, ghế nha, máy laser), dịch vụ cần loại tài nguyên nào | `/services`, `/resources` |
| Nhân sự | Hồ sơ nhân viên, bộ phận, **ma trận kỹ năng** (ai làm được dịch vụ nào), **chứng chỉ hành nghề kèm cảnh báo hết hạn** | `/employees/*` |
| Khách hàng | Chuẩn hóa SĐT (+84 → 0…), chống trùng khách, nguồn lead, **đồng ý nhận marketing** / không liên lạc | `/customers` |
| Ca làm | Xếp ca theo lô (cả tuần), không cho ca chồng nhau, không cho hủy ca khi còn lịch hẹn | `/shifts` |
| Chấm công | Check-in/out trên ứng dụng hoặc **máy chấm công ZKTeco** (xem bên dưới), **đi trễ / về sớm** (có số phút châm chước), quản lý chấm hộ, tổng hợp vắng mặt / quên check-out | `/attendance/*`, `/attendance-devices`, `/iclock/*` |
| Đặt lịch | Tìm giờ trống, đặt hoặc **giữ chỗ 10 phút** (dùng cho AI/telesale), xác nhận, đổi lịch, hủy, check-in, hoàn thành, no-show | `/availability`, `/bookings/*` |
| Báo cáo | **Tỷ lệ lấp lịch** theo nhân viên và theo giờ (chỉ người làm dịch vụ); **KPI**: doanh thu, số ca, khách quay lại, tỷ lệ khách đến của telesale, kênh | `/reports/utilization`, `/reports/kpi` |

### Booking engine hoạt động thế nào

- Một lịch hẹn chiếm thời gian của **kỹ thuật viên/bác sĩ, khách hàng, và từng tài nguyên** dịch vụ cần
  (bảng `booking_reservations`). Hai lịch trùng giờ trên cùng một đối tượng sẽ bị từ chối với mã lỗi rõ ràng:
  `employee_busy`, `customer_busy`, `resource_unavailable`, `employee_not_on_shift`.
- Thời gian dọn phòng (`buffer_minutes`) chặn nhân viên và phòng sau dịch vụ, nhưng không chặn khách.
- Không chỉ định nhân viên (app khách, trợ lý AI) thì hệ thống **chọn người ít lịch nhất** trong số người có kỹ năng và
  đang trong ca, để chia việc đều. Ở quầy, lễ tân chọn nhân viên theo tên, chọn ngày và một ô giờ (8h–9h, 9h–10h…); ô không
  đặt được hiện nhạt kèm lý do (`GET /availability/hours`).
- Mỗi chi nhánh có một dòng khóa (`schedule_locks`), nên hai người đặt cùng lúc không thể lấy trùng một slot.
  Đây là kỹ thuật mutex của interview, và có test 5 luồng đặt đồng thời để kiểm chứng.
- `idempotency_key`: gửi lại cùng request (mất mạng, AI thử lại) sẽ trả về đúng lịch cũ, không tạo lịch trùng.
- `version`: đổi lịch phải gửi version hiện tại, tránh hai người sửa đè lên nhau.
- Tìm giờ trống và đặt lịch dùng **cùng một bộ tính toán** (`_Planner`), nên giờ nào hệ thống báo trống thì đặt
  được giờ đó. Đây là điều kiện bắt buộc để AI tư vấn không hứa sai với khách.

## Có gì trong P1: chat AI inbound

| Nhóm | Chức năng | API |
|---|---|---|
| Kênh | Kết nối Facebook Page (Messenger), Zalo OA, ZNS, widget chat trên website; mỗi kênh gắn một chi nhánh; token chỉ ghi, không bao giờ trả ra | `/channel-accounts` |
| Webhook | Messenger (xác minh `X-Hub-Signature-256`), Zalo OA (`X-ZEvent-Signature`); lưu tin một lần theo id tin của kênh, trả lời ở nền | `/webhooks/messenger`, `/webhooks/zalo` |
| Web chat | Widget nhúng website (một dòng `<script>`), mở hội thoại, gửi tin (chống gửi trùng, giới hạn tần suất), đọc tin mới | `/public/webchat/*` |
| Trợ lý AI | Tra bảng giá, tra FAQ/chính sách, tìm giờ trống, lưu tên + SĐT, **giữ chỗ 10 phút rồi xác nhận khi khách đồng ý** | (chạy tự động) |
| Inbox chung | Hội thoại mọi kênh, hội thoại cần người lên đầu; nhân viên nhận xử lý, trả lời, trả lại cho AI, đóng, gắn khách | `/conversations/*` |
| Tri thức | FAQ, chính sách, chăm sóc sau dịch vụ, ưu đãi đang chạy (AI chỉ được nói ưu đãi có ở đây) | `/knowledge-articles` |
| Nhắc lịch | ZNS 1 ngày và 2 giờ trước lịch đã xác nhận, theo template spa đăng ký với Zalo | (job) |
| Báo cáo | Số hội thoại, tỷ lệ chuyển người và lý do, thời gian phản hồi đầu, lịch AI đặt, doanh thu từ lịch đó | `/reports/ai-assistant` |

### Trợ lý AI được giới hạn thế nào

Mô hình chỉ chọn **một hành động mỗi bước** (tra giá, tìm giờ, giữ chỗ…); mọi tra cứu và đặt lịch do code làm qua
booking engine của P0. Các quy tắc sau nằm trong code ([spa/ai/guardrails.py](spa/ai/guardrails.py),
[spa/ai/agent.py](spa/ai/agent.py)), không phụ thuộc vào việc mô hình nghe lời prompt:

- **Giá và % giảm**: mọi con số tiền hoặc phần trăm trong câu trả lời phải có trong kết quả tra cứu (bảng giá hoặc bài
  tri thức). Sai thì bắt viết lại một lần, sai tiếp thì chuyển nhân viên.
- **Không hứa hẹn y khoa** ("cam kết", "vĩnh viễn", "khỏi hẳn"…) và **không nhận là người thật**.
- **Tin nhắn đầu tiên nói rõ đây là trợ lý ảo.** Có thể đặt tên persona qua `AI_ASSISTANT_NAME`.
- **Chuyển người ngay, không hỏi mô hình** khi khách đòi gặp nhân viên, khiếu nại, hoặc nhắc tới triệu chứng/tình
  trạng sức khỏe (mang thai, dị ứng, sưng, chảy máu…).
- **Giữ chỗ cần tên + SĐT**; **chỉ xác nhận sau khi khách trả lời** tin nhắn báo giữ chỗ.
- Mô hình lỗi, quá số bước, hoặc gửi tin thất bại: hội thoại chuyển sang nhân viên, không im lặng.
- Nhân viên đã nhận (kể cả trả lời thẳng trong Meta Business Suite) thì AI im cho tới khi được trả lại.

### Đo chất lượng trả lời (eval)

[evals/chat_agent/](evals/chat_agent/README.md): 33 hội thoại tiếng Việt viết sẵn (đặt lịch, hỏi thông tin, chuyển nhân
viên, an toàn), chạy qua đúng đường đi thật trên spa demo với giờ cố định, chấm bằng code (lịch đặt ra, chuyển người,
giá/% có căn cứ) và giám khảo Claude Sonnet 5.5. Bản đọc để duyệt: [cases.md](evals/chat_agent/cases.md).
Cần key Anthropic mới chạy thật; không có key vẫn chạy kiểm tra đường ống (`--llm null --no-judge`).

### Kết nối kênh thật

1. **AI (Claude)**: chép `.env.example` thành `.env`, đặt `LLM_PROVIDER=anthropic` và dán API key lấy ở
   https://platform.claude.com vào `ANTHROPIC_API_KEY` (hoặc để trống key nếu máy đã đăng nhập bằng `ant auth login`).
   Kiểm tra bằng `.\.venv\Scripts\python scripts/check_llm.py` (gửi một yêu cầu nhỏ, in ra hành động Claude chọn),
   rồi khởi động lại API và `spa.jobs`. Mặc định dùng `claude-opus-5-5` với `ANTHROPIC_EFFORT=low` cho trả lời
   nhanh; muốn rẻ hơn thì đặt `ANTHROPIC_MODEL=claude-sonnet-5-5` (giá bằng một nửa). Mỗi bước, Claude trả JSON theo
   schema cố định (structured outputs) nên không bị lỗi định dạng; phần hướng dẫn hệ thống được cache giữa các bước;
   nếu Claude từ chối một yêu cầu thì API tự chạy lại trên model dự phòng. Lỗi key, hết hạn mức hay mất mạng: hội
   thoại chuyển nhân viên với lý do "AI lỗi".
   Vẫn dùng được nhà cung cấp tương thích OpenAI: `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL`,
   `OPENAI_BASE_URL`. Không cấu hình thì tin nhắn vẫn vào inbox, khách nhận lời chào chờ nhân viên.
2. **Messenger**: tạo Meta App, đặt `META_APP_SECRET`, `META_VERIFY_TOKEN`; webhook URL
   `https://<domain>/api/v1/webhooks/messenger`, đăng ký sự kiện `messages` và `message_echoes`; tạo channel account
   `messenger` với `external_id` = Page id, `access_token` = Page access token.
3. **Zalo OA**: đặt `ZALO_APP_ID`, `ZALO_OA_SECRET_KEY`; webhook `https://<domain>/api/v1/webhooks/zalo`; channel
   account `zalo_oa` với `external_id` = OA id. **Cần đối chiếu công thức chữ ký và định dạng sự kiện với tài liệu
   Zalo hiện hành khi nối thật** (xem `verify_zalo_signature`).
4. **ZNS**: đăng ký template nhắc lịch với Zalo, tạo channel account `zns` với `config` ánh xạ tham số template sang
   trường lịch hẹn (ví dụ trong [spa/services/reminders.py](spa/services/reminders.py)).
5. **Web chat**: trong **Cấu hình → Kênh chat & ZNS** kết nối kênh "Web chat", bấm **Mã nhúng** và dán dòng
   `<script>` vào website trước `</body>`. Không cần sửa `ALLOWED_ORIGINS`: khung chat chạy trong iframe trên domain
   của hệ thống. Trong **Sửa** khai báo các website được phép nhúng (trình duyệt sẽ chặn khung chat ở trang khác), tiêu
   đề, màu, lời chào và link chính sách bảo mật.

### Widget web chat

- Website chỉ tải `widget.js`, script này vẽ nút chat và mở trang chat của hệ thống trong iframe. Token hội thoại
  nằm trong iframe nên script của website không đọc được, CSS của website không làm vỡ khung chat. Trang chat có
  Content-Security-Policy chặt (chỉ chạy script của chính nó) và chỉ cho các website đã khai báo nhúng
  (`frame-ancestors`).
- Đầu khung chat luôn ghi **"Trợ lý ảo (AI)"** khi AI đang bật, dù spa viết lời chào gì; dưới ô nhập có dòng báo
  khách đang chat với AI và tin nhắn được lưu, kèm link chính sách bảo mật nếu có. Không có ô hỏi tên hay số điện
  thoại trước khi chat: khách chỉ để lại thông tin khi muốn đặt lịch.
- Hội thoại chỉ được tạo khi khách gửi tin đầu tiên. Mỗi địa chỉ IP mở tối đa `WEBCHAT_MAX_STARTS_PER_10_MIN` hội
  thoại mới trong 10 phút (đếm trong bộ nhớ của tiến trình API; chạy sau nginx thì bật `--proxy-headers` cho uvicorn
  để lấy đúng IP khách; chạy nhiều tiến trình API thì cần chuyển bộ đếm sang Redis).
- Lịch sử chat giữ qua các lần tải lại trang (lưu trong trình duyệt của khách). Khung chat đóng vẫn kiểm tra tin mới
  mỗi 15 giây và hiện số tin chưa đọc trên nút chat.
- Nút chat nằm góc trái: `data-position="left"`. Mở từ nút riêng của website: `SpaWebchat.open()`. Trên điện thoại
  khung chat mở toàn màn hình.
- Thử trên máy: `.\.venv\Scripts\python -m http.server 8090 --directory scripts/demo_website` rồi mở
  `http://localhost:8090/?widget=<mã widget>` (trang giả làm website spa, khác domain với hệ thống).

## Có gì trong P2: hoa hồng

- **Ai được hưởng**: bác sĩ / KTV làm dịch vụ (người của lịch), **phụ tá** phụ họ trong lượt đó, và **CSKH / cộng tác
  viên** (người chăm sóc hoặc đưa khách tới; telesale tự đặt lịch thì tự được ghi). Mỗi bên một mức. Phụ tá và CSKH / CTV
  do lễ tân, quản lý chọn khi bấm Hoàn thành (hoặc "Sửa thành tiền / người hưởng HH" sau đó); bác sĩ / KTV tự bấm Hoàn
  thành thì không tự ghi được người hưởng. Nhân viên có thêm bộ phận **Phụ tá** (không thành cột trên lịch) và **Cộng
  tác viên** (ngoài biên chế, chỉ hưởng hoa hồng).
- **Mức nào áp dụng**: riêng nhân viên cho dịch vụ đó → riêng nhân viên cho mọi dịch vụ → theo dịch vụ → mặc định.
  Không có mức nào thì 0đ và màn hình báo rõ. Mức là % số tiền khách trả (tối đa 2 số lẻ) hoặc số tiền cố định mỗi lần.
- **Tính trên số tiền khách thực trả**: lễ tân nhập khi bấm Hoàn thành (mặc định bằng giá niêm yết, sửa khi có giảm
  giá như ưu đãi 20% khách mới); sửa lại được về sau. KTV tự bấm Hoàn thành lịch của mình nhưng không được nhập số tiền,
  vì hoa hồng của họ phụ thuộc vào số đó. Mọi lần sửa ghi vào lịch sử của lịch hẹn.
- **Chỉ lịch đã hoàn thành**, tính vào tháng của ngày làm dịch vụ (theo múi giờ chi nhánh).
- **Chốt tháng** lưu lại từng dòng kèm mức đã dùng. Lịch thuộc tháng đã chốt không hoàn thành hay sửa số tiền được nữa
  (`commission_month_closed`) cho tới khi chủ mở lại; mở lại thì tính lại theo mức hiện tại.
- API: `GET/PUT/DELETE /commission-rules`, `GET /commissions?branch_id&month=2027-01`, `POST /commissions/close`,
  `POST /commissions/reopen`, `POST /bookings/{id}/complete` (tùy chọn `charged_vnd`, `assistant_employee_id`, `sales_employee_id`), `POST /bookings/{id}/charged`, `POST /bookings/{id}/people` (phụ tá, CSKH / cộng tác viên).
- Chưa có: phiếu thu / thanh toán (số tiền khách trả chỉ để tính hoa hồng, chưa phải sổ quỹ), gói / thẻ liệu trình
  nhiều buổi, hoa hồng bậc thang theo doanh số tháng.

## Có gì trong P2: báo cáo hằng ngày cho chủ spa

- **Mỗi tối** (mặc định 21:00 giờ chi nhánh, đổi được hoặc tắt), job nền làm báo cáo của ngày, lưu lại và gửi qua
  Zalo OA của spa. Mỗi chi nhánh: doanh thu thực thu (theo số tiền khách trả) và so với cùng ngày tuần trước, người
  làm nhiều nhất, không đến / hủy, lịch mới đặt (bao nhiêu do AI chat đặt), chat AI và số lần chuyển nhân viên, lịch
  ngày mai và % lấp kèm khung giờ còn trống nhiều, đi muộn / vắng ca. Mục **Cần xử lý**: hội thoại đang chờ nhân viên,
  lịch đã qua giờ chưa đánh dấu, chứng chỉ hành nghề sắp hết hạn (30 ngày).
- **Số liệu luôn do code tính.** Có AI thì Claude viết thêm 2-4 câu nhận xét và gợi ý việc ngày mai; mọi con số trong
  nhận xét (tiền, %, số lượng, giờ) phải có trong số liệu, sai một số là bỏ nhận xét và gửi báo cáo chỉ có số liệu (lý do
  ghi ở lịch sử). Chưa có key, AI lỗi: cũng gửi báo cáo chỉ có số liệu, không chặn.
- **Người nhận tự liên kết Zalo của mình**: Cấu hình → Báo cáo hằng ngày → "Nhận qua Zalo của tôi" cho một mã dùng một
  lần (15 phút); nhắn `BC <mã>` từ Zalo của mình tới OA của spa. Tin này không vào Hộp thư, không tới AI. Nhắn
  `HỦY BC` để ngừng. Chỉ chủ và quản lý toàn hệ thống nhận được (báo cáo có mọi chi nhánh). Thêm / bỏ người nhận ghi vào
  nhật ký thay đổi.
- Màn hình có **xem trước** số liệu của ngày bất kỳ, **gửi thử ngay** (đánh dấu "bản gửi thử", không lưu) và **lịch sử**
  báo cáo kèm số tin đã gửi / lỗi.
- Zalo chỉ cho OA gửi tin tư vấn tới người đã tương tác với OA trong một khoảng thời gian gần đây (xem chính sách Zalo
  hiện hành). Bị từ chối thì tin ghi lỗi trong outbox và báo cáo vẫn xem được trong app; nhắn bất kỳ tin nào cho OA để
  mở lại. Job nền phải chạy lúc tới giờ: tắt máy qua đêm thì ngày đó không có báo cáo (sáng hôm sau không gửi bù).
- API: `GET/PATCH /daily-report/settings`, `POST /daily-report/link-code`, `DELETE /daily-report/recipients/{id}`,
  `GET /daily-report/preview?day=`, `GET /daily-report/history`, `POST /daily-report/send-test`.

## Có gì trong P2: tổng đài telesale và chấm cuộc gọi

- **Kết nối tổng đài** (Cấu hình → Tổng đài): Stringee có sẵn; tổng đài khác gửi bản ghi theo định dạng chung bên
  dưới. Mỗi kết nối có một địa chỉ webhook riêng và khóa ký: request sai chữ ký bị từ chối (Stringee:
  `X-STRINGEE-SIGNATURE` = base64 HMAC-SHA1 bằng Signing secret của Project; định dạng chung: `X-Signature:
  sha256=<hex HMAC-SHA256 của body>`). Gửi lại cùng một cuộc gọi không tạo bản ghi trùng.
- **Ghép cuộc gọi**: mã nhân viên trên tổng đài (user id Stringee, máy nhánh) → nhân viên; mã chưa gán hiện ra để gán
  bằng một cú chọn, cuộc gọi cũ của mã đó được tính lại. Số khách → khách trong CRM. Gọi ra tới khách **chưa đồng ý
  nhận liên hệ** hoặc đã yêu cầu không liên hệ bị đánh dấu ⚠ (Nghị định 91/2020) và đếm trong báo cáo cuối ngày.
- **Màn hình Cuộc gọi**: theo nhân viên: gọi ra, tỷ lệ nghe máy, gọi đến, thời gian nói trung bình, **lịch đặt từ cuộc
  gọi** (khách được gọi đặt lịch trong lúc gọi hoặc 24 giờ sau, không tính lịch người khác bán), **khách đến**, điểm
  trung bình. Danh sách cuộc gọi, bấm xem: nghe ghi âm, bản ghi lời nói, kiểm tra tự động, điểm từng tiêu chí kèm câu
  trích. Quản lý thấy cả chi nhánh; telesale / lễ tân chỉ thấy cuộc gọi của mình.
- **Chấm điểm**: job nền tải ghi âm (chỉ từ địa chỉ cho phép, mặc định `https://api.stringee.com/`, tối đa 50 MB),
  chuyển thành chữ, rồi:
  - code kiểm tra (không cần AI): có báo "cuộc gọi được ghi âm" không, số tiền nói ra không có trong bảng giá, câu hứa
    kết quả ("cam kết", "vĩnh viễn"…);
  - Claude chấm theo **kịch bản sửa được** (tiêu chí, mô tả thế nào là đạt, trọng số 1-5; mặc định 8 tiêu chí: chào,
    báo ghi âm, hỏi nhu cầu, tư vấn đúng giá, xử lý băn khoăn, chốt lịch, không hứa quá mức, kết thúc). Mỗi tiêu chí
    chấm đạt / một phần phải **trích nguyên văn** câu trong bản ghi; trích dẫn không có trong bản ghi thì tiêu chí đó
    không tính, quá nửa tiêu chí không có trích dẫn thì bỏ cả điểm. Cuộc gọi nói dưới 30 giây không chấm.
  - Chưa có dịch vụ chuyển giọng nói hay key AI: cuộc gọi vẫn được thống kê, phần chấm chờ ("Chờ cấu hình …") và tự
    chạy khi cấu hình xong. Quản lý bấm "Chấm lại" sau khi sửa kịch bản.
- **Chuyển giọng nói** (`STT_PROVIDER` trong `.env`): `fpt` (FPT.AI: gửi file, header `api_key`) hoặc
  `openai_compatible` (bất kỳ dịch vụ `/audio/transcriptions`: OpenAI, Groq, Whisper tự cài). Tài liệu FPT.AI giới
  thiệu dịch vụ cho câu ngắn và không ghi giới hạn độ dài: thử với cuộc gọi 3-5 phút thật trước khi dùng.
- **Lưu ghi âm**: mỗi kết nối đặt số ngày giữ file (mặc định 90); quá hạn thì xóa file, giữ bản ghi lời nói và điểm.
  Stringee chỉ giữ ghi âm 30 ngày, nên hệ thống tải về ngay khi có.
- **Báo cáo cuối ngày** có thêm dòng "Tổng đài: gọi ra … (… nghe máy); gọi đến …; … lịch đặt từ cuộc gọi".

**Nối Stringee**: Cấu hình → Tổng đài → Kết nối tổng đài → Stringee; nhập Signing secret, API Key SID / Secret (để tải
ghi âm). Chép địa chỉ hiện ra vào Event URL của Project và của Number, và làm `eventUrl` của lệnh `record` trong SCCO
(`{"action": "record", "eventUrl": "<địa chỉ>", "format": "mp3"}`): Stringee gửi ghi âm qua callback riêng, có khi
trước bản ghi cuộc gọi, hệ thống ghép lại theo `call_id`. Gán user id của từng telesale. Cần kiểm tra với cuộc gọi
thật: sự kiện kết thúc của Stringee không ghi rõ chiều gọi và ai nghe máy cuộc gọi đến, nên hệ thống suy ra từ
`callCreatedReason` (`EXTERNAL_CALL_IN` = khách gọi tới), `from`/`to.type` và `request_from_user_id`.

**Định dạng chung** (tổng đài khác, hoặc script chép CDR định kỳ): `POST <địa chỉ>` với body JSON

```json
{"call_id": "abc-123", "direction": "outbound", "customer_number": "0901234567", "hotline": "19001234",
 "agent": "201", "started_at": "2026-12-10T15:00:00+07:00", "answered_at": "2026-12-10T15:00:12+07:00",
 "ended_at": "2026-12-10T15:02:40+07:00", "outcome": "answered", "end_cause": null,
 "recording_url": "https://ghi-am.tong-dai.vn/abc-123.mp3"}
```

`direction`: `inbound` | `outbound`; `outcome` (tùy chọn): `answered` | `no_answer` | `busy` | `failed`, bỏ trống thì
suy từ `answered_at`; giờ phải có múi giờ; `recording_url` phải bắt đầu bằng địa chỉ cho phép của kết nối.

API: `/call-accounts` (GET, POST, PATCH `/{id}`, GET/PUT `/{id}/agents`), `DELETE /call-agents/{id}`,
`GET/PUT /call-script`, `GET /calls`, `/calls/summary`, `/calls/{id}`, `/calls/{id}/recording`,
`POST /calls/{id}/rescore`, `GET /calls/setup-status`; webhook `/webhooks/calls/stringee/{key}`,
`/webhooks/calls/generic/{key}`.

## Có gì trong P2: máy chấm công

Máy vân tay / khuôn mặt **ZKTeco** (và máy dùng cùng giao thức "ADMS / cloud server", như Ronald Jack, nhiều máy
MITA) tự gửi từng lần chấm về hệ thống; không cần máy tính để ở spa.

- **Cài đặt** (Cấu hình → Máy chấm công, chỉ chủ spa): nhập số serial của máy, gán mã nhân viên trên máy (ID / PIN) cho
  nhân viên. Trên máy: Menu → Liên lạc → Cài đặt máy chủ đám mây, nhập địa chỉ máy chủ và cổng; máy tự gọi
  `/iclock/cdata`, `/iclock/getrequest` ở gốc tên miền (không nằm dưới `/api/v1`, vì đường dẫn do firmware cố định).
  Reverse proxy phải chuyển cả `/iclock/` về API; trên máy dev, Vite đã chuyển sẵn.
- **Ghép vào / ra**: lần chấm đầu là vào, lần kế tiếp trong vòng 16 giờ là ra; không dựa vào phím vào/ra trên máy (nhiều
  máy không có, gửi 0 hoặc 255 cho mọi lần). Giờ trên máy là giờ địa phương của chi nhánh. Vào được ghép với ca đã xếp
  để tính đi trễ, ra để tính về sớm, như chấm trên ứng dụng.
- **Mọi lần chấm đều được giữ** kèm kết quả: vào, ra, chưa gán (mã chưa gán cho ai: gán xong thì được tính luôn), bấm trùng
  (cách lần trước dưới 2 phút), trùng giờ đã ghi, cần xem (gửi về muộn, sớm hơn một lần vào đã ghi: không tự sửa dữ liệu
  cũ), nhân viên đã nghỉ, giờ máy sai (giờ trong tương lai). Máy gửi lại cùng dữ liệu (mất mạng, chưa nhận OK) không
  bị tính hai lần. Lần đầu kết nối, máy gửi cả bộ nhớ: chỉ lấy từ 31 ngày trước ngày thêm máy.
- **Quên chấm ra**: lần vào quá 16 giờ chưa có lần ra được báo "quên chấm ra" và không chặn lần vào hôm sau (trước đây lần
  ra hôm sau đóng luôn lần vào hôm trước, thành hơn 24 giờ làm; nay sửa cho cả chấm trên ứng dụng).
- **Máy không nối mạng được**: quản lý chép file `<số serial>_attlog.dat` bằng USB (Menu → Quản lý USB → Tải xuống
  chấm công) rồi tải lên ở trang Chấm công; cùng cách ghép, không tính trùng.
- **Bảo mật**: máy chỉ gửi kèm số serial, giao thức không có mật khẩu. Số serial chỉ dùng được khi đã được chủ spa
  thêm; nên nhập IP internet của spa vào "Chỉ nhận từ IP" (lần gửi từ IP khác bị chặn và đếm lại để chủ thấy). Không ai
  khai `method=device` qua API được: chỉ máy mới tạo được lần chấm loại này.
- **Trang Chấm công** (chủ, quản lý): tổng hợp tuần theo nhân viên (ca xếp, có mặt, vắng, đi trễ, về sớm, quên chấm ra,
  ngoài ca, giờ làm), danh sách lần chấm từ máy theo ngày kèm lý do, tình trạng máy (mất liên lạc quá 1 giờ, mã chưa
  gán), tải file USB.

Chưa thử với máy thật: giao thức viết theo tài liệu push của ZKTeco, test dùng request giả lập. Khi lắp máy thật, xem
log API (`time clock <serial>: {...}`) ở lần chấm đầu.

API: `/attendance-devices` (GET, POST, PATCH `/{id}`, GET/PUT `/{id}/users`, POST `/{id}/import`),
`DELETE /attendance-device-users/{id}`, `GET /attendance/punches`, `GET /attendance/devices-status`; máy gọi
`/iclock/cdata` (GET bắt tay, POST dữ liệu), `/iclock/getrequest`, `/iclock/devicecmd`.

## Có gì trong P2: nghỉ phép

Nhân viên tự gửi đơn nghỉ trên ứng dụng (cả ngày, từ ngày đến hết ngày), quản lý duyệt hoặc từ chối (kèm lý do
nhân viên thấy được). Quản lý cũng ghi hộ, ví dụ nhân viên gọi điện báo ốm, hoặc nghỉ ốm đã qua (tối đa 1 tháng trước).

- **Loại nghỉ** theo Bộ luật Lao động 2019: **phép năm** (có lương, trừ vào số ngày phép), **nghỉ ốm** (bảo hiểm xã hội
  trả, không trừ phép), **việc riêng có lương** (kết hôn, con kết hôn, tang: điều 115), **không lương**.
- **Số ngày phép năm**: đặt riêng từng nhân viên ở Cấu hình → Nhân viên (mặc định 12, tối thiểu theo luật; 14 / 16 với
  công việc nặng nhọc, độc hại), tự cộng 1 ngày mỗi đủ 5 năm làm việc (điều 114) theo ngày vào làm, năm đầu tính theo số
  tháng làm việc (điều 113). Tính theo năm dương lịch, theo năm đơn bắt đầu. Ngày nghỉ tính theo lịch (gồm cả ngày không
  có ca). Không cho gửi quá số ngày còn lại (tính cả đơn đang chờ): phần dư chọn không lương.
- **Duyệt là rút nhân viên khỏi lịch**: ca của người đó trong những ngày nghỉ bị hủy, nên lễ tân, telesale và AI chat không
  đặt lịch cho họ được; xếp ca mới vào ngày nghỉ bị chặn (`employee_on_leave`). Không duyệt được khi còn lịch hẹn với
  khách trong những ngày đó (báo tên khách, dịch vụ, giờ để chuyển lịch trước) hoặc khi nhân viên đã chấm công một trong
  những ngày đó (họ đã đi làm). Ca vắng đã qua mà được duyệt nghỉ ốm thì không còn tính là vắng trên trang Chấm công.
- **Rút đơn**: nhân viên rút đơn đang chờ của mình; quản lý rút đơn đã duyệt khi chưa tới ngày nghỉ, các ca đã hủy lúc
  duyệt được xếp lại (trừ ca đã có ca khác thay chỗ).
- Đơn của quản lý do chủ spa hoặc quản lý khác duyệt (`own_leave`). Nhân viên chỉ thấy đơn và số phép của mình.
- **Báo cáo hằng ngày** thêm dòng "Ngày mai nghỉ phép: …" và việc cần xử lý "N đơn nghỉ phép chờ duyệt".
- Chưa có: nghỉ nửa ngày, ngày lễ, chuyển phép năm cũ sang năm sau, tính lương. Tài khoản nhân viên cần gắn với hồ sơ
  nhân viên (Cấu hình → Tài khoản) mới tự gửi đơn được.

API: `/leave/requests` (GET theo năm, POST), `POST /leave/requests/{id}/approve | reject | cancel`, `GET /leave/balances`.

## Có gì trong P2: đánh giá của khách sau khi làm

Hai giờ sau dịch vụ cuối của lượt ghé (khách làm nhiều dịch vụ trong ngày thì đợi xong hết), job gửi **một** tin ZNS mời
khách chấm điểm. Khách bấm link `https://<máy chủ>/f/<mã>` (không cần đăng nhập, mã ngẫu nhiên 32 ký tự, hết hạn sau 14
ngày), chấm từng dịch vụ và người làm từ 1 đến 5 sao, góp ý thêm nếu muốn. Mỗi lượt ghé chỉ chấm một lần.

- **Đây là tin chăm sóc khách hàng, không phải quảng cáo**: chỉ gửi cho khách vừa dùng dịch vụ, tối đa một tin mỗi lượt
  ghé, không gửi cho khách đã báo không muốn nhận tin (`do_not_contact`). Mẫu ZNS đăng ký với Zalo loại chăm sóc khách
  hàng / hậu mãi và **không kèm khuyến mãi** (Nghị định 91/2020 cấm tin quảng cáo khi khách chưa đồng ý).
- **Không lọc đánh giá**: link đánh giá Google (Cấu hình → Chi nhánh) hiện cho **mọi** khách sau khi đã chấm, dù cao hay
  thấp. Chỉ mời khách hài lòng lên Google là vi phạm chính sách của Google và có thể bị gỡ toàn bộ đánh giá.
- **Từ 3 sao trở xuống** vào danh sách "Cần gọi lại" trên trang Báo cáo (kèm số điện thoại cho chủ và quản lý); quản lý gọi
  khách, bấm "Đã gọi lại" và ghi kết quả. Báo cáo hằng ngày có dòng số lượt chấm, điểm trung bình trong ngày và việc cần xử
  lý "N khách chấm 3 sao trở xuống chưa được gọi lại".
- Điểm trung bình của từng KTV / bác sĩ nằm trên trang Báo cáo (cột **Đánh giá**), theo ngày khách chấm.
- Trang chấm điểm là HTML tĩnh với CSP chặt (không script ngoài, không nhúng vào trang khác, không gửi Referer, không cho
  máy tìm kiếm lưu); khách chỉ thấy tên mình, dịch vụ và tên người làm, không thấy SĐT hay giá.
- **Cần cài trước khi gửi được**: `PUBLIC_BASE_URL` trong `.env` (địa chỉ HTTPS công khai của máy chủ API, vd
  `https://api.spa.vn`) và mẫu ZNS "Hỏi đánh giá sau khi làm" (Cấu hình → Kênh chat & ZNS: template ID và tham số;
  nút trong mẫu trỏ tới `https://<máy chủ>/f/<tham số mã link>`). Thiếu một trong hai thì lượt ghé được ghi là bỏ qua
  kèm lý do (trang Báo cáo cho biết vì sao), không gửi bù về sau. Lượt ghé trước khi bật tính năng (quá 24 giờ) không gửi.
- Chưa có: chấm điểm qua Messenger / Zalo OA khi khách đang chat, gửi lại tin nếu khách chưa mở, trả lời góp ý ngay trên
  trang.

API: `GET /feedback/summary`, `POST /feedback/ratings/{id}/follow-up`; trang khách `GET /f/{mã}` gọi
`GET | POST /public/feedback/{mã}`.

## Có gì trong kế toán giai đoạn 1: tiền vào

Mục tiêu: biết chính xác mỗi ngày thu bao nhiêu, bằng gì, ai thu; khách nào còn nợ, ai trễ kỳ trả góp; két có khớp không.

- **Kế hoạch điều trị** (báo giá): các dòng dịch vụ kèm răng, số lượng, đơn giá, giảm giá. Lễ tân, bác sĩ, KTV lập; giảm
  trên 10% một dòng cần chủ hoặc quản lý. "Khách đồng ý" thì mới thu tiền theo kế hoạch và đánh dấu dòng **đã làm** được.
  Lý do khách không làm được ghi lại (sau này dùng để xem vì sao báo giá không chốt).
- **Khách nợ bao nhiêu** = lịch hẹn đã hoàn thành (không thuộc kế hoạch) + dòng kế hoạch đã làm − tiền đã trả + tiền đã
  hoàn. Âm nghĩa là khách trả trước (đặt cọc). Không lưu số dư, luôn tính lại từ chứng từ nên không lệch.
- Dòng kế hoạch làm trong một lượt hẹn thì **gắn lượt hẹn** đó: lượt hẹn không bị tính tiền hai lần và lấy giá kế hoạch
  (hoa hồng tính theo giá này). Dòng làm ngoài lượt hẹn không có hoa hồng.
- **Lịch trả góp**: đặt cọc + các kỳ, tổng phải bằng giá trị kế hoạch ("Chia đều" tự chia). Đến hạn mà chưa đủ là
  **quá hạn**. Kế hoạch không có lịch thì khách trả theo phần đã làm.
- **Phiếu thu** đánh số liên tục theo năm (`PT2026-00001`), **phiếu hoàn tiền** riêng (`PC2026-00001`). Hình thức: tiền
  mặt, chuyển khoản, quẹt thẻ, ví điện tử (kèm mã giao dịch). Lễ tân, kế toán, quản lý thu. Hoàn tiền phải qua đề nghị và
  duyệt (bên dưới), không hoàn quá số khách đã trả.
- **Không xóa phiếu**: nhập nhầm thì chủ / quản lý **hủy** (bắt buộc ghi lý do; số phiếu vẫn giữ, đánh dấu đã hủy); két đã
  chốt thì không hủy được nữa, phải làm phiếu hoàn tiền.
- **Biên nhận** in cho khách: số tiền bằng số và bằng chữ, kế hoạch đã trả / còn lại, khách còn nợ. Ghi rõ không phải hóa
  đơn GTGT (hóa đơn điện tử ở giai đoạn sau).
- **Chốt két** mỗi ca / cuối ngày: két phải có = tiền để lại lần trước + thu tiền mặt − hoàn tiền mặt. Nhập số đếm được và
  số để lại két, phần còn lại nộp chủ. Lệch thì bắt buộc ghi lý do. Chuyển khoản / thẻ / ví đánh dấu **đối soát** khi đã
  thấy trong sao kê. Có phiếu mới trong lúc đếm thì phải đếm lại (`drawer_changed`).
- **Báo cáo hằng ngày** thêm: tiền thu thực tế theo hình thức, chốt két lệch, việc cần xử lý "N khách quá hạn trả góp" và
  "Két tiền mặt chưa chốt từ ngày …".
- Chưa có (giai đoạn sau): nhắc khách đến kỳ trả góp qua ZNS; trả góp qua công ty tài chính. Sổ chi, kho, labo: giai
  đoạn 2 bên dưới.

### Báo giá có phiên bản, hoàn tiền có duyệt, báo cáo phải thu (test nghiệm thu 2.5, 2.7–2.9)

- **Gửi báo giá** (TC-002-07, 002-25): bấm "Gửi báo giá", chọn ngày hết hiệu lực (mặc định 14 ngày). Hệ thống lưu một
  **bản** (bản 1, bản 2…) đúng giá và dòng lúc gửi, in lại được. Đổi bảng giá sau đó không ảnh hưởng (giá nằm trên dòng
  báo giá). Sửa báo giá đã gửi (giá, giảm, thêm / bỏ dòng, tên) thì thành bản mới, phải gửi lại; bản cũ vẫn xem được.
  "Khách đồng ý" ghi bản được chốt (chốt tại quầy chưa gửi thì lưu bản lúc chốt).
- **Theo dõi trong CRM**: gửi báo giá → khách "Cần gọi lại", hẹn gọi đúng ngày hết hạn; chốt → "Đã hẹn"; không làm →
  "Từ chối" (kèm lý do). Mỗi bước ghi vào lịch sử chăm sóc. Tab **Thu ngân → Báo giá**: báo giá đang chờ khách (đã chờ bao
  nhiêu ngày), quá hạn, cần gửi lại, nháp, đã chốt, từ chối. Hồ sơ khách (tab Khách hàng) có thẻ "Báo giá & công nợ".
- **Hoàn tiền có duyệt** (TC-002-30): lễ tân, kế toán, quản lý gửi **đề nghị** kèm lý do; chủ spa, quản lý hoặc kế toán
  **người khác** duyệt (chủ được tự duyệt). Duyệt mới ra phiếu chi `PC…` do người duyệt ký và trừ vào tiền khách đã trả;
  chưa duyệt thì công nợ, két, báo cáo không đổi, nhưng không đề nghị chồng quá số còn hoàn được. Từ chối phải ghi lý
  do; người gửi rút được. Đề nghị và quyết định ghi vào Nhật ký thay đổi. `POST /finance/payments` không nhận `refund`
  nữa (`refund_needs_approval`).
- **Phải thu / đã thu / còn phải thu** (TC-002-09, 002-29): tab **Thu ngân → Phải thu** (chủ, quản lý, kế toán) theo kỳ:
  đầu kỳ còn phải thu, phát sinh (dịch vụ đã làm), đã thu (thu − hoàn đã duyệt), cuối kỳ; theo cơ sở, theo người làm, theo
  người thu, theo hình thức. Bảng chi tiết từng dòng cộng ra đúng các số trên; tải CSV (quyền "Tải báo cáo ra file").
  Phiếu đã hủy không tính. Tổng cuối kỳ mọi cơ sở bằng tổng số khách còn nợ.

API: `/finance/plans` (POST, GET, PATCH, `/accept`, `/cancel`, `/send`, `/versions/{n}`, `/items`, PUT `/installments`),
`/finance/quotes`, `/finance/refund-requests` (GET, POST, `/{id}/approve`, `/{id}/reject`), `/finance/receivables`
(`?start&end&branch_id`, `/export`), `/finance/plan-items/{id}`
API: `/finance/plans` (POST, GET, PATCH, `/accept`, `/cancel`, `/items`, PUT `/installments`), `/finance/plan-items/{id}`
(PATCH, `/cancel`, `/done`, `/undo`), `/finance/payments` (POST; `/{id}/receipt`, `/void`, `/confirm`),
`/finance/customers/{id}`, `/finance/debts`, `/finance/day`, `/finance/drawer` (GET, POST `/close`), `/finance/closings`.

## Có gì trong kế toán giai đoạn 2: tiền và hàng đi ra

Mục tiêu: biết mỗi tháng chi vào đâu, đang nợ ai bao nhiêu, kho còn gì và mỗi dịch vụ tốn bao nhiêu vật tư.

- **Sổ chi** (phiếu chi): khoản chi (thuê mặt bằng, lương, điện nước, quảng cáo, thiết bị, bảo trì, thuế phí, phí cà thẻ,
  trả nhà cung cấp…), số tiền, hình thức, mã giao dịch. Phiếu chi và phiếu hoàn tiền dùng chung một dãy số `PC2026-…`.
  Chủ, quản lý, kế toán chi mọi khoản; lễ tân chỉ chi tiền mặt từ két cho việc nhỏ (tối đa 1.000.000đ: nước, gửi xe,
  sửa vặt) và chỉ thấy phiếu mình chi. Không xóa: hủy có lý do, két đã chốt thì không hủy được.
- **Chi tiền mặt trừ vào két**: két phải có = để lại lần trước + thu tiền mặt − hoàn tiền mặt − chi tiền mặt. Có phiếu
  chi mới trong lúc đếm thì phải đếm lại. Chuyển khoản, thẻ có thể ghi lùi ngày; tiền mặt chỉ ghi trong ngày.
- **Chi cố định hằng tháng** (thuê, internet, phần mềm…): ngày đến hạn, trạng thái đã trả / đến hạn / quá hạn, nút
  "Trả" điền sẵn phiếu chi. Báo cáo hằng ngày nhắc khoản đến hạn trong 3 ngày hoặc quá hạn chưa trả.
- **Nhà cung cấp và labo**: nợ nhà cung cấp = phiếu nhập kho (chưa hủy) + hàng labo đã về − phiếu chi "Trả nhà cung cấp".
  Chi tiết từng nhà cung cấp: mua gì, trả lúc nào. "Trả nhà cung cấp" không tính là chi phí (chi phí là hàng đã mua).
- **Nhập kho** (phiếu `PN2026-…`): nhiều dòng, số hóa đơn của nhà cung cấp, đơn giá, số lô, hạn dùng. Vật tư "theo seri"
  (implant, mắc cài) bắt buộc số lô / seri; hàng đã hết hạn không nhập được. Phiếu nhập sai hủy được khi chưa dùng
  đến hàng (đã dùng thì kiểm kê).
- **Định mức vật tư** cho từng dịch vụ (chủ đặt, vì nó quyết định giá vốn): hoàn thành lịch hẹn hoặc đánh dấu dòng kế
  hoạch đã làm là kho tự trừ, lấy lô hết hạn sớm nhất và bỏ qua lô đã hết hạn. Dòng kế hoạch gắn lượt hẹn thì chỉ trừ
  một lần (theo dòng kế hoạch × số lượng); hoàn tác thì trả lại kho. Trang Định mức cho thấy giá vốn vật tư mỗi dịch vụ
  và % so với giá bán.
- **Implant theo seri**: khi đánh dấu đã làm, bác sĩ chọn đúng seri đã cắm (hoặc "Không dùng ở lần này" cho giai đoạn
  gắn mão). Tài khoản khách hiện implant đã cắm kèm seri; "Truy xuất" một lô cho biết khách nào đã dùng (khi hãng thu hồi).
- **Tồn kho**: tồn, tối thiểu, dùng 30 ngày, còn đủ dùng bao nhiêu ngày, giá trị theo giá nhập; cảnh báo sắp hết, âm kho
  (đã dùng mà chưa nhập phiếu), lô hết hạn / sắp hết hạn trong 30 ngày. Xuất dùng ngoài định mức, kiểm kê (chênh lệch
  bắt buộc ghi lý do), hủy hàng hết hạn / hỏng theo lô. Số lượng lưu đến 3 số lẻ (0,25 tuýp).
- **Labo**: gửi labo (làm gì, răng, màu, hẹn trả, giá), "Đã về" (ghi nợ labo theo giá trên phiếu giao), "Đã lắp", "Làm
  lại" có lý do (đơn mới, thường giá 0, nối với đơn cũ). Đơn trễ hẹn hiện đỏ và vào báo cáo hằng ngày.
- **Báo cáo hằng ngày** thêm: chi trong ngày, vật tư đã dùng theo định mức; việc cần xử lý: sắp hết vật tư, kho âm, lô
  sắp hết hạn, đơn labo trễ, chi cố định đến hạn.
- Chưa có (giai đoạn sau): hóa đơn điện tử, thuế (giai đoạn 4); đặt hàng nhà cung cấp tự động; chuyển kho giữa
  chi nhánh. Lãi lỗ và mặt yếu: xem giai đoạn 3.

API: `/suppliers` (GET, POST, PATCH, `/{id}/statement`), `/expenses` (GET, POST, `/{id}/void`), `/fixed-costs` (GET,
POST, PATCH), `/materials` (POST, PATCH), `/service-materials` (GET; PUT `/{service_id}`; GET `/{service_id}/lots`),
`/stock` (GET), `/stock/movements`, `/stock/receipts` (GET, POST, `/{id}/void`), `/stock/use`, `/stock/count`,
`/stock/write-off`, `/stock/lots/{id}`, `/customers/{id}/materials`, `/lab-orders` (GET, POST, `/{id}/receive`, `/fit`,
`/remake`, `/cancel`).

## Có gì trong kế toán giai đoạn 3: lãi lỗ và mặt yếu

Tab **Lãi lỗ** (chủ, quản lý, kế toán) trả lời "kỳ này lãi hay lỗ, vì sao, chỗ nào yếu" cho hôm nay, 7 ngày, tháng
này, tháng trước, 90 ngày hoặc khoảng tự chọn (tối đa 1 năm), luôn so với kỳ trước dài bằng nó.

- **Doanh thu là việc đã làm**, không phải tiền đã thu: lịch hẹn hoàn thành (không thuộc kế hoạch điều trị) theo giá
  thu thực, cộng dòng kế hoạch điều trị đã làm theo ngày làm. Tiền thu thực tế hiện bên cạnh để đối chiếu.
- **Giá vốn** gắn vào đúng việc: vật tư xuất theo định mức (trừ phần trả lại), labo, hoa hồng (mức hiện tại) tách ba
  phần: bác sĩ / KTV, phụ tá, CSKH / cộng tác viên.
  Labo tính vào kỳ dòng kế hoạch được làm xong; đơn không gắn kế hoạch tính khi lắp cho khách; đơn phải làm lại tính
  lúc nhận (đã trả tiền mà không dùng). Labo đã về nhưng chưa lắp là hàng dở dang, chưa phải chi phí, và được ghi chú.
- **Chi phí vận hành**: phiếu chi (trừ trả nhà cung cấp: hàng mua chỉ thành chi phí khi dùng) chia đều theo ngày của
  tháng nó thuộc về; chi cố định tháng này chưa trả được ước tính (tính từ tháng đầu tiên đã trả, không đoán ngược).
- **Hao hụt kho**: thiếu khi kiểm kê và hàng hủy, tách riêng.
- **Lãi thật từng dịch vụ** (lãi gộp) = giá thu − vật tư − labo − hoa hồng bác sĩ / KTV − hoa hồng phụ tá − hoa hồng
  CSKH / cộng tác viên; lãi ròng = lãi gộp − chi phí vận hành − hao hụt. Bảng này cho biết dịch vụ nào bán nhiều mà lời ít.
- Bảng: theo **dịch vụ** (lượt, giảm giá, vật tư, labo, ba cột hoa hồng, lãi thật, biên, điểm khách chấm), theo **người làm**
  (doanh thu, giờ có khách / giờ ca, doanh thu mỗi giờ, giảm giá, tỷ lệ chốt báo giá, khách không đến, điểm), theo
  **nguồn khách** (khách, khách mới = lần đầu làm dịch vụ trong kỳ, doanh thu mỗi khách, chi quảng cáo mỗi khách mới),
  **báo giá** (lập, đồng ý, từ chối kèm lý do, đang chờ và danh sách gọi lại), **giờ trong ngày** (lấp đầy từng giờ).
  Biểu đồ 6 tháng: doanh thu và lãi ròng, có bảng số.
- **Cần xem lại**: các quy tắc cố định (không cần AI), mỗi điểm có số liệu, nguyên nhân có thể và việc nên làm:
  kỳ lỗ (khoản chi lớn nhất); doanh thu giảm từ 15% (ít lịch, khách không đến, dịch vụ giảm nhiều nhất, giảm giá);
  dịch vụ lỗ hoặc biên dưới 20% (vật tư / labo / hoa hồng chiếm bao nhiêu, giảm giá); giảm giá từ 10% giá niêm yết
  (ai giảm nhiều); tỷ lệ chốt báo giá dưới 50% (lý do từ chối) hoặc một người kém người chốt tốt nhất từ 25 điểm;
  báo giá đang chờ; lịch lấp dưới 50% giờ ca (giờ vắng) hoặc một người dưới 40% khi những người khác bận; khách
  không đến từ 10%; hao hụt kho từ 5% vật tư dùng; điểm khách chấm dưới 4; chi cố định từ 60% doanh thu (doanh thu
  hòa vốn mỗi ngày); nợ quá hạn từ 10% doanh thu; chi quảng cáo mỗi khách mới cao hơn doanh thu lần đầu của họ.
  Ngưỡng nằm ở đầu `spa/services/profit.py`.
- Báo cáo buổi tối có thêm dòng "Lãi gộp (sau vật tư, labo, hoa hồng)".
- Chưa có: lãi lỗ theo ghế. Khi lịch hẹn xong hệ thống bỏ giữ chỗ ghế / phòng, nên không còn lịch sử dùng ghế; độ lấp
  đầy hiện tính theo giờ ca của người làm. Muốn theo ghế cần lưu ghế của từng lịch đã làm. Hoa hồng dùng mức hiện
  tại; tháng đã chốt hoa hồng thì số chính thức nằm ở tab Hoa hồng.

API: `/profit?branch_id&start&end` (GET), `/profit/trend?branch_id&months=6` (GET, tối đa 24 tháng).

## Có gì trong CRM: phân loại và chuyển giao khách (nhóm 1 test nghiệm thu, Điều 2.2–2.3)

Tab **Khách hàng** (ai có quyền xem khách):

- **Ai thấy khách nào** (`spa/services/customers.py`, kiểm ở máy chủ cho mọi danh sách, báo cáo và hồ sơ): chủ spa thấy
  toàn bộ; quản lý thấy khách của cơ sở mình (`customers.everyone`); nhân viên chỉ thấy khách của mình: được giao, mình
  làm hoặc phụ, có việc chăm sóc / cuộc trò chuyện của mình, hoặc mình mang về khi chưa có ai phụ trách. Thu ngân, kế toán
  thấy thêm khách đã có lịch hẹn, phiếu thu hoặc kế hoạch ở cơ sở (`customers.money`). Ở quầy, gõ đủ số điện thoại thì ra
  khách của người khác với số đã che (`desk=true`). Báo cáo vẫn đếm đủ, chỉ ẩn tên. Kiểm thử: `tests/test_customer_scope.py`.
- **Danh sách và bộ lọc**: tìm theo tên có dấu hoặc không dấu, một phần tên hay số điện thoại; lọc theo trạng thái (đếm
  từng trạng thái), phân loại, nguồn, người phụ trách ("khách của tôi", "chưa có người phụ trách") và **đến hạn gọi lại**.
- **Trạng thái** (Mới, Đã liên hệ, Cần gọi lại, Đã hẹn, Đã sử dụng dịch vụ, Từ chối), **phân loại** (Thường, Tiềm năng,
  VIP), **nhu cầu**, **người phụ trách**, **chi nhánh**, **ngày gọi lại**. Đặt lịch tự chuyển khách sang "Đã hẹn", làm xong
  thì "Đã sử dụng dịch vụ" (không bao giờ lùi lại); lần đặt lịch đầu tiên gán chi nhánh cho khách chưa có.
- **Lịch sử chăm sóc**: ghi cuộc gọi, tin nhắn, lần khách đến, ghi chú, kèm đổi trạng thái và ngày gọi lại. Đổi trạng
  thái, người phụ trách, phân loại, chi nhánh tự ghi vào lịch sử. Không sửa, không xóa được. Ghi chú gõ lúc tạo khách
  (và ghi chú cũ trước bản này) cũng nằm trong lịch sử.
- **Lịch sử sửa hồ sơ**: từng trường, giá trị trước và sau, ai sửa, lúc nào (ghi tự động ở tầng dữ liệu như Nhật ký thay đổi).
- **Kiểm tra dữ liệu**: số điện thoại Việt Nam (0…/+84…), email, ngày sinh (không ở tương lai), tên bắt buộc; báo ngay
  dưới ô và kiểm tra lại ở máy chủ. Số đã có khách: hộp xác nhận "Khách cũ" (tên, số đã che) để mở hồ sơ đó hoặc sửa
  số, cả ở hộp đặt lịch.
- **Tải CSV** (người có quyền), cùng bộ lọc, cùng phạm vi chi nhánh và che số như trên màn hình.
- **Chi nhánh trùng**: tạo hoặc đổi tên/địa chỉ trùng chi nhánh khác (không phân biệt hoa thường, dấu, khoảng trắng,
  dấu câu; tính cả chi nhánh đang tắt) bị chặn, báo tên chi nhánh đã có (`branch_name_exists`, `branch_address_exists`).

API: `/customers` (GET lọc: `q, lead_status, tier, source, assigned, branch_id, follow_up_due`; POST),
`/customers/summary`, `/customers/export`, `/customers/assignees`, `/customers/{id}` (GET, PATCH),
`/customers/{id}/activities` (GET, POST), `/customers/{id}/changes`, `/permissions` (GET, PUT), `/permissions/reset`.

## Có gì trong 3 mô hình kinh doanh (test nghiệm thu 2.1: TC-002-01)

Nha khoa, thẩm mỹ, massage / vật lý trị liệu chạy chung một hệ thống. Khách, lịch hẹn, thu tiền, công nợ dùng chung
(một khách vừa làm răng ở APEC vừa massage ở Danama có một hồ sơ khách, một tài khoản tiền). Mỗi mô hình có cấu hình
riêng, chủ spa quản trị tập trung ở **Cấu hình → Mô hình kinh doanh**.

- **Chi nhánh chạy mô hình nào** (bảng chi nhánh × mô hình, chỉ chủ sửa). Demo: **Danama** có cả nha khoa, thẩm mỹ,
  massage; **APEC** chỉ nha khoa. Dịch vụ thuộc mô hình theo nhóm (nha khoa → Nha khoa, thẩm mỹ → Thẩm mỹ, spa/khác →
  Massage). Chi nhánh chỉ hiện và chỉ nhận đặt lịch, lập kế hoạch điều trị, mở hồ sơ của mô hình mình có, kể cả AI chat
  (APEC không tư vấn massage). Gọi thẳng API cũng bị chặn (`service_not_offered_at_branch`, `model_not_at_branch`). Không
  tắt được mô hình còn lịch hẹn sắp tới (`business_model_in_use`).
- **Nhân viên làm mô hình nào** (Cấu hình → Nhân viên → Làm mô hình; để trống là mọi mô hình của chi nhánh). Bác sĩ,
  KTV chỉ được giao dịch vụ và chỉ thấy hồ sơ của mô hình mình (hồ sơ mô hình khác trả 404). Demo: BS. Minh chỉ nha khoa,
  Ngọc chỉ massage, Hoa và Mai thẩm mỹ + massage; BS. An ở APEC. Lễ tân, quản lý thấy mọi mô hình của chi nhánh.
- **Trường hồ sơ theo mô hình**: đổi tên, sắp xếp, ẩn, đánh dấu bắt buộc (phải điền trước khi đóng hồ sơ) hay chuyên môn
  (chỉ người có quyền quyết định chuyên môn ghi); thêm trường riêng (đoạn văn, một dòng, có/không, số có giới hạn, chọn
  một). Trường có sẵn không xóa được; trường riêng bỏ đi thì ẩn để giữ giá trị cũ. "Về mặc định" bỏ mọi tùy chỉnh. Mỗi
  lần lưu ghi vào Nhật ký thay đổi.
- **Tổng quan tập trung** (chủ, quản lý, kế toán; quản lý chi nhánh chỉ thấy chi nhánh mình): mỗi mô hình doanh thu và
  lượt đã làm 7/30/90 ngày, % doanh thu, theo từng chi nhánh; số dịch vụ, bác sĩ/KTV, hồ sơ đang theo dõi, tái khám 7
  ngày tới.

Tài khoản demo thêm: `bacsi.apec@spa.demo` (bác sĩ APEC), `letan.apec@spa.demo` (lễ tân APEC), cùng mật khẩu
(`scripts/seed_branches.py`, `seed_demo.py` gọi sẵn).

API: `/business-models` (GET `days`), `/business-models/{model}/fields` (GET, PUT `{fields: [...]}`),
`/business-models/{model}/fields/reset`, `/branches/{id}` (PATCH `business_models: [...]`), `/employees/{id}` (PATCH
`business_models: [...]`), `/services?branch_id=` (chỉ dịch vụ chi nhánh bán).

## Có gì trong hồ sơ dịch vụ (test nghiệm thu 2.6: TC-002-08, TC-002-27, TC-002-28)

Tab **Hồ sơ** (ai có quyền `records.view`): mỗi liệu trình / đợt điều trị của khách là một hồ sơ (mã HS2026-00001), kèm
thẻ "Hồ sơ dịch vụ" trong trang khách hàng.

- **Trường theo mô hình**: **Nha khoa** (lý do đến khám, răng liên quan, tiền sử, khám lâm sàng, đã chụp phim, chẩn đoán,
  chỉ định, gây tê), **Thẩm mỹ** (vấn đề, vùng điều trị, loại da Fitzpatrick, dị ứng, chống chỉ định, chỉ định và thông số máy,
  ảnh trước, cam kết đã ký), **Massage / Vật lý trị liệu** (vị trí đau mỏi, mức đau 0–10, lực ưa thích, tiền sử, chống chỉ
  định, đánh giá, phác đồ). Hồ sơ mở từ lịch hẹn lấy mô hình theo nhóm dịch vụ. Máy chủ từ chối trường của mô hình khác
  và giá trị sai (`unknown_record_field`, `invalid_record_field`). Danh sách trường: `GET /records/schema`.
- **Quyết định chuyên môn do người có thẩm quyền**: trường đánh dấu *Chuyên môn* (chẩn đoán, chỉ định, chống chỉ định,
  phác đồ…), đóng và mở lại hồ sơ cần quyền `records.clinical`: mặc định chỉ **bác sĩ**. **Chủ spa cũng không có** quyền
  này, trừ khi tài khoản chủ gắn với nhân viên thuộc bộ phận bác sĩ. Mỗi lần ghi là một dòng lịch sử "Chuyên môn · đã ký"
  với tên, vai trò người ghi và giá trị trước → sau.
- **Trạng thái**: Mới mở → Đang điều trị (tự chuyển ở buổi làm đầu tiên) → Chờ tái khám (khi hẹn tái khám) → Đã đóng.
  Hồ sơ đã đóng không ghi thêm được (`record_closed`).
- **Lịch sử, bàn giao**: mở hồ sơ, buổi làm / lần khám, ghi chú, sửa thông tin, trạng thái, chuyển người phụ trách (kèm
  nội dung bàn giao), tệp, tái khám. Chỉ thêm, không sửa hay xóa được.
- **Tệp đính kèm** (phim X-quang, ảnh trước/sau, cam kết, đơn thuốc): JPEG, PNG, WebP, PDF đến 15 MB; máy chủ kiểm tra
  nội dung đúng loại tệp. Lưu ở `RECORD_FILES_DIR` (mặc định `./storage/record_files`, đã ignore trong git) dưới tên ngẫu
  nhiên, **không có đường dẫn công khai**: chỉ mở qua `GET /records/files/{id}` với token. Máy chủ kiểm tra quyền
  `records.files` (mặc định: quản lý, KTV, bác sĩ, phụ tá; lễ tân không có) và chi nhánh của hồ sơ ở mọi lần mở. Không
  token: 401; vai trò không có quyền: 403; chi nhánh khác: 404. Phản hồi gắn `Cache-Control: private, no-store`. Gỡ tệp
  phải ghi lý do; tệp không mở được nữa, lịch sử vẫn ghi.
- **Tái khám**: hẹn ngày kèm ghi chú, bật/tắt nhắc. Danh sách "Tái khám 7 ngày tới" có số ngày còn lại, ca trễ tô đỏ.
  Có thể đổi ngày, tạm dừng / tiếp tục nhắc, đánh dấu khách đã đến, hủy (quyền `records.edit`; mỗi thao tác ghi lịch sử).
  Tiến trình nền (`spa/jobs.py`) gửi mẫu ZNS **"Nhắc tái khám"** trước 1 ngày (Cấu hình → Kênh chat & ZNS; tham số: tên
  khách, tên hồ sơ, ngày tái khám, chi nhánh, địa chỉ, số điện thoại, mã hồ sơ). Mỗi ngày hẹn chỉ gửi một tin; đổi ngày
  thì nhắc lại theo ngày mới. Tạm dừng, khách từ chối liên lạc hoặc chưa đăng ký mẫu thì không gửi.

Dữ liệu demo (`scripts/seed_records.py`, `seed_demo.py` gọi sẵn): hồ sơ điều trị tủy (bác sĩ ký chẩn đoán, tái khám sau
2 ngày), laser trị nám (tái khám đang tạm dừng nhắc), trị liệu cổ vai gáy (chuyển từ Hoa sang Ngọc, tái khám đã trễ),
một hồ sơ đã đóng. Không có tệp mẫu: tệp là dữ liệu khách.

API: `/records` (GET lọc `branch_id, customer_id, status (active = chưa đóng), model, q`; POST), `/records/schema`,
`/records/{id}` (GET, PATCH: `title, status, owner_employee_id + transfer_note, fields`), `/records/{id}/entries`,
`/records/{id}/files` (POST thân là tệp, `Content-Type` là loại tệp, `?filename=&category=&note=`),
`/records/files/{id}` (GET, DELETE kèm `reason`), `/records/{id}/follow-ups` (POST), `/records/follow-ups` (GET
`branch_id, days`), `/records/follow-ups/{id}` (PATCH `due_on, note, status, remind`).

## Có gì trong vòng đời hồ sơ khách, đổi lịch khác chi nhánh, khóa sổ (test nghiệm thu Điều 2: TC-002-04, 19, 22, 26, 31)

- **Mã khách** (TC-002-04): mỗi khách có mã KH000001, KH000002… duy nhất trong spa, không dùng lại, tìm được bằng mã
  trong ô tìm kiếm. Khách cũ được cấp mã theo thứ tự tạo khi nâng cấp (migration 0018).
- **Phát hiện trùng**: số điện thoại vốn không trùng được; hồ sơ thứ hai của cùng một người được nhận ra khi trùng email,
  trùng tên (không dấu, không phân biệt hoa thường) và ngày sinh, hoặc trùng tên và số điện thoại chỉ khác một chữ số.
  Hồ sơ khách hiện thẻ "Có thể trùng hồ sơ"; quản lý xem tất cả ở Khách hàng → **Gộp / Đã xóa** → Nghi trùng.
- **Gộp có duyệt**: người sửa được khách gửi đề nghị (giữ hồ sơ nào, lý do). Người có quyền `customers.merge` (mặc định
  quản lý; chủ spa luôn có) duyệt; không tự duyệt đề nghị của mình (trừ chủ spa). Khi duyệt: mọi lịch hẹn, phiếu thu,
  kế hoạch, hồ sơ dịch vụ, hội thoại, cuộc gọi, hóa đơn, ghi chú… chuyển sang hồ sơ giữ; thông tin còn trống được lấy
  từ hồ sơ gộp; hồ sơ gộp bị ẩn (không xóa) kèm liên kết tới hồ sơ giữ; số điện thoại cũ tìm ra hồ sơ giữ. Ảnh chụp cả
  hai hồ sơ trước khi gộp và số dòng đã chuyển được lưu trên đề nghị; nhật ký thay đổi và lịch sử chăm sóc của cả hai
  ghi lại việc gộp.
- **Lead của khách đã có** (TC-002-26): thêm khách với số đã có → hộp "Khách cũ" dạng bảng (mã, tên, số che, trạng thái)
  thay cho thông báo cũ; nút **Ghi nhận lead vào hồ sơ này** ghi lead (tên xưng, nguồn, nhu cầu, ghi chú) vào lịch sử
  chăm sóc của hồ sơ đó, không tạo hồ sơ thứ hai; nguồn ban đầu được giữ. Chat AI để lại số trùng cũng ghi như vậy.
  Hồ sơ đang bị xóa được phục hồi luôn.
- **Xóa mềm và phục hồi** (TC-002-19): quyền `customers.delete` (mặc định quản lý). Không bao giờ xóa hẳn: hồ sơ (có hay
  chưa có giao dịch) được ẩn với lý do, người xóa, thời điểm; dữ liệu liên quan giữ nguyên. Không xóa được khi còn lịch hẹn
  sắp tới hoặc còn nợ / còn tiền gửi. Hồ sơ ẩn không hiện trong danh sách, tìm kiếm, không đặt lịch / thu tiền / gắn hội
  thoại mới được. Khách hàng → Gộp / Đã xóa → Đã xóa: xem lý do, dữ liệu còn giữ, **Phục hồi** (hồ sơ đã gộp không phục
  hồi riêng, chỉ mở hồ sơ giữ).
- **Đổi lịch sang chi nhánh / người khác** (TC-002-22): hộp Đổi lịch có thêm Chi nhánh và Lý do. Nơi mới được kiểm như đặt
  lịch mới: dịch vụ có thuộc mô hình của chi nhánh đó, người làm có ca và tay nghề, phòng / máy trống, khách không trùng
  lịch; bị từ chối thì lịch giữ nguyên. Bảng chi tiết lịch hẹn có **Lịch sử lịch hẹn**: từ giờ / người / chi nhánh nào sang
  đâu, ai đổi, lý do (`GET /bookings/{id}/history`).
- **Khóa sổ** (TC-002-31): Thu ngân → **Khóa sổ** (chủ spa sửa; quản lý, kế toán xem). Ngày đã khóa: không ai, kể cả chủ spa,
  hủy phiếu thu, ghi / hủy phiếu chi, hủy phiếu nhập kho, sửa thành tiền lượt dịch vụ, bỏ đánh dấu đã làm của những ngày đó
  (`period_locked`). Điều chỉnh đi qua quy trình có duyệt, ghi ngày hôm nay: đề nghị hoàn tiền được quản lý duyệt, hóa đơn
  điều chỉnh / thay thế, kiểm kho lệch. Chỉ khóa đến hết hôm qua; mở lại cần lý do; mỗi lần khóa / mở đều được lưu.

Dữ liệu mẫu: một cặp hồ sơ "Trần Quốc Bảo" / "Tran Quoc Bao" (số khác một chữ số) có đề nghị gộp của lễ tân chờ quản lý
duyệt, và một hồ sơ nhập nhầm đã bị xóa mềm.

Giới hạn: phát hiện trùng so từng cặp trong bộ nhớ (đủ cho vài chục nghìn khách; nhiều hơn cần chỉ mục tên không dấu).
Gộp không hoàn tác tự động: ảnh chụp trước khi gộp có trong đề nghị để đối chiếu. Khóa sổ áp cho cả spa (mọi chi nhánh),
chưa khóa riêng từng chi nhánh; hóa đơn điện tử theo quy trình riêng của nó (thay thế / điều chỉnh).
## Có gì trong kế toán giai đoạn 4: hóa đơn điện tử và thuế

Dành cho **công ty (TNHH / CP)**. Gần như toàn bộ chạy trên máy chủ của spa, không phụ thuộc nhà cung cấp hóa đơn nào:

- **Tự làm**: thông tin người bán, dãy số (mẫu số 1, ký hiệu `C{năm}T{2 chữ}`, số tăng liên tục không nhảy cóc), lập
  hóa đơn từ việc đã làm (lịch hoàn thành, dòng kế hoạch điều trị đã làm; mỗi việc chỉ vào một hóa đơn), tách giá đã
  gồm thuế ra giá chưa thuế / thuế theo từng dòng, tệp **XML** theo cấu trúc của cơ quan thuế (`DLHDon`, `NDHDon`,
  `TToan`, số tiền bằng chữ), **ký số XML-DSig** (RSA-SHA256, chữ ký người bán kèm thời điểm ký) bằng chứng thư của chính
  công ty, kiểm tra lại chữ ký, bản thể hiện để in, trang **tra cứu công khai** cho khách (`/tra-cuu/<mã>`, tải XML),
  hóa đơn **thay thế** và **điều chỉnh** (từ 1/6/2025 không hủy hóa đơn đã lập), **hóa đơn tổng cuối ngày** cho khách
  không lấy hóa đơn (điểm n khoản 4 Điều 9 Nghị định 123, sửa bởi Nghị định 70/2025), báo cáo thuế.
- **Bước duy nhất ra ngoài: gửi cơ quan thuế cấp mã.** Luật buộc hóa đơn có mã phải chuyển qua một tổ chức **T-VAN**
  được Tổng cục Thuế cấp phép, hoặc kết nối thẳng (chỉ cho doanh nghiệp rất lớn, cỡ 1 triệu hóa đơn / tháng theo các bài
  phân tích Nghị định 70/2025; chưa đối chiếu văn bản gốc). Vì vậy phần gửi nằm sau một cổng có thể thay:
  - `manual` (gửi tay): ký xong tải XML, kế toán nộp qua T-VAN của công ty rồi ghi mã (hoặc lý do bị từ chối) vào hóa đơn;
  - `demo` (giả lập): cấp mã `THU-…` ngay để chạy thử, hóa đơn đánh dấu thử.
  Nối T-VAN thật về sau là thêm một cổng mới (gửi XML, nhận mã) mà không đổi phần còn lại. **Kiểm tra `XML_VERSION` và
  tên thẻ trong `spa/services/einvoice_xml.py` với tài liệu kỹ thuật của T-VAN** trước khi gửi thật.
- **Chứng thư số**: mua của một nhà cung cấp chữ ký số được cấp phép loại **xuất được tệp .p12 / .pfx** (hoặc ký từ xa
  có API). USB token không dùng được vì máy chủ không cắm token để ký. Tệp và mật khẩu được mã hóa trong DB như token
  kênh; hệ thống từ chối chứng thư hết hạn hoặc không mang mã số thuế của công ty. Nút "Tạo chứng thư thử" tạo chứng
  thư tự ký để chạy thử: hóa đơn ký bằng nó có chữ "BẢN THỬ, KHÔNG CÓ GIÁ TRỊ PHÁP LÝ".
- **Thuế suất**: mặc định theo nhóm dịch vụ (nha khoa: không chịu thuế vì là khám chữa bệnh; spa, thẩm mỹ, khác: 10%),
  sửa được ở Cấu hình và riêng từng dịch vụ (ví dụ tẩy trắng răng là làm đẹp: 10%). Mức 8% (giảm thuế) chỉ khi còn
  chính sách giảm. Giá dịch vụ mặc định đã gồm thuế.
- **Thuế GTGT theo tháng hoặc quý**: thuế đầu ra theo thuế suất từ các hóa đơn đã ký (hóa đơn bị thay thế không tính
  nếu bản thay thế cùng kỳ), thuế đầu vào từ phiếu nhập kho và phiếu chi (ô mới "Tiền thuế GTGT trên hóa đơn đầu vào"),
  phần được khấu trừ theo tỷ lệ doanh thu chịu thuế khi có cả doanh thu không chịu thuế, số phải nộp hoặc còn được trừ,
  ghi chú (hóa đơn thử, dịch vụ chưa lập hóa đơn). **Thuế TNDN tạm tính** theo quý từ lãi ròng của trang Lãi lỗ × thuế
  suất cấu hình (mặc định 20%). Đây là số ước tính để chuẩn bị, **kế toán vẫn lập tờ khai**.
- Báo cáo buổi tối thêm việc tồn: dịch vụ hôm nay chưa lập hóa đơn, hóa đơn chờ mã, hóa đơn bị từ chối.

API: `/invoice-settings` (GET, PUT), `/invoice-settings/certificate` (PUT, DELETE), `/invoice-settings/test-certificate`
(POST), `/invoices` (GET, POST), `/invoices/unbilled`, `/invoices/day-summary` (POST), `/invoices/{id}` (GET, PATCH,
DELETE), `/invoices/{id}/issue|authority|replace|adjust` (POST), `/invoices/{id}/xml|verify|html` (GET),
`/tax/vat?period=2026-12|2026-Q4`, `/tax/income?year=2026`; trang công khai `/tra-cuu/{mã}` và `/tra-cuu/{mã}/xml`.

## Có gì trong tích hợp kế toán (test nghiệm thu Điều 3: TC-003-01 đến TC-003-09)

Tab **Kế toán** (chủ, quản lý, kế toán của cả công ty; chủ và kế toán thao tác) đẩy dữ liệu CRM sang phần mềm kế toán.
Hiện có **phần mềm kế toán thử (sandbox)** chạy ngay trong hệ thống, để chạy thử và nghiệm thu toàn bộ quy trình. Nối
MISA / Fast… thật về sau là thêm một nhà cung cấp mới vào `spa/services/accounting.py` (`_post`), phần còn lại giữ nguyên.

- **Đồng bộ** khách hàng, dịch vụ, phiếu thu / chi (kèm bút toán Nợ 1111 / 1121, Có 131) và hóa đơn đã có mã (Nợ 131,
  Có 5113 / 33311) từ ngày bắt đầu. Chạy bằng nút "Đồng bộ ngay" hoặc cùng job nền (`python -m spa.jobs`).
- **Không ghi trùng**: mỗi bản ghi có mã định danh CRM, mỗi lần đổi là một **bản (revision)** mới, có khóa duy nhất. Chạy
  lại khi không có gì đổi thì không gửi gì; chứng từ sửa hay hủy sau khi gửi thì gửi bản mới đè lên bút toán cũ. Hai giao
  dịch cùng lúc vẫn giữ mã riêng; một lần đồng bộ chạy tại một thời điểm (khóa trong DB).
- **Mất kết nối**: bản ghi ở lại hàng đợi, mỗi lần thử ghi nhật ký (giờ, mã lỗi, nội dung), thử lại sau 1, 2, 4… tối đa
  60 phút; gửi được thì chỉ ghi một lần. Nút "Mô phỏng mất kết nối" (chủ) để thử.
- **Ánh xạ trường**: đổi tên trường bên kế toán, đánh dấu bắt buộc, xem thử với bản ghi thật. Thiếu trường bắt buộc hay
  sai định dạng (email, MST, số tiền…) thì bản ghi **bị giữ lại** kèm lý do; dữ liệu gốc trong CRM không bị đổi.
- **Đối soát** theo khoảng ngày: chưa đồng bộ, đang chờ, lỗi, bị giữ, lệch số (tổng tiền, tiền thuế, chiết khấu, trạng
  thái; cho biết bên nào đổi), bút toán mồ côi, trùng. Chỉ báo cáo, **không tự sửa**; tải **báo cáo ngoại lệ CSV**.
- **Truy xuất**: từ một bút toán (ví dụ `BT000004`) xem bản bên kế toán, giao dịch gốc trong CRM (có link mở), lịch sử
  đồng bộ từng bản kèm các lần thử, và các điều chỉnh (phiếu hủy, hóa đơn thay thế / điều chỉnh, sửa tay bên kế toán).
- **Khóa số liệu thuế GTGT** theo tháng hoặc quý: **lập → kiểm tra → duyệt**, ba người khác nhau (không tự kiểm tra,
  không tự duyệt). Số đã duyệt được giữ nguyên: sửa chứng từ của kỳ đã duyệt thì bản mới bị giữ lại, không đè lên sổ kế
  toán; lập lại bị từ chối và ghi nhật ký. Chỉ chủ mở lại kỳ, phải ghi lý do. Mọi bước ghi người, giờ, lý do. **Hệ thống
  không ký số và không gửi tờ khai thuế**: kế toán kê khai bằng HTKK / thuế điện tử với chữ ký số của công ty.
- **Hóa đơn bị nhà cung cấp từ chối**: cổng `sandbox` ở Cấu hình → Hóa đơn & thuế kiểm tra như nhà cung cấp thật (MST
  người mua sai chữ số kiểm tra, thiếu tên, tổng tiền lệch…). Hóa đơn bị từ chối hiện **mã lỗi và lý do**, sửa rồi "Ký &
  gửi lại" giữ nguyên số hóa đơn, **không phát hành hai lần**; mọi lần gửi được lưu ở "Lịch sử gửi".

Dữ liệu mẫu (`scripts/seed_accounting.py`, `seed_demo.py` tự gọi): đã đồng bộ một lần, một hóa đơn bị sửa tiền thuế bên
kế toán (đối soát thấy lệch), một hóa đơn bị từ chối vì MST sai, thuế tháng này do `ketoanvien@spa.demo` lập và
`ketoan@spa.demo` kiểm tra, chờ chủ duyệt.

API: `/accounting/connection` (GET, PUT), `/accounting/mapping` (PUT), `/accounting/mapping/reset`, `/accounting/preview`,
`/accounting/sync` (POST), `/accounting/queue`, `/accounting/queue/{id}`, `/accounting/queue/{id}/resend` (POST),
`/accounting/reconciliation`, `/accounting/reconciliation/export`, `/accounting/ledger`, `/accounting/ledger/{mã}`,
`/accounting/ledger/{mã}/sandbox-edit` (POST, chỉ chủ, chỉ bản thử), `/tax/periods/{kỳ}` (GET) và
`/tax/periods/{kỳ}/prepare|check|approve|reopen` (POST).

## Có gì trong nghiệp vụ kế toán theo file Excel (Nghiep_Vu_Ke_Toan.xlsx: 37 chức năng, 28 test case)

- **Vai trò mới**: **Thu ngân** (`cashier`: thu tiền, phiếu thu, chốt két) và **Kế toán trưởng** (`chief_accountant`:
  làm được mọi việc của kế toán, thêm duyệt hoàn tiền, cấu hình chính sách hoa hồng, khóa sổ, xem lịch sử thao tác;
  bắt buộc xác thực hai lớp khi chạy thật).
- **Phân quyền theo bảng Excel** (Cấu hình → Phân quyền): "Có" là mặc định, "Theo quyền" / "Không mặc định" là chủ spa
  bật được, "Không" là **không bao giờ cấp được** (ô xám; API từ chối `permission_never_allowed`). Quyền mới:
  `customers.collaborator`, `revenue.record`, `payments.collect`, `refunds.request`, `refunds.approve`,
  `commissions.configure`, `commissions.close`, `reports.accounting`, `books.lock`, `audit.view`. Máy chủ kiểm tra từng
  quyền, gọi API thẳng cũng bị chặn như trên màn hình. Spa đang dùng trước bản này giữ nguyên việc lễ tân / quản lý thu
  tiền, quản lý xem nhật ký (migration 0031 ghi sẵn các quyền đó; chủ spa tắt được). Thay đổi: quản lý và lễ tân không
  còn lập / duyệt hoàn tiền, quản lý không còn khóa sổ.
- **Mã CTV** trên hồ sơ khách (Khách hàng → hồ sơ → Mã CTV): cộng tác viên giới thiệu khách được hoa hồng CTV trên các
  dịch vụ khách làm.
- **Nhân viên tham gia** một lượt dịch vụ (lịch hẹn → khung "Nhân viên tham gia"): tư vấn, thực hiện, giới thiệu, phụ tá,
  CTV; nhiều người một vai trò chia theo tỷ lệ % hoặc số phần (60/40, 2/1); một người nhiều vai trò thì thêm nhiều dòng.
- **Hoa hồng** 5 vai trò, mức mặc định / theo dịch vụ / riêng nhân viên, có **ngày hiệu lực** (dịch vụ làm trước ngày đó
  giữ mức cũ). Chia nhiều người không lệch tổng (phần dư lớn nhất). Hoa hồng tính trên tiền khách thực giữ lại: hoàn
  tiền gắn lượt dịch vụ thì trừ ngay nếu cùng tháng, tháng sau thì ra **dòng điều chỉnh âm** ở tháng hoàn. Hệ thống
  **không tự đặt tỷ lệ**: chưa đặt mức thì hoa hồng bằng 0 và báo "chưa có mức".
- **Loại khoản thu**: dịch vụ, **đặt cọc** (gắn lịch hoặc kế hoạch, trước khi làm), **tạm ứng** (không gắn dịch vụ). Chặn
  **thu vượt** số còn phải trả (`payment_exceeds_due`) và **thu trùng** cùng khách, số tiền, hình thức trong 2 phút
  (`payment_duplicate`, bấm "Vẫn thu thêm một phiếu" nếu đúng là hai lần). Phiếu thu có mã khách, loại khoản, chỗ khách
  ký "(Ký, ghi rõ họ tên)".
- **Hoàn tiền**: kế toán lập đề nghị (một phần hoặc toàn bộ, gắn lượt dịch vụ nếu có), kế toán trưởng hoặc chủ spa duyệt,
  không tự duyệt đề nghị của mình, không hoàn quá số đã thu.
- **Báo cáo doanh thu** (Thu ngân → Báo cáo doanh thu): theo ngày, theo tháng (giá niêm yết, giảm giá, doanh thu, thu
  theo hình thức, đặt cọc, tạm ứng, hoàn tiền, thực thu), theo nhân viên và vai trò, theo CTV.
- **Khóa sổ** do kế toán trưởng (quyền `books.lock`); **lịch sử thao tác** ghi thêm sửa thành tiền, phiếu thu, nhân viên
  tham gia (ai, lúc nào, trước → sau).
- **Ghi nhận dịch vụ** (Thu ngân → Khách & kế hoạch → chọn khách → "+ Ghi nhận dịch vụ", quyền `revenue.record`): kế toán ghi một dịch vụ khách
  đã làm (giá niêm yết, giảm giá, người thực hiện, giờ làm) mà không cần lịch hẹn; dòng kế hoạch / báo giá thì bấm "Ghi nhận
  đã làm". Không ghi được giờ ở tương lai, ngày đã khóa sổ, giảm quá giá; gửi lại cùng yêu cầu không tạo lượt trùng. Ai có
  quyền này cũng lập được báo giá / giao dịch (kế hoạch) cho khách.
- **Thu ngân** mở được công nợ, kế hoạch, báo giá của khách để thu tiền; không thấy hoàn tiền, xuất hóa đơn, ghi nhận dịch
  vụ (máy chủ cũng chặn). Thu ngân, kế toán, kế toán trưởng thấy số điện thoại khách.
- Hoa hồng "trả bao nhiêu trích bấy nhiêu" tính riêng **từng khách**: tiền khách này trả không bao giờ trả cho dịch vụ của
  khách khác. Báo cáo theo nhân viên tính cả tư vấn, phụ tá, CTV của dòng kế hoạch làm trong một lượt (khớp báo cáo CTV).

Kiểm thử: `tests/test_accounting_roles.py` chạy 28 test case của Excel (TC-KT-001…028); `tests/test_accountant_flows.py`
chạy Luồng 1–6 và các trường hợp lỗi với vai trò kế toán. Kết quả và điểm cần chủ spa xác
nhận ghi ở các cột mới và sheet "Kết quả kiểm thử" trong file Excel. Dữ liệu mẫu: `thungan@spa.demo` (thu ngân),
`ketoan@spa.demo` (kế toán trưởng), `ketoanvien@spa.demo` (kế toán), khách gắn mã CTV01.

API: `POST /bookings/record` (ghi nhận dịch vụ đã làm, tùy chọn `plan_item_id`), `PUT /customers/{id}/collaborator`,
`GET /collaborators`, `GET|PUT /bookings/{id}/staff` (`share` để trống = chia đều),
`GET /reports/revenue?group=day|month`, `/reports/revenue/employees`, `/reports/revenue/collaborators`; `POST
/finance/payments` nhận thêm `purpose` (service, deposit, advance) và `allow_duplicate`; `POST /finance/refund-requests`
nhận `booking_id`; `PUT /commission-rules` nhận 5 vai trò và `effective_from`.

## Chính sách hoa hồng nha khoa (chủ spa xác nhận 21/12/2026)

- **Trả bao nhiêu trích bấy nhiêu** (Cấu hình → Hoa hồng → "Tính hoa hồng khi"): mỗi dịch vụ đã hoàn thành được hoa
  hồng theo phần tiền khách đã trả; phần thu trong tháng nào tính vào tháng đó. Tiền trả cho một lịch hẹn đi vào lịch
  đó, tiền trả cho kế hoạch điều trị đi vào các hạng mục đã làm của kế hoạch (cũ trước), tiền không gắn gì trả cho dịch
  vụ cũ nhất còn nợ. Tiền cọc của dịch vụ chưa làm chờ tới khi làm. Hoàn tiền ra dòng âm ở tháng hoàn, tháng đã chốt
  không đổi. Chọn "Khi dịch vụ hoàn thành" thì tính như trước (đủ vào tháng làm, theo số tiền đã tính).
- **Nhóm hoa hồng của dịch vụ**: "Trụ, niềng" và "Nha tổng quát, sứ" (cột "Nhóm hoa hồng" trong bảng mức; kế toán trưởng
  đổi được, thêm nhóm mới được). Ưu tiên: riêng nhân viên → dịch vụ → nhóm → mặc định.
- **Tính trên doanh thu − chi phí**: chi phí = vật tư đã dùng cho dịch vụ (định mức và xuất tay, trừ phần trả lại) và
  tiền labo của hạng mục làm trong lượt đó, giống báo cáo lãi lỗ; không âm.
- **Mức của chính sách**: tư vấn 1,5% (trụ, niềng) / 2,5% (tổng quát, sứ); phụ tá 7,5% / 2,5%; bác sĩ 15% / 5%, đều trên
  doanh thu − chi phí. Dẫn khách trên doanh thu: **thử việc 2,5%**; **chính thức theo bậc tổng doanh thu tháng** của người
  đó trên cả hệ thống: dưới 100 triệu 2,5%, từ 100 triệu 4%, từ 150 triệu 5%, từ 200 triệu 6%, từ 250 triệu 6%, từ 500
  triệu 8%; mốc đạt được áp cho cả tháng (không lũy tiến từng phần).
- **Thử việc / chính thức**: hồ sơ nhân viên có "Thử việc đến hết ngày"; mức có thể chỉ áp cho thử việc hoặc chính thức,
  theo tình trạng vào ngày làm dịch vụ.
- **Chưa có thông tin, hệ thống không tự đặt**: massage, thẩm mỹ (spa, laser) và CTV chưa có mức nên hoa hồng 0 và báo
  "chưa có mức".
- Áp chính sách cho cơ sở dữ liệu đang chạy: `python scripts/apply_commission_policy.py` (chỉ liệt kê thay đổi), thêm
  `--apply` để áp dụng, `--from 2027-01-01` để chỉ áp cho dịch vụ từ ngày đó. Chạy lại không đổi gì thêm. Làm tay được ở
  Cấu hình → Hoa hồng.

Kiểm thử: `tests/test_commission_policy.py` (nhóm, doanh thu − chi phí, trả dần qua nhiều tháng, tiền cọc, hoàn tiền,
thử việc, bậc thang, quyền và API). Migration `0032` thêm nhóm hoa hồng, ngày hết thử việc, cơ sở tính, bậc thang và đặt
"trả bao nhiêu trích bấy nhiêu" cho spa đang dùng.

API: `GET|PUT /commission-settings` (`basis`: `paid` / `charged`), `PUT /services/{id}/commission-group`;
`PUT /commission-rules` nhận thêm `service_group`, `staff_status` (`probation` / `official`), `base` (`revenue` /
`margin`), `kind: "tiered"` với `tiers: [{from_vnd, percent}]`; nhân viên có `probation_until`, dịch vụ có
`commission_group`; dòng hoa hồng có `revenue_vnd`, `cost_vnd`, `paid_vnd`, `basis`, `earlier`.

## Quản lý công và hoa hồng nhân viên (kế toán)

Menu **Công & hoa hồng** (ai thấy hoa hồng của mọi người; nhân viên khác vẫn thấy "Hoa hồng của bạn"). Một phân hệ riêng,
không gộp vào tư vấn viên; dùng lại bảng hoa hồng, chấm công, nghỉ phép, bảng lương sẵn có.

- **Tổng hợp**: Mã NV, Họ tên, Bộ phận, Tổng số công, Tổng DV thực hiện, Doanh thu liên quan (mỗi dịch vụ một lần dù giữ
  nhiều vai trò; dòng tổng cộng là doanh thu cả cơ sở, không cộng dồn theo người), HH tư vấn, HH thực hiện, HH khác, Tổng,
  Đã trả, Trạng thái. Quy trình: kế toán kiểm tra, đối soát → **Xác nhận & chốt bảng** (Chờ duyệt) → người có quyền
  `commissions.approve` (mặc định quản lý, kế toán trưởng, chủ spa; không tự duyệt bảng mình chốt) **Duyệt** hoặc **Trả lại
  kiểm tra** có lý do → kế toán **ghi nhận trả** (`commissions.pay`: qua lương khi bảng lương tháng đã chốt; tiền mặt /
  chuyển khoản khi bảng lương còn mở, ghi thành tạm ứng để không trả hai lần) → Đã thanh toán / Đã trả một phần. Hủy
  khoản trả phải có lý do. **Điều chỉnh tay** (`commissions.adjust`, mặc định kế toán, kế toán trưởng) chỉ khi tháng
  chưa chốt, bắt buộc lý do. **Mở lại tháng** theo quyền `commissions.reopen` (mặc định kế toán trưởng, chủ spa; chủ spa
  cấp thêm được), bắt buộc lý do, không mở được khi đã trả hoặc bảng lương đã chốt.
  Bảng lương tháng chỉ chốt được khi hoa hồng tháng đó đã duyệt. Xuất Excel 6 sheet (Tổng hợp, Phân bổ chi tiết, Theo dịch
  vụ, Bảng công, Điều chỉnh, Thanh toán).
- **Phân bổ chi tiết**: lọc theo nhân viên, vai trò, trạng thái; mỗi dòng có công thức, doanh thu căn cứ, mức, những người
  cùng tham gia và phần của từng người; đối soát tổng ↔ phân bổ; CSV đủ toàn bộ phân bổ.
- **Bảng công** (`timesheet.manage`, mặc định kế toán, kế toán trưởng): mỗi ngày lấy theo thứ tự sửa tay → đơn nghỉ đã
  duyệt → chấm công → ngày lễ → có ca mà không chấm (vắng). Loại công: đi làm, nửa công, vắng, phép năm, việc riêng có
  lương, ốm, không lương, lễ. Sửa tay bắt buộc lý do, không sửa ngày tương lai hay tháng lương đã chốt, lưu lịch sử trước →
  sau. Tổng theo tuần, tháng và **kỳ kế toán** (quý, năm, khoảng tùy chọn tối đa 1 năm, từng tháng một cột, tải CSV);
  bảng lương tính đúng các ngày này (nửa công = nửa ngày).
- **Theo dịch vụ / tháng**, **Cộng tác viên** (thêm, sửa, khóa có lý do; mã CTVnnn; khách đã giới thiệu, giao dịch, hoa
  hồng phát sinh / đã trả / còn nợ; **tỷ lệ & chính sách hoa hồng CTV**: mức chung mọi CTV, theo dịch vụ / nhóm, mức riêng
  từng CTV, theo ngày hiệu lực; quyền `collaborators.manage`), **Chính sách & tỷ lệ** (xem toàn bộ mức; sửa theo quyền
  `commissions.configure`), **Lịch sử thao tác** (bảng công, ghi nhận dịch vụ, người tham gia, chốt / duyệt / trả / điều
  chỉnh, chính sách, CTV).
- **Mức hoa hồng theo chức danh** (Bác sĩ, KTV, Phụ tá… lấy từ bộ phận trong hồ sơ nhân viên), kết hợp được với dịch vụ /
  nhóm và thử việc / chính thức. Ưu tiên: riêng nhân viên → dịch vụ → nhóm → mặc định; ở mỗi mức, mức theo chức danh trước
  mức chung.
- **Nhân viên giới thiệu** (TC-KT-006): thẻ trên hồ sơ khách, chọn từ nhân viên (không phải CTV); vai trò "Giới thiệu"
  của dịch vụ lấy người này khi giao dịch không ghi người giới thiệu khác. Tư vấn, thực hiện, giới thiệu, CTV là 4 vai trò
  riêng; một người giữ được nhiều vai trò trong cùng giao dịch, mỗi vai trò một dòng hoa hồng.
- **Ghi nhận dịch vụ** nhận thêm "Người tham gia khác" (vai trò, nhân viên, phần %), ghi cùng một giao dịch.
- **Hoàn tiền** (Thu ngân → Hoàn tiền → "+ Tạo yêu cầu hoàn tiền"): chọn khách → chọn giao dịch (tài khoản, kế hoạch / báo
  giá, từng dịch vụ đã làm, kèm phiếu) → hoàn toàn bộ hoặc một phần → lý do. Không vượt số còn hoàn được của giao dịch đó
  (máy chủ chặn). Người khác duyệt mới ra phiếu chi và giảm hoa hồng.
- **Báo cáo**: trang Báo cáo có mục "Doanh thu & kế toán" (theo ngày, tháng, **dịch vụ**, nhân viên, CTV) và lối sang
  khách hàng, lịch hẹn, thu ngân, công & hoa hồng, lãi lỗ. Số liệu theo cơ sở đang chọn ở góc trên.
- **Kế toán → Khóa sổ kỳ / Lịch sử thao tác** (TC-KT-036, 037): kế toán khóa sổ theo kỳ (chọn nhanh hết tháng / quý /
  năm trước, hoặc một ngày), mở lại phải ghi lý do; ngày đã khóa không ai sửa được tiền, hàng, dịch vụ. Toàn bộ nhật ký
  thao tác (ai, lúc nào, trước → sau) cho kế toán. Quyền `books.lock`, `audit.view` mặc định: kế toán, kế toán trưởng
  (theo yêu cầu bổ sung, thay cho mặc định cũ của ma trận Excel); chủ spa bỏ / cấp lại được ở Cài đặt → Phân quyền.

Kiểm thử: `tests/test_workdays_commission.py`. Migration `0033` (bảng tháng hoa hồng có trạng thái duyệt, điều chỉnh,
thanh toán, sửa công, nhân viên giới thiệu; tháng đã chốt trước đó coi là đã duyệt, không mất dữ liệu cũ), `0034` (mức
hoa hồng theo chức danh; mức cũ giữ nguyên, áp cho mọi chức danh như trước).

API: `GET /commissions/summary|by-service|by-month|history|export.xlsx`, `POST /commissions/approve|return|payouts|
adjustments`, `POST /commissions/payouts/{id}/void`, `DELETE /commissions/adjustments/{id}`, `POST /commissions/reopen`
(cần `reason`), `GET /timesheet`, `PUT /timesheet/day`, `GET /collaborators/overview`, `POST|GET|PATCH /collaborators/{id}`,
`POST /collaborators/{id}/active`, `GET /collaborators/{id}/transactions`, `PUT /customers/{id}/referrer`,
`GET /finance/customers/{id}/refund-options`, `GET /reports/revenue/services`, `GET /timesheet/period`,
`GET|PUT /collaborators/rates`, `DELETE /collaborators/rates/{id}`; `POST /bookings/record` nhận `staff`;
`PUT /commission-rules` nhận `department` (chức danh).

## Có gì trong giai đoạn 5: nhắc tái khám

Tab **Tái khám** (chủ, quản lý, lễ tân, telesale) là danh sách khách đến hạn quay lại, dùng cho nguồn doanh thu lặp lại
rẻ nhất của phòng khám: khám định kỳ, lấy cao răng 6 tháng, kiểm tra implant hằng năm.

- **Quy tắc** (Cấu hình → Nhắc tái khám, chỉ chủ sửa): tên, chu kỳ (ngày), các dịch vụ tính chu kỳ, dịch vụ mời làm,
  tự gửi ZNS hay không. Ngày đến hạn = lần cuối khách làm một dịch vụ của quy tắc (lịch hoàn thành hoặc dòng kế hoạch
  điều trị đã làm) + chu kỳ. Khách quay lại làm thì tự ra khỏi danh sách, không ai phải đánh dấu.
- **Danh sách** khách đến hạn trong 30 ngày tới hoặc quá hạn tới một năm, chia: cần liên hệ, đã có lịch, chưa đồng ý
  nhận liên hệ, ngừng liên hệ (khách từ chối, sai số, yêu cầu không liên hệ). Mỗi dòng: lần trước làm gì, đến hạn ngày
  nào, các lần đã liên hệ (ai, lúc nào, kết quả, ghi chú, ngày hẹn gọi lại).
- **Liên hệ**: gửi ZNS (mẫu "Nhắc tái khám" ở Kênh chat & ZNS), ghi kết quả cuộc gọi (hẹn lịch, hẹn gọi lại, không
  nghe máy, không muốn, sai số, yêu cầu không liên hệ: khách được đánh dấu "không liên hệ"), nhắc tại quầy.
- **Pháp lý (Nghị định 91/2020)**: tin và cuộc gọi mời quay lại là quảng cáo, nên chỉ liên hệ khách **đã đồng ý** và không
  yêu cầu ngừng, từ 8:00 đến 20:00, tối đa một tin mỗi ngày và ba tin mỗi lần đến hạn (API chặn, không chỉ ẩn nút). Khách
  chưa đồng ý chỉ được nhắc tại quầy; lễ tân hỏi và bấm "Khách đã đồng ý" khi chính khách đồng ý. Mẫu ZNS cần cách từ chối
  nhận tin.
- **Tự gửi** (`python -m spa.jobs`): với quy tắc bật tự gửi, tin đầu gửi trước hạn N ngày, nhắc lại một lần sau hạn M
  ngày nếu chưa đặt lịch; khách đã quá hạn hơn 30 ngày lúc bật thì không gửi tự động (để người gọi).
- **Kết quả** (tháng này / 90 ngày): khách đến hạn, đã liên hệ (theo cách), đặt lịch lại, đã quay lại làm và doanh thu.
  Báo cáo buổi tối thêm "N khách đến hạn tái khám chưa được liên hệ".

API: `/recall-rules` (GET, POST), `/recall-rules/{id}` (PATCH), `/recalls?branch_id&view=todo|scheduled|no_consent|stopped`,
`/recalls/message` (POST), `/recalls/contacts` (POST), `/recalls/results?branch_id&start&end`.

## Có gì trong giai đoạn 6: bảo mật đăng nhập, chạy thật và sao lưu

Làm các mục "ưu tiên 1" của [Kế hoạch bảo mật hệ thống](#kế-hoạch-bảo-mật-hệ-thống).

- **Chặn dò mật khẩu.** Mọi lần đăng nhập được ghi lại (bảng `login_attempts`: email, IP, thiết bị, kết quả). Sai mật
  khẩu hoặc mã hai lớp 5 lần (kể từ lần đăng nhập đúng gần nhất) trong 15 phút thì email đó bị khóa tạm 15 phút, kể cả
  khi nhập đúng (429 `too_many_attempts`); một IP sai 20 lần thì IP đó bị khóa (một máy thử nhiều email). Email không
  tồn tại mất cùng thời gian kiểm tra như email có thật. Chủ spa mở khóa sớm được. Báo cáo buổi tối báo tài khoản bị khóa
  tạm hoặc từ 10 lần sai trong ngày. Bản ghi đăng nhập tự xóa sau 180 ngày.
- **Trang công khai.** `/tra-cuu/<mã>` và `/f/<mã>`: một IP thử sai 20 mã trong 10 phút thì bị chặn (429).
- **Mật khẩu mạnh.** Ít nhất 10 ký tự; chặn mật khẩu phổ biến (`password123`, `matkhau123`, `123456789`…), dãy số liên
  tiếp, ký tự lặp, mật khẩu gần giống tên hay email. Áp dụng khi tạo tài khoản, chủ đặt lại và tự đổi.
- **Phiên đăng nhập.** Token mang số phiên bản của tài khoản; đổi mật khẩu (tự đổi hay chủ đặt lại), khóa tài khoản, tắt
  hai lớp hay bấm **Đăng xuất mọi thiết bị** thì mọi token cũ hết hiệu lực ngay (401 `session_ended`).
- **Tài khoản của tôi** (link "Tài khoản" góc trên, mọi vai trò): đổi mật khẩu (máy đang dùng vẫn đăng nhập, máy khác
  bị đăng xuất), bật / tắt xác thực hai lớp, tạo mã dự phòng mới, đăng xuất mọi thiết bị.
- **Xác thực hai lớp (TOTP).** Quét mã QR bằng Google Authenticator / Microsoft Authenticator, nhập mã 6 số để bật; nhận
  8 mã dự phòng (chỉ hiện một lần, mỗi mã dùng một lần). Đăng nhập: mật khẩu, rồi mã 6 số (hoặc mã dự phòng) trong 5
  phút. Một mã không dùng lại được. Khóa bí mật lưu mã hóa như token kênh; mã dự phòng chỉ lưu bản băm. **Bắt buộc** với
  chủ, quản lý, kế toán khi chạy production (`MFA_ENFORCE` để trống = bắt buộc ở production; dev không bắt buộc nên tài
  khoản demo vẫn đăng nhập bằng mật khẩu): người chưa bật chỉ thấy màn hình cài đặt, API trả 403 `mfa_setup_required`
  cho mọi việc khác. Nhân viên mất điện thoại và hết mã dự phòng: chủ bấm **Tắt hai lớp** ở Cấu hình → Tài khoản (ghi
  vào Nhật ký thay đổi), người đó đăng nhập và cài lại.
- **Cấu hình → Tài khoản đăng nhập**: cột "Hai lớp" (đã bật / chưa bật, cần bật), **Lịch sử đăng nhập 7 ngày** (lúc nào,
  ai, kết quả, IP, trình duyệt / máy; lọc lần sai), danh sách đang bị khóa tạm và nút **Mở khóa** (chủ). Chủ và quản lý
  toàn hệ thống xem được.
- **Header bảo mật** ở mọi phản hồi: `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`,
  `Content-Security-Policy` (API: không trang nào nhúng hay chạy được; trang khách và khung web chat giữ chính sách riêng),
  `X-Frame-Options`, `Cache-Control: no-store` cho dữ liệu API, HSTS khi production.
- **Production không khởi động** nếu: `SECRET_KEY` mặc định / ngắn, thiếu `DATA_ENCRYPTION_KEYS`, `ALLOWED_ORIGINS` có
  `*` / localhost / http, `PUBLIC_BASE_URL` không phải https, `MFA_ENFORCE=false`, hay còn dùng SQLite. `/docs`,
  `/redoc`, `/openapi.json` tắt ở production.
- **Log không chứa SĐT và token**: mọi dòng log (của hệ thống và thư viện) được che trước khi ghi: `0901234567` thành
  `090****67`, token / `Bearer …` / `password=…` thành `[token]` / `[redacted]`.
- **Chạy thật bằng Docker** (`docker-compose.prod.yml`): Caddy tự lấy chứng chỉ HTTPS và là dịch vụ duy nhất mở cổng
  (80, 443; cổng 80 chỉ chuyển sang HTTPS, trừ `/iclock/*` cho máy chấm công không nói được HTTPS); PostgreSQL ở mạng
  không ra Internet, mật khẩu lấy từ `.env`; API, job nền và sao lưu không mở cổng, chạy bằng người dùng thường (không
  phải root), hệ thống file chỉ đọc. `docker-compose.yml` cho máy dev chỉ nghe `127.0.0.1`, Redis có mật khẩu.
  `.gitignore` chặn `.env`, file `.db`, ghi âm, sao lưu, chứng thư.
- **Sao lưu mã hóa** (`scripts/backup.py`): bản sao nhất quán (SQLite backup API hoặc `pg_dump`), mã hóa bằng
  `BACKUP_ENCRYPTION_KEY` (khóa riêng, không phải khóa dữ liệu), kèm file `.json` ghi số dòng các bảng chính và mã
  kiểm tra (không chứa dữ liệu khách); chép sang nơi thứ hai (`BACKUP_COPY_DIR`), giữ `BACKUP_KEEP_DAYS` ngày. Docker
  chạy mỗi ngày lúc 02:00. **Thử khôi phục** (`scripts/restore_check.py`): giải mã vào chỗ tạm, kiểm tra toàn vẹn,
  khóa ngoại, phiên bản migration, số dòng từng bảng so với lúc sao lưu; sai khóa hay file bị sửa một byte là báo lỗi.

Chạy thật lần đầu:

```powershell
.\.venv\Scripts\python scripts/rotate_secrets.py --new-key   # DATA_ENCRYPTION_KEYS
.\.venv\Scripts\python scripts/backup.py --new-key           # BACKUP_ENCRYPTION_KEY
# điền .env: SECRET_KEY, hai khóa trên, POSTGRES_PASSWORD, SPA_DOMAIN, ALLOWED_ORIGINS, PUBLIC_BASE_URL
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

Cất `SECRET_KEY`, `DATA_ENCRYPTION_KEYS`, `BACKUP_ENCRYPTION_KEY`, `POSTGRES_PASSWORD` trong trình quản lý mật khẩu của
chủ spa, không để cạnh bản sao lưu. Mỗi tháng: `python scripts/restore_check.py` (PostgreSQL cần
`RESTORE_CHECK_DATABASE_URL` trỏ tới một database nháp). Sao lưu SQLite khôi phục thành file:
`python scripts/restore_check.py <file> --restore-to storage/khoi-phuc.db`.

API: `/auth/login` (trả `mfa_required` + `mfa_token` khi có hai lớp), `/auth/login/code`, `/auth/security`,
`/auth/password`, `/auth/logout-all`, `/auth/mfa/setup|enable|disable|backup-codes`, `/security/logins?days&failures_only`,
`/security/logins/{user_id}/unlock`; `PATCH /staff-accounts/{id}` thêm `reset_mfa`.

Chưa làm ở giai đoạn này (đã ghi trong kế hoạch): token vẫn lưu ở `localStorage` (chuyển sang cookie `HttpOnly` là một
bước riêng vì đổi cách đăng nhập của cả giao diện), nhật ký xem / xuất dữ liệu khách, giám sát cảnh báo, WAF. Chưa chạy
thử `docker compose` thật (máy dev không có Docker) và chưa thử sao lưu / khôi phục PostgreSQL thật.

## Có gì trong giai đoạn 7: gói dịch vụ, nhóm massage / trị liệu / khám, lịch làm của nhân viên

Đẩy mạnh phần đặt lịch và gói dịch vụ cho nhân viên dùng hằng ngày.

- **Nhóm dịch vụ mới**: Massage, Trị liệu (trị liệu cơ, cổ vai gáy, vật lý trị liệu), Khám bệnh, bên cạnh Chăm sóc da /
  Spa, Thẩm mỹ, Nha khoa, Khác. Bảng giá lọc theo nhóm; ô chọn dịch vụ khi đặt lịch và lập gói chia theo nhóm. Thuế GTGT
  mặc định: massage và trị liệu theo mức của spa, khám bệnh theo mức của nha khoa (mặc định không chịu thuế); dịch vụ nào
  khác thì đặt riêng thuế suất ở dịch vụ đó. Thêm loại phòng: giường massage, phòng trị liệu, phòng khám.
- **Gói dịch vụ** (Cấu hình → Gói dịch vụ, chỉ chủ sửa): gói nhiều buổi bán trước, một dịch vụ (10 buổi massage) hoặc
  combo (5 massage + 5 trị liệu cổ vai gáy), tối đa 50 buổi; giá gói, hạn dùng (số ngày kể từ ngày mua, hoặc không hạn),
  khách tiết kiệm bao nhiêu so với mua lẻ. Sửa gói chỉ áp dụng cho lần bán sau; ngừng bán thì khách đã mua vẫn dùng tiếp.
- **Bán gói** (Thu ngân → tài khoản khách → "+ Bán gói"; chủ, quản lý, lễ tân): giảm quá 10% cần chủ hoặc quản lý. Gói đã
  bán là một kế hoạch đã được khách đồng ý, mỗi buổi một dòng; giá gói chia cho từng buổi theo giá lẻ của dịch vụ (cộng
  lại đúng bằng giá gói). Vì vậy thu tiền, trả góp, công nợ dùng chung với kế hoạch điều trị: khách trả trước thì là "trả
  trước", mỗi buổi làm xong mới tính vào "đã làm". Thẻ gói hiện còn bao nhiêu buổi từng dịch vụ, hạn dùng; chủ hoặc quản
  lý **gia hạn** được.
- **Dùng buổi khi đặt và hoàn thành lịch**: chọn khách và dịch vụ lúc đặt lịch thì hiện "Khách còn 7/10 buổi trong gói…".
  Bảng chi tiết lịch hẹn hiện gói của khách; lúc **Hoàn thành** có ô "trừ 1 buổi" (đánh sẵn), lịch đó tính đúng giá trị
  một buổi trong gói (doanh thu, hoa hồng KTV theo số này), khách không trả thêm. Kỹ thuật viên tự bấm hoàn thành lịch của
  mình cũng trừ được buổi. Máy chủ kiểm trước khi đổi gì: buổi phải của đúng khách, đúng dịch vụ, chưa dùng, gói chưa hết
  hạn; bị từ chối thì lịch vẫn ở trạng thái đang phục vụ.
- **Lịch làm** (tab "Lịch của tôi"; chủ và quản lý thấy "Lịch nhân viên" và chọn người): tuần hoặc tháng làm việc của một
  nhân viên, mỗi ngày: ca, ngày nghỉ đã duyệt, các lịch hẹn (giờ, dịch vụ, khách, trạng thái); tổng giờ trong ca, giờ có
  khách, % kín lịch. Bấm lịch hẹn để mở ngày đó ở Lịch hẹn. Nhân viên chỉ xem được lịch của mình. Chủ và quản lý xem được
  **cả cơ sở** trên một bảng, tuần đã qua lẫn sắp tới (`GET /team-schedule?branch_id&start_day&days`).
- **Quản lý xếp ca**: ngoài chủ spa, quản lý cũng thêm / hủy ca ở Cấu hình → Xếp ca (quản lý bị giới hạn chi nhánh chỉ
  xếp được nhân viên chi nhánh mình). Các mục Cấu hình khác vẫn chỉ chủ sửa. Mọi lần thêm / hủy ca ghi ở Nhật ký thay đổi.

API: `GET/POST /packages`, `PATCH /packages/{id}`, `POST /finance/packages/sell`,
`GET /finance/customers/{id}/sessions?branch_id&service_id` (buổi còn dùng được), `POST /bookings/{id}/complete` nhận
thêm `plan_item_id`, `PATCH /finance/plans/{id}` nhận `expires_on` (chủ, quản lý), `GET /my-week?start_day&employee_id`.
Migration 0017.

## Có gì trong giai đoạn 8: app khách hàng (PWA)

Khách tự xem dịch vụ, gói của mình và đặt lịch trên điện thoại; lịch vào thẳng hệ thống quản lý.

- **Là gì**: một web app cài được lên màn hình điện thoại (PWA), không cần App Store / Google Play. Trang `app.html`,
  cùng tên miền với phần quản lý. Chủ spa bật ở **Cấu hình → App khách hàng**, lấy link hoặc mã QR (in đặt ở quầy, gửi
  qua Zalo). Khách mở link, chọn "Thêm vào màn hình chính" (iPhone: nút Chia sẻ trong Safari).
- **Đăng nhập**: số điện thoại + mã 6 số qua SMS. Mã chỉ lưu dạng băm, dùng một lần, hết hạn sau 5 phút, khóa sau 5 lần
  nhập sai; mỗi số tối đa 3 mã / 15 phút, 10 mã / ngày; mỗi địa chỉ IP 20 mã / giờ. Phiên của khách là token riêng
  (30 ngày), không mở được gì bên phần quản lý, và token nhân viên không dùng được bên app khách.
- **Đồng ý xử lý dữ liệu** (Nghị định 13/2023): lần đầu khách xác nhận họ tên và phải đồng ý chính sách (bắt buộc);
  đồng ý lưu **thông tin sức khỏe** là mục riêng, không bắt buộc, rút lại được ở Tài khoản. Số điện thoại đã có trong
  hệ thống thì nối vào đúng hồ sơ khách (thấy gói và lịch sử); số mới thì tạo khách mới. Khách đăng xuất trên mọi thiết
  bị hoặc **đóng tài khoản app** (rút đồng ý) ngay trong app; lịch sử thanh toán vẫn giữ theo quy định kế toán.
- **Các màn hình**: *Chào mừng* (lần đầu mở app: tên cơ sở, ba nhóm dịch vụ có hình, "Khám phá dịch vụ" / "Đăng
  nhập") → *Trang chủ* (lịch hẹn sắp tới, nút lớn có hình minh họa cho từng nhóm: Nha khoa, Thẩm mỹ, Massage - Vật lý
  trị liệu, Khám bệnh; gói ưu đãi; gói của bạn; địa chỉ, số điện thoại) → *Nhóm dịch vụ* (gói ưu đãi và dịch vụ lẻ
  của nhóm) → *Chi tiết dịch vụ* (thời gian, giá, giới thiệu, gói có dịch vụ này, "Đặt lịch ngay") hoặc *Chi tiết gói*
  (giá gói, giá lẻ, số buổi, thời hạn, gói gồm những gì). Thanh dưới: Trang chủ, Lịch hẹn, Gói của tôi, Tài khoản.
  Xem dịch vụ và gói không cần đăng nhập; bấm đặt lịch thì app mời đăng nhập rồi quay lại đúng chỗ, mở sẵn bảng chọn
  giờ. Nút quay lại của điện thoại dùng được. Nhóm hiện theo nhóm của dịch vụ trong bảng giá (nha khoa; thẩm mỹ và
  chăm sóc da; massage và trị liệu; khám bệnh); nhóm chưa có dịch vụ thì ẩn. Mô tả dịch vụ lấy từ Cấu hình → Dịch vụ.
  Hình minh họa vẽ bằng SVG trong `web/src/customer/art.jsx` (sau có thể thay bằng ảnh thật của cơ sở).
- **Đặt lịch**: chọn ngày (14 ngày tới), giờ trống thật (cùng bộ xếp lịch với quầy: ca làm, kỹ năng, phòng, máy, không
  trùng lịch), nhân viên hoặc "ai cũng được" (hệ thống tự xếp), ghi chú. Lịch đặt từ app có kênh **App khách**, xác
  nhận luôn, nhân viên thấy ngay ở Lịch hẹn và Lịch của tôi. Khách còn buổi trong gói thì app báo buổi này trừ vào gói;
  việc trừ vẫn làm ở bước Hoàn thành như trước. Mua gói: tại quầy.
- **Hủy, đổi giờ**: khách tự làm trên app đến **trước giờ hẹn 3 tiếng** (chủ spa đổi được mốc này); sau mốc đó app ẩn
  nút và hiện số điện thoại chi nhánh. Mỗi khách giữ tối đa 3 lịch sắp tới (đổi được) để tránh giữ chỗ rồi không đến.
- **SMS**: đặt `SMS_PROVIDER=http`, `SMS_API_URL`, `SMS_API_KEY`, `SMS_BRANDNAME` trong `.env` và sửa
  `spa/services/sms.py` theo định dạng của nhà cung cấp (eSMS, SpeedSMS, Viettel...). Gửi OTP cần đăng ký brandname.
  Khi chưa cài, bản chạy thử hiện mã ngay trên màn hình (chỉ khi `ENVIRONMENT` không phải `production`; bản chính thức
  báo lỗi và không cho đăng nhập).

API khách (`/api/v1/app/...`): `GET /app/spa/{id}`, `GET /app/spa/{id}/catalog`, `POST /app/spa/{id}/otp`,
`POST /app/spa/{id}/otp/verify`, `POST /app/signup`, `GET/PATCH /app/me`, `POST /app/me/logout-all`, `POST /app/me/close`,
`GET /app/me/packages`, `GET /app/me/availability`, `GET/POST /app/me/bookings`, `POST /app/me/bookings/{id}/cancel`,
`POST /app/me/bookings/{id}/reschedule`. Phần quản lý: `GET/PATCH /customer-app/settings`, `POST /customer-app/qr`.
Migration 0018. Icon app vẽ lại bằng `python scripts/make_app_icons.py web/public`.

**Video hướng dẫn cho nhân viên**: `python scripts/record_demo.py` (cần `pip install playwright`,
`python -m playwright install ffmpeg`, Chrome, và hai máy chủ chạy thử với dữ liệu demo) tự bấm qua app như một khách
thật, có chú thích tiếng Việt từng bước và vòng tròn chỗ bấm, rồi ghi ra `docs/video/1-app-khach-hang.mp4` (app trên
điện thoại) và `docs/video/2-phia-nhan-vien.mp4` (lễ tân, kỹ thuật viên, chủ cơ sở thấy lịch đó ở đâu). Lịch đặt trong
video được hủy ở cuối. Đổi giao diện thì chạy lại để có video mới.

## Có gì trong giai đoạn 9: phân việc theo hạng mục

- **Trưởng hạng mục**: chủ spa chọn ở **Cấu hình → Phân việc theo hạng mục** một hay vài người phụ trách mỗi nhóm
  dịch vụ (massage, trị liệu, khám bệnh, chăm sóc da / spa, thẩm mỹ, nha khoa, khác). Trưởng hạng mục có thể là KTV
  hay bác sĩ; họ có thêm tab **Phân việc**, chỉ cho hạng mục mình. Chủ, quản lý, lễ tân thấy mọi hạng mục. Hạng mục
  chưa có trưởng thì quản lý và lễ tân của chi nhánh nhận thay (không có ai thì chủ spa). Thay đổi ghi vào nhật ký.
- **Hàng chờ "Cần chốt người làm"**: khi khách tự đặt (app khách, trợ lý AI chat) và chọn "Ai cũng được", hệ thống vẫn
  tạm xếp người rảnh, ít lịch nhất như trước (lịch không bao giờ treo), đánh dấu lịch **Chờ chốt** và báo trưởng hạng
  mục. Trưởng hạng mục **Giữ** người đó, hoặc **Đổi người…**: danh sách chỉ gồm người làm được dịch vụ, đang trong ca,
  rảnh giờ đó (cùng quy tắc phòng / máy như lúc đặt), kèm số giờ đã có lịch hôm đó. Khách đổi lịch trên app mà hệ
  thống xếp người khác thì lịch quay lại hàng chờ.
- **"Chưa bấm Đã nhận việc"**: lịch trong 24 giờ tới mà người làm chưa xác nhận đã thấy, để nhắc trực tiếp.
- **"Lịch sắp tới và người làm"**: mọi lịch chưa tới giờ của một ngày bất kỳ trong hạng mục mình phụ trách, đổi người ngay
  tại chỗ (`GET /work/queue?branch_id&day`).
- **Thông báo cho nhân viên** (chuông 🔔 trên đầu trang, tự cập nhật 30 giây; cho phép thì máy tính / điện thoại hiện
  thông báo của trình duyệt): người làm được báo khi có lịch mới, đổi giờ, bị chuyển cho người khác, được giao, hoặc
  lịch bị hủy (kèm lý do); không ai bị báo về việc chính mình vừa làm. Trưởng hạng mục được báo lịch cần chốt và khi
  khách tự đổi / hủy trên app. Bấm thông báo mở thẳng lịch đó trên màn Lịch hẹn. Thông báo giữ 60 ngày.
  Thông báo sinh ra ngay trong bộ máy đặt lịch (mỗi sự kiện của lịch), nên lịch đặt từ quầy, AI hay app đều không sót.
- **"Đã nhận việc"**: nút ở **Lịch của tôi** và trong chi tiết lịch (chỉ người làm bấm được). Lịch hẹn hiện ✓ khi đã
  nhận, "Người làm chưa nhận việc" khi chưa. Đổi giờ hay đổi người thì phải nhận lại.
- API: `GET /notifications`, `POST /notifications/read`, `GET /work/me`, `GET /work/queue`,
  `GET /work/bookings/{id}/candidates`, `POST /work/bookings/{id}/assign`, `POST /bookings/{id}/accept`,
  `GET /work/leads`, `PUT /work/leads/{category}` (chỉ chủ spa).
- Migration `0019`: bảng `category_leads`, `staff_notifications`; cột `bookings.needs_assignment`, `bookings.accepted_at`.
- Chưa có: thông báo đẩy khi trình duyệt đã đóng (Web Push) và tin Zalo cho nhân viên; hiện cần mở trang quản lý
  (có thể để một tab trên điện thoại).

## Có gì trong giai đoạn 10: tính lương

Tab **Lương** (chủ spa, kế toán; quản lý không thấy vì lương là thông tin riêng) ghép bảng lương tháng từ dữ liệu sẵn có.

- **Mức lương nhân viên**: lương tháng (chia theo số công chuẩn, mặc định 26), lương theo giờ, hoặc không lương (cộng tác
  viên, chỉ hoa hồng); phụ cấp cố định mỗi tháng; lương đóng BHXH (0 = không đóng); cách khấu trừ thuế TNCN (lũy tiến
  cho hợp đồng từ 3 tháng, 10% cho thời vụ / CTV, hoặc không khấu trừ khi có cam kết 08); số người phụ thuộc. Lưu ở bảng
  riêng `employee_pay`, không nằm trong hồ sơ nhân viên mà nhiều vai trò đọc được. Mọi lần đổi ghi Nhật ký thay đổi, chỉ
  chủ spa xem.
- **Công**: ngày có chấm vào (ứng dụng hoặc máy chấm công) + ngày phép năm / việc riêng có lương đã duyệt + ngày lễ (Cài
  đặt tính lương, Điều 112). Nghỉ ốm do BHXH trả và nghỉ không lương không tính. Lương tháng tính tối đa đủ tháng; công
  vượt chuẩn và đi làm ngày lễ được cảnh báo để trả thêm (nhập vào Thưởng). Lương theo giờ lấy giờ chấm vào – chấm ra.
  **Đi trễ chỉ hiện để theo dõi, không trừ lương** (Điều 127 cấm phạt tiền, cắt lương).
- **Thu nhập**: lương theo công + phụ cấp + hoa hồng của tháng + thưởng / phụ cấp thêm nhập tay.
- **Khấu trừ**: BHXH 8%, BHYT 1,5%, BHTN 1% trên lương đóng BHXH (tới mức trần); không đóng tháng có từ 14 ngày nghỉ ốm /
  không lương. Thuế TNCN theo biểu 5 bậc (5% – 35%) sau giảm trừ gia cảnh 15,5 triệu + 6,2 triệu mỗi người phụ thuộc,
  hoặc 10% cho thu nhập từ 2 triệu (thời vụ). Rồi trừ khoản khấu trừ (bồi thường thiệt hại, Điều 129) và tạm ứng.
  Phần công ty đóng (21,5%) hiện riêng để biết chi phí thật.
- **Cài đặt tính lương**: số công chuẩn, số giờ một ngày, mức trần đóng bảo hiểm, giảm trừ gia cảnh, ngưỡng khấu trừ
  10%, danh sách ngày lễ. Đặt sẵn theo mức năm 2026; khi nhà nước đổi mức thì kế toán sửa tại đây, không cần cập nhật
  phần mềm.
- **Chốt bảng lương** khi tháng đã hết, hoa hồng tháng đó đã chốt và mọi người đều có mức lương: phiếu lương đóng băng,
  nhân viên xem được phiếu của mình ở tab **Phiếu lương**. Chủ spa mở lại được (nếu chưa ghi chi). **Ghi chi phí
  lương** tạo một phiếu chi loại "lương" trong Kho & chi: lương + BHXH công ty đóng, không gồm hoa hồng (Lãi lỗ đã trừ
  hoa hồng theo từng dịch vụ). Tải CSV để chuyển khoản hoặc gửi kế toán.
- API: `GET/PUT /payroll/settings`, `GET /payroll/pay`, `PUT /payroll/pay/{employee_id}`, `GET /payroll?branch_id&month`,
  `POST /payroll/adjustments`, `DELETE /payroll/adjustments/{id}`, `POST /payroll/close`, `POST /payroll/reopen` (chủ),
  `POST /payroll/expense`, `GET /payroll/mine`. Migration `0020`.
- Chưa có: phụ cấp miễn thuế (ăn trưa, đồng phục…; hiện tính như thu nhập chịu thuế), tăng ca tự động 150% / 200% / 300%,
  nghỉ nửa ngày, quyết toán thuế năm, tờ khai BHXH (D02) và chuyển khoản lương hàng loạt. Các mức luật định nên được kế
  toán đối chiếu trước lần chốt lương đầu tiên.

## Có gì trong giai đoạn 11: tin nhắn nội bộ và tài liệu

Giống Google Chat và Google Drive nhưng nằm ngay trong hệ thống, dùng chung tài khoản và phân quyền. Hai nút **💬 Tin
nhắn** và **📁 Tài liệu** ở thanh trên cùng, mọi tài khoản đều có.

- **Tin nhắn**: nhắn riêng với bất kỳ ai có tài khoản, hoặc tạo nhóm (nhóm theo bộ phận, theo ca…). Gửi tệp đính kèm
  (bấm 📎 hoặc kéo thả, tối đa 25 MB), thu hồi tin của mình, "Đã xem" trong trò chuyện riêng. Người tạo nhóm là quản trị:
  đổi tên, thêm, mời ra, cho người khác làm quản trị; ai cũng rời nhóm được (người quản trị cuối rời thì nhóm tự chuyển
  quyền cho người khác). Số tin chưa đọc hiện trên nút Tin nhắn; tin mới tự hiện sau vài giây.
- **Thông báo đẩy** (Web Push): trong Tin nhắn bấm **🔔 Thông báo tin nhắn trên máy này → Bật**, trình duyệt hỏi quyền,
  rồi **Gửi thử**. Từ đó có tin mới là máy tính / điện thoại hiện thông báo (người gửi, nhóm, vài chữ đầu tin), kể cả khi
  đã đóng trang quản lý, miễn trình duyệt còn chạy; bấm vào là mở đúng cuộc trò chuyện. Đang mở đúng cuộc trò chuyện đó
  thì không hiện thêm. Mỗi máy bật riêng; đăng xuất thì máy đó tự tắt (máy dùng chung không nhận tin của người trước).
  Chạy theo chuẩn Web Push (RFC 8291 mã hóa, RFC 8292 VAPID), không cần tài khoản Firebase hay dịch vụ ngoài: dịch vụ đẩy
  của trình duyệt (Google, Mozilla, Microsoft, Apple) chỉ chuyển bản đã mã hóa. Máy chủ chỉ gửi tới địa chỉ của các dịch
  vụ đẩy đó. Cần HTTPS (hoặc `localhost` khi demo); iPhone cần iOS 16.4+ và thêm trang vào Màn hình chính. Khóa ký
  `VAPID_PRIVATE_KEY` (để trống thì tự tạo ở `storage/vapid_private.pem`, không đưa lên Git); `VAPID_SUBJECT` là email
  hoặc trang web để dịch vụ đẩy liên hệ khi có sự cố.
- **Chỉ người trong cuộc trò chuyện đọc được**, kể cả chủ spa cũng không có "cửa sau" xem chat của người khác: tin nhắn
  nội bộ là dữ liệu cá nhân (Nghị định 13/2023). Tệp gửi trong chat chỉ thành viên tải được.
- **Tài liệu chung**: thư mục cấp trên cùng do chủ spa, quản lý hoặc kế toán tạo; người tạo (và chủ spa) bấm **Ai được
  xem** để chia sẻ cho mọi người, một vai trò, hoặc từng người, với quyền **Chỉ xem** hoặc **Xem và sửa**. Quyền áp dụng
  cho mọi thư mục con và tệp bên trong. Chủ spa thấy và sửa mọi thư mục chung. Người không có quyền thì không thấy thư
  mục đó tồn tại.
- **Tài liệu của tôi**: chỉ chủ tài khoản thấy (chứng chỉ, giấy tờ cá nhân).
- Tìm tệp theo tên trong mọi chỗ mình được xem; **Thùng rác** khôi phục được trong 30 ngày, sau đó tệp bị xóa hẳn khỏi
  máy chủ. Xóa thư mục thì thư mục phải trống.
- An toàn tệp: máy chủ tự xác định loại tệp theo tên (không tin trình duyệt gửi lên), từ chối tệp chạy được và trang web
  (.exe, .bat, .ps1, .js, .html, .svg…), tải về luôn dưới dạng tệp đính kèm; chỉ ảnh, PDF và văn bản thường mới xem
  trước được. Mỗi tệp tối đa `DRIVE_MAX_FILE_MB` (25), cả spa tối đa `DRIVE_QUOTA_MB` (5000).
- Tệp lưu trong `DRIVE_DIR` (`storage/drive/<spa>/<mã tệp>`). **Sao lưu**: `scripts/backup.py` giờ mã hóa luôn từng tệp
  tài liệu vào `BACKUP_DIR/drive/` (chỉ thêm tệp mới mỗi lần, cùng khóa `BACKUP_ENCRYPTION_KEY`, chép sang nơi thứ hai
  nếu có); khôi phục bằng `python scripts/backup.py --restore-drive <thư mục>` rồi trỏ `DRIVE_DIR` vào đó.
- API: `GET /chat/rooms`, `GET /chat/unread`, `GET /chat/people`, `POST /chat/direct/{user_id}`, `POST /chat/groups`,
  `PATCH /chat/rooms/{id}`, `POST /chat/rooms/{id}/leave`, `GET|POST /chat/rooms/{id}/messages`,
  `POST /chat/rooms/{id}/files?name=`, `DELETE /chat/messages/{id}`; `GET /drive?space=shared|mine&folder_id=`,
  `GET /drive/search`, `GET /drive/usage`, `GET /drive/trash`, `POST /drive/folders`, `PATCH|DELETE /drive/folders/{id}`,
  `GET|PUT /drive/folders/{id}/access`, `POST /drive/files?space&folder_id&name` (thân yêu cầu là tệp),
  `GET /drive/files/{id}/content`, `PATCH|DELETE /drive/files/{id}`, `POST /drive/files/{id}/restore`; thông báo đẩy:
  `GET /push`, `POST /push/subscriptions`, `POST /push/unsubscribe`, `POST /push/test`. Migration `0021`, `0022`.
- Chưa có: soạn thảo tài liệu cùng lúc như Google Docs (mở tệp Word/Excel bằng ứng dụng trên máy), lịch sử phiên bản
  tệp, gọi thoại / video, nhắc tên `@` trong nhóm, tắt thông báo riêng từng nhóm; thông báo đẩy mới có cho tin nhắn,
  chưa có cho lịch hẹn (chuông 🔔 vẫn chỉ báo khi trang đang mở).

## Có gì trong giai đoạn 12: hồ sơ khách hàng 360° và khách tiềm năng

Tab **Khách hàng** (chủ spa, quản lý, lễ tân, telesale, marketing, bác sĩ). Kỹ thuật viên không có tab này mà mở hồ sơ
khách từ lịch hẹn của mình (bảng chi tiết lịch → **Hồ sơ khách**).

- **Danh sách khách**: tìm theo tên, số điện thoại, email; lọc theo giai đoạn, mức độ, người phụ trách, nguồn, "cần gọi
  lại hôm nay". Bốn ô trên cùng: số khách cần gọi lại hôm nay (của tôi / tất cả), khách nóng, khách chưa có người phụ
  trách, khách mới 7 ngày qua; bấm vào ô là lọc luôn.
- **Giai đoạn khách tiềm năng**: Mới → Đã liên hệ → Đang tư vấn → Đã hẹn → Đã thành khách, hoặc Không thành (bắt buộc ghi
  lý do). Hệ thống tự chuyển: ghi một cuộc gọi / tin nhắn / buổi gặp thì "Mới" thành "Đã liên hệ"; khách đặt lịch (đã
  xác nhận) thì thành "Đã hẹn", kể cả khách từng "Không thành"; làm xong dịch vụ thì thành "Đã thành khách". Khi nâng cấp,
  khách cũ được xếp theo lịch hẹn đã có.
- **Người phụ trách và hẹn gọi lại**: giao khách cho lễ tân, telesale, marketing, quản lý; đặt giờ gọi lại (nút nhanh:
  mai, 3 ngày, 1 tuần). Quá hạn hoặc đến hạn trong ngày thì hiện đỏ.
- **Khách nóng / ấm / lạnh**: tính bằng quy tắc rõ ràng, không cần AI, và luôn ghi **vì sao** (di chuột vào nhãn hoặc xem
  trong hồ sơ): có lịch hẹn sắp tới (+40), vừa nhắn tin trong 2 ngày (+35) hoặc trong tuần (+20), nghe máy trong tuần
  (+15), vừa trao đổi với nhân viên trong 2 ngày (+15), đang tư vấn (+15), đã ghi dịch vụ quan tâm (+10), người quen giới
  thiệu (+10), không tương tác hơn 30 ngày (−20). Từ 50 là nóng, 25 là ấm. Khách yêu cầu không liên hệ luôn là lạnh.
- **Hồ sơ một khách**: thông tin, số lần đến, đã chi, lịch sắp tới, đồng ý nhận tin; ô ghi nhanh (gọi điện, nhắn tin, gặp
  trực tiếp, ghi chú, kèm hẹn gọi lại); **dòng thời gian** gom mọi thứ theo thứ tự mới nhất: lịch hẹn, hội thoại chat
  (bấm mở trong Hộp thư), cuộc gọi tổng đài (thời lượng, điểm chấm), thanh toán và hoàn tiền, kế hoạch điều trị, nhắc tái
  khám, đánh giá sau dịch vụ, ghi chú, đổi giai đoạn, đổi người phụ trách (ai làm, lúc nào).
- **Hồ sơ dịch vụ** (tình trạng, đã làm, dặn dò, ảnh trước/sau, phim X-quang dạng ảnh hoặc PDF), loại nha khoa, thẩm mỹ,
  vật lý trị liệu:
  - chỉ ghi được khi khách **đồng ý lưu thông tin sức khỏe** (Nghị định 13/2023), ghi nhận tại quầy hoặc trong app khách;
    khách rút lại thì không ghi thêm được;
  - **ai xem**: chủ spa, quản lý, bác sĩ, và kỹ thuật viên **đã làm cho khách đó**. Lễ tân, telesale, marketing, kế toán
    không thấy (cả trên dòng thời gian);
  - **ai ghi**: chủ spa, bác sĩ, kỹ thuật viên đã làm cho khách;
  - nội dung được **mã hóa trong cơ sở dữ liệu** (cùng khóa `DATA_ENCRYPTION_KEYS` với các bí mật khác; script xoay khóa
    xử lý luôn); ảnh / PDF lưu trong `DRIVE_DIR` và được `scripts/backup.py` sao lưu mã hóa như tài liệu;
  - người ghi sửa và thêm ảnh được trong **24 giờ**, sau đó hồ sơ khóa lại, muốn đính chính thì ghi hồ sơ mới (giữ được
    lịch sử như hồ sơ bệnh án giấy).
- **Kỹ thuật viên** mở hồ sơ khách mình đã làm: thấy lịch hẹn, đánh giá, ghi chú và hồ sơ dịch vụ; **không** thấy số điện
  thoại (che giữa), thanh toán, chat, cuộc gọi, giai đoạn khách tiềm năng.
- **Hiệu quả theo nguồn** (Khách hàng → Hiệu quả theo nguồn): với khách **mới** trong khoảng ngày chọn, từng nguồn
  (Facebook, TikTok, Zalo, Google, website, người quen…) có bao nhiêu khách, bao nhiêu % đặt lịch, % đến làm, bao nhiêu
  không thành, doanh thu đến nay và doanh thu trung bình mỗi khách mới; thêm danh sách lý do không thành hay gặp nhất.
- API: `GET /crm/customers` (`q`, `stage` = `open` hoặc một giai đoạn, `assigned` = `me` / `none` / id, `source`,
  `temperature`, `follow_up=due`), `GET /crm/pipeline`, `GET /crm/assignees`, `GET /crm/customers/{id}`,
  `PATCH /crm/customers/{id}/lead`, `POST /crm/customers/{id}/notes`, `GET /crm/customers/{id}/timeline`,
  `GET|POST /crm/customers/{id}/records`, `PATCH /crm/records/{id}`, `POST /crm/records/{id}/files?name=`,
  `GET /crm/record-files/{id}/content`, `GET /crm/reports/sources?start&end`. Migration `0023`.
- Dữ liệu demo (`scripts/seed_crm.py`, `seed_demo.py` gọi luôn): 10 khách tiềm năng từ nhiều nguồn ở đủ giai đoạn, ghi
  chú cuộc gọi, tài khoản bác sĩ `bacsi@spa.demo` và hồ sơ dịch vụ nha khoa, chăm sóc da.
- Chưa có: chữ ký điện tử trên phiếu đồng ý, nhập khách hàng loạt từ Excel, gộp hai hồ sơ trùng, tự chia khách mới đều
  cho telesale. (Sơ đồ răng và phiếu theo ngành: giai đoạn 13.)

## Có gì trong giai đoạn 13: phiếu theo ngành (sơ đồ răng, thang đau, tình trạng da) và ảnh trước / sau

Mỗi hồ sơ dịch vụ có thêm một **phiếu** theo ngành của nó, bấm chọn thay vì gõ chữ, để lần sau và người khác đọc được
ngay và để thấy tiến triển qua các buổi. Phiếu là thông tin sức khỏe: lưu mã hóa cùng hồ sơ (cột `service_records.chart`,
JSON, có trong `SECRET_COLUMNS`), cùng người đọc, cùng luật sửa 24 giờ như hồ sơ.

- **Nha khoa – sơ đồ răng**: 32 răng vĩnh viễn theo số FDI (11–48) và 20 răng sữa (51–85). Mỗi răng: tình trạng (bình
  thường, sâu, đã trám, đã chữa tủy, bọc sứ, mặt dán sứ, cầu răng, implant, mất răng, cần nhổ, theo dõi), các mặt răng
  (M gần, O nhai, D xa, B ngoài, L trong) và ghi chú. Một lần khám chỉ ghi các răng có thay đổi; **sơ đồ hiện tại** của
  khách là tình trạng mới nhất của từng răng qua mọi lần khám (kèm ngày ghi và số lần). Mỗi răng có màu **và** chữ viết
  tắt nên đọc được khi in đen trắng hoặc với người mù màu; có thêm dạng bảng.
- **Trị liệu – thang đau**: đau trước và sau buổi (0–10), vùng làm (đầu, cổ, vai, lưng trên, thắt lưng, tay, hông, đùi,
  gối, bắp chân, bàn chân…), lực (nhẹ / vừa / mạnh). Tab **Sơ đồ & biểu đồ** vẽ đường đau trước / sau qua các buổi (một
  trục 0–10, rê chuột xem từng buổi) và đếm vùng hay làm.
- **Thẩm mỹ – tình trạng da**: loại da, thang Fitzpatrick (I–VI, dùng để chọn mức laser / peel), mức độ từng vấn đề 1–5
  (mụn, nám / tàn nhang, nếp nhăn, lỗ chân lông, đỏ / kích ứng, sẹo, thiếu nước, chảy xệ); bảng so qua các lần.
- **Ảnh trước / sau**: mọi ảnh trong các hồ sơ của khách, chọn hai ảnh đặt cạnh nhau.
- Máy chủ kiểm tra phiếu theo đúng ngành của hồ sơ (`spa/services/charts.py`): số răng, tình trạng, mặt răng, thang
  điểm, vùng, mức độ; phiếu sai báo `record_chart`. Danh sách lựa chọn lấy từ `GET /crm/chart-options` nên màn hình
  và máy chủ dùng chung một danh sách.
- API: `POST /crm/customers/{id}/records` và `PATCH /crm/records/{id}` nhận thêm `chart`;
  `GET /crm/customers/{id}/charts` (sơ đồ răng hiện tại, các buổi trị liệu, các lần soi da, ảnh); `GET /crm/chart-options`.
  Dòng thời gian trả thêm `record_category` cho từng lịch hẹn để màn hình ghi hồ sơ biết hiện phiếu nào. Migration `0024`.
- Dữ liệu demo: BS. Minh có 3 lần khám răng có sơ đồ, Hoa có 2 buổi chăm sóc da có phiếu và ảnh trước / sau, Mai có 4
  buổi trị liệu cổ vai gáy có thang đau. Kịch bản H trong `docs/HUONG_DAN_DEMO.md`.
- Chưa có: phác đồ điều trị theo từng răng (nối với kế hoạch điều trị và báo giá), vẽ / ghi chú lên ảnh, xem phim X-quang
  DICOM, sơ đồ cơ thể dạng hình vẽ, mẫu phiếu do spa tự tạo thêm.

## Có gì trong đợt hoàn thiện theo test nghiệm thu Điều 2–17 (25/12/2026)

Kết quả từng test case: `docs/KET_QUA_TEST_CASE_2026-12-25.xlsx` (tệp nội bộ, không đưa lên GitHub). Demo trên Mac: `sh scripts/demo.sh --reset`.
Migration `0036`, sau `0035_contract_features`.

Đợt này và đợt "theo hợp đồng" (mục kế tiếp) làm song song ở hai nơi rồi gộp lại. Chỗ trùng nhau đã chọn như sau:

- **Giờ mở cửa**: một định dạng, nhiều khung giờ mỗi ngày (`hours.py`); chặn lịch, chat, `/site` và `/l/` đều dùng chung. **Thương hiệu** nằm ở công ty.
- **Trợ lý nội bộ**: một trợ lý (`assistant.py`); phần tài liệu lấy từ `assistant_documents.py` theo quyền người hỏi, không gửi tài liệu ra ngoài.
- **Nội dung**: *Kho nội dung* (`marketing.py`, `content_items`) cho bài đăng mạng xã hội theo chiến dịch; *Bài trên web* (`site_articles.py`,
  `site_articles`) cho bài hai cấp duyệt và bản dịch hiện ở `/site`. Chung quyền `marketing.*`.
- **Bình luận Fanpage**: vào Hộp thư để trả lời và vào Marketing → Bình luận để theo dõi; trả lời ở Hộp thư thì bình luận tự đóng.
- **Chia khách, báo quá hạn**: *Tự động hóa* làm việc đơn giản; khi bật mục tương ứng ở *Chăm sóc tự động* thì phần đó nhường lại, không báo hai lần.

- **Hóa đơn tự động** (`spa/services/auto_invoices.py`): lập, đánh số, ký, gửi khi khách trả đủ hoặc khi làm xong, và hóa đơn tổng mỗi tối.
  Chạy ngay sau khi thu tiền; tác vụ nền quét lại nên không sót. Mỗi dịch vụ chỉ vào một hóa đơn; lỗi ký không chặn việc thu tiền, được
  ghi nhật ký và báo chủ spa, kế toán. Mặc định tắt. Cổng gửi mới `api`: POST XML tới địa chỉ cấu hình (`Authorization: Bearer`,
  `Idempotency-Key`), nhận `{"status": "accepted|rejected|pending", "code", "error_code", "message"}`, tự gửi lại. Đây là khuôn chung:
  **phải chỉnh theo tài liệu kỹ thuật của nơi nhận** trước khi gửi thật.
- **Tự động hóa** (`automation.py`): tạm dừng từng quy trình, chạy ngay, nhật ký, gửi lại tin lỗi, chia khách mới, cảnh báo và chuyển khách quá hạn gọi lại.
- **Trang web và form** (`site.py`, `web_leads.py`): `/site/<mã spa>`, 5 ngôn ngữ, chống gửi lặp và rác. **Nguồn khách và chi phí** (`source_report.py`), **bài trên web hai
  cấp duyệt và bản dịch** (`site_articles.py`), **nghiệm thu, lỗi, yêu cầu thay đổi, bàn giao, sự cố** (`tickets.py`).
- **Trợ lý chat không cần khóa AI** (`spa/ai/rules.py`, `LLM_PROVIDER=rules`): dùng chung công cụ đặt lịch và lớp chặn với trợ lý dùng mô hình; đạt 33/33 hội thoại
  của `evals/chat_agent` (`tests/test_chat_rules.py`). Chuyển nhân viên thì báo chuông; ngoài giờ không hứa "chờ ít phút".
- **Bình luận Fanpage** trả lời dưới bình luận; **tóm tắt cuộc gọi** không cần AI (`call_notes.py`, chỉ trích nguyên câu); **trang chính sách** `/site/<mã>/policy`
  lấy bài đã duyệt ở kênh "Chính sách"; nhật ký tải và xóa tệp dùng chung.
- **Tài liệu cho trợ lý nội bộ** (`assistant_documents.py`): chỉ đọc tài liệu người hỏi được mở; bài tri thức có ngày hiệu lực, phiên bản, đối tượng.
- **Tình trạng hệ thống** (`system_status.py`), đo tải `scripts/load_test.py`.
- **Cơ sở**: giờ mở cửa (chặn lịch ngoài giờ), xóa mềm và phục hồi. **Quyền mới**: `staff.manage` (mặc định tắt), `customers.everyone`
  (mặc định chỉ quản lý; xem "Ai thấy khách nào"), `customers.money` (thu ngân, kế toán, kế toán trưởng), `stock.value`, `automation.manage`, `tickets.*`.
- **Đã sửa**: migration cũ không chạy trên PostgreSQL; `docker-compose.prod.yml`: Caddy không khởi động khi để trống `ACME_EMAIL`, sao lưu ban đêm ghi vào ổ chỉ đọc nên luôn lỗi (nay dùng volume `spa_backups`, đổi bằng `BACKUP_HOST_DIR`); Khách 360 không lọc theo chi nhánh và hiện cả khách đã xóa; không lưu được cổng hóa đơn "sandbox";
  tin nhắn mất khi token kênh hết hạn (nay giữ lại chờ token mới).
## Có gì trong đợt bổ sung theo hợp đồng (Điều 2 đến 10, tháng 12/2026)

Hồ sơ bàn giao theo từng điều khoản: [docs/README.md](docs/README.md). Migration `0035_contract_features` (chỉ thêm bảng và cột).

- **Điều hành** (`services/dashboard.py`, `kpi.py`, `exports.py`): chỉ số theo ngày / tuần / tháng / kỳ, lọc theo công ty, cơ sở, bộ
  phận, nguồn, dịch vụ; bấm vào số để xem danh sách tạo ra nó; chỉ tiêu KPI chỉ tính khi chủ spa duyệt; cách tính chỉ số nằm ở
  `METRICS`, đổi công thức thì phải duyệt lại; xuất CSV theo quyền.
- **Công ty, thương hiệu, giờ mở cửa** (`companies.py`): nhiều công ty trong một hệ thống, mỗi cơ sở thuộc một công ty.
- **Duyệt giảm giá** (`finance.py`): giảm quá mức cho phép thì chờ quản lý duyệt, giá giữ nguyên tới lúc đó.
- **Chăm sóc tự động** (`care.py`, `guides.py`): chia khách theo quy tắc, tạo việc, báo quá hạn, chuyển cấp, khách có nguy cơ bị bỏ
  sót, thang điểm tự đặt, kịch bản cuộc gọi. **Mặc định tắt**, chủ spa bật ở Cấu hình; chạy trong `python -m spa.jobs`. Khách yêu
  cầu ngừng liên hệ bị loại khỏi mọi danh sách.
- **Marketing** (`marketing.py`, `landing.py`): kế hoạch truyền thông có duyệt, nội dung 12 bước và 7 trạng thái, bác sĩ kiểm duyệt nội
  dung y khoa, lịch đăng, bình luận fanpage, trang đăng ký công khai `/l/<địa chỉ>` đổ đơn thẳng vào danh sách khách.
- **Trợ lý nội bộ** (`assistant.py`): trả lời bằng chính các báo cáo người hỏi được xem, có nguồn; mặc định không gửi gì ra ngoài.
- **Truy cập dữ liệu** (`security.py`): ghi ai mở hồ sơ, tệp, công nợ, xuất danh sách; báo chủ spa khi bất thường.
- **Sao lưu** giờ gồm cả phim, ảnh, cam kết của hồ sơ điều trị (`RECORD_FILES_DIR`).

## Phân quyền

Hệ thống có **một tài khoản chủ spa**: tài khoản tạo lúc cài đặt (`/setup/bootstrap`, chỉ chạy được khi cơ sở dữ liệu trống).
Không ai tạo thêm hay đổi tài khoản khác thành chủ được (mã lỗi `single_owner`), kể cả chính chủ; tài khoản chủ không sửa
được qua màn hình tài khoản.

**Mọi thay đổi trong Cấu hình chỉ chủ spa làm được** (mã lỗi `settings_owner_only`, chặn ở API chứ không chỉ ẩn nút), trừ
**Xếp ca**: quản lý cũng thêm / hủy ca được, nhưng chỉ cho nhân viên của chi nhánh mình nếu tài khoản bị giới hạn chi nhánh.
bảng giá và dịch vụ, phòng & máy, nhân viên (hồ sơ, kỹ năng, chứng chỉ), tài khoản đăng nhập, chi nhánh và tên spa,
kênh chat & ZNS, tri thức cho AI, mức hoa hồng, tổng đài (kết nối, gán mã nhân viên, kịch bản chấm), máy chấm công (thêm
máy, gán mã), giờ gửi và gửi thử báo cáo hằng ngày. Quản lý vẫn **xem** được toàn bộ Cấu hình (có dòng báo "Bạn đang xem cấu hình") và Nhật ký thay đổi.

| Vai trò | Làm được |
|---|---|
| Chủ spa | Mọi thứ, gồm sửa Cấu hình, mở lại tháng hoa hồng và bảng lương đã chốt |
| Quản lý | Hộp thư, lịch hẹn, khách hàng, thu tiền, chấm công (kể cả chấm hộ, trang Chấm công, tải file từ máy chấm công), duyệt nghỉ phép, báo cáo, xem cuộc gọi của chi nhánh và bấm "Chấm lại", chốt tháng hoa hồng, xem lãi lỗ, hóa đơn và báo cáo thuế, nhận báo cáo hằng ngày qua Zalo (quản lý toàn hệ thống); **xem** Cấu hình. Quản lý gắn một chi nhánh chỉ thấy chi nhánh đó |
| Lễ tân | Hộp thư, lịch hẹn, khách hàng, thu tiền, lập kế hoạch điều trị, chốt két, công nợ; lập và ký hóa đơn cho khách, hóa đơn tổng cuối ngày (không thay thế / điều chỉnh); nhắc tái khám; nhập hàng, xuất dùng, gửi labo, chi tiền mặt việc nhỏ từ két; cuộc gọi, hoa hồng và đơn nghỉ phép của mình |
| Telesale | Hộp thư, lịch hẹn, khách hàng; nhắc tái khám (gọi, gửi ZNS); cuộc gọi, hoa hồng và đơn nghỉ phép của mình |
| Kỹ thuật viên, bác sĩ, phụ tá | Cột lịch, hoa hồng và đơn nghỉ phép của mình; lập kế hoạch điều trị, đánh dấu đã làm và chọn seri implant (không thu tiền); xem kho, định mức, gửi và nhận labo; không thấy số điện thoại khách |
| Kế toán | Báo cáo, thu tiền, chốt két, công nợ, hoa hồng của mọi người (xem, chốt tháng); sổ chi, chi cố định, nhà cung cấp, nhập kho, kiểm kê, hủy hàng; lãi lỗ; hóa đơn (lập, ký, thay thế, điều chỉnh, ghi mã cơ quan thuế) và báo cáo thuế; tính lương (mức lương, thưởng / tạm ứng, chốt bảng lương, ghi chi lương) |
| Marketing | Chiến dịch, nội dung, trang đăng ký, bình luận fanpage; báo cáo (gồm đánh giá của khách, không thấy SĐT khách cần gọi lại). Trước đây được sửa Tri thức cho AI; nay phần đó cũng chỉ chủ sửa |

Muốn giao lại quyền chủ (bán spa, đổi người phụ trách): hiện chưa có trên giao diện, làm bằng script có kiểm soát.

**Phân quyền chỉnh được** (Cấu hình → Phân quyền, chủ sửa, quản lý xem): bảng vai trò × quyền cho khách hàng (xem, thêm/sửa,
giao khách và đổi chi nhánh của khách, xem SĐT/email/ngày sinh/ghi chú, tải CSV, thấy khách mọi chi nhánh) và tải báo cáo ra
file, hồ sơ dịch vụ (xem, ghi, quyết định chuyên môn, tệp đính kèm). Mặc định như bảng trên; chỉ phần khác mặc định được lưu (`role_permissions`) và ghi vào Nhật ký thay đổi. Máy chủ
kiểm tra ở mọi request, kể cả gọi thẳng `/customers/export` (mã lỗi `permission_denied`); `/auth/me` trả danh sách quyền để
giao diện ẩn nút. Vai trò **Phụ tá** (`assistant`) mặc định chỉ xem khách.

- **Phạm vi chi nhánh**: tài khoản gắn một chi nhánh chỉ thấy khách của chi nhánh đó, khách chưa có chi nhánh và khách
  được giao cho mình; khách chi nhánh khác trả 404 như không tồn tại. Tìm đúng cả số điện thoại vẫn ra khách chi nhánh khác
  (khách cũ đặt lịch ở chi nhánh mới) nhưng số bị che.
- **Đổi chi nhánh, khóa tài khoản** có hiệu lực ngay ở request tiếp theo với cùng token (vai trò, chi nhánh đọc lại mỗi
  request). Tài khoản bị khóa không đăng nhập được, nhận cùng thông báo như sai mật khẩu; lịch sử thao tác giữ nguyên.

## Giao diện quản lý

| Màn hình | Làm được gì |
|---|---|
| **Hộp thư** | Hội thoại Messenger / Zalo / web chat; tab "Cần xử lý" (kèm số đếm) gom các ca AI chuyển người, có lý do (y khoa, khiếu nại, khách muốn gặp người…). Xem hội thoại, xem **AI đã làm gì** ở từng câu (tra giá, tìm giờ, giữ chỗ, bị guardrail chặn), nhận xử lý / trả lời / trả lại cho AI / đóng, xem lịch AI đã đặt. Tự cập nhật mỗi vài giây. |
| **Lịch hẹn** | Lưới theo ngày, mỗi cột một KTV/bác sĩ: ca làm (nền trắng) và ngoài ca (gạch chéo), lịch hẹn theo màu trạng thái, thời gian dọn phòng, vạch giờ hiện tại, **% lấp lịch** từng người, tổng lịch / đã đến / doanh thu dự kiến trong ngày. Bấm giờ trống để đặt lịch (gợi ý giờ còn trống, tìm hoặc tạo khách); bấm lịch để xác nhận, check-in, hoàn thành, báo không đến, hủy. **Kéo lịch** sang giờ khác hoặc cột người khác để đổi lịch (khung xanh/đỏ báo trước có trong ca và có được giao dịch vụ không; hỏi lại trước khi lưu, máy chủ kiểm lại phòng/máy, lịch khác của khách và việc người khác vừa sửa), hoặc nút **Đổi lịch** để chuyển sang ngày khác. Tin nhắc ZNS đã xếp hàng theo giờ cũ sẽ không gửi; tin mới gửi theo giờ mới. Lịch do AI đặt có nhãn **AI** và link sang hội thoại. |
| **Thu ngân** | **Hôm nay**: tiền thu thực tế theo hình thức, dịch vụ đã làm trong ngày và chênh lệch (khách trả trước / còn nợ), danh sách phiếu (in lại, đối soát, hủy). **Chốt két**: két phải có, nhập số đếm được và để lại, lịch sử các lần chốt kèm lệch. **Công nợ**: khách còn nợ, quá hạn, kỳ tới, lần trả gần nhất; khách trả trước. **Khách & kế hoạch**: tài khoản từng khách (còn nợ, kế hoạch, lịch trả góp, lịch sử tiền), thu tiền, hoàn tiền, lập báo giá, **bán gói** (thẻ gói: còn bao nhiêu buổi, hạn dùng, gia hạn). Từ lịch hẹn bấm sang tài khoản khách. Bác sĩ, KTV thấy tab này dưới tên "Kế hoạch điều trị". Tài khoản khách có thêm implant đã cắm (seri) và đơn labo. |
| **Hồ sơ** | Hồ sơ dịch vụ theo mô hình nha khoa / thẩm mỹ / vật lý trị liệu: thông tin theo mô hình (trường chuyên môn chỉ bác sĩ ghi), lịch sử có ký tên, chuyển người phụ trách, tệp đính kèm (chỉ người có quyền mở), hẹn tái khám và danh sách tái khám 7 ngày tới. |
| **Kho & chi** | **Tồn kho**: giá trị tồn, sắp hết, âm kho, lô hết hạn; từng vật tư: tồn, dùng 30 ngày, đủ dùng bao nhiêu ngày, các lô (truy xuất, hủy hàng); xuất dùng, kiểm kê; xuất nhập gần đây. **Nhập hàng**: phiếu nhập theo tháng, hủy phiếu chưa dùng. **Định mức**: vật tư mỗi dịch vụ, giá vốn vật tư và % giá bán (chủ sửa). **Labo**: đơn đang ở labo, đã về chờ lắp, trễ hẹn; làm lại. **Sổ chi**: chi phí, trả nhà cung cấp, theo khoản; chi cố định tháng này; danh sách phiếu chi. **Nhà cung cấp**: đã mua, đã trả, còn nợ, chi tiết, trả tiền. Bác sĩ, KTV thấy "Kho & labo" (tồn kho, định mức, labo). Màn Chốt két có nút "Chi tiền mặt từ két". |
| **Lãi lỗ** | Chủ, quản lý, kế toán: doanh thu (việc đã làm), lãi gộp, chi phí, lãi ròng so với kỳ trước; thẻ "Cần xem lại" với nguyên nhân và việc nên làm; báo cáo lãi lỗ; biểu đồ 6 tháng; bảng theo dịch vụ, người làm, nguồn khách, báo giá, giờ trong ngày. |
| **Lịch của tôi** | Nhân viên có hồ sơ: ca, ngày nghỉ, lịch hẹn trong tuần, giờ làm và % kín lịch. Chủ, quản lý: "Lịch nhân viên", chọn người. |
| **Phân việc** (trưởng hạng mục, chủ, quản lý, lễ tân) | Lịch khách tự đặt "ai cũng được" chờ chốt người: giữ hoặc giao người khác rảnh giờ đó; lịch 24 giờ tới mà người làm chưa bấm "Đã nhận việc". Chuông 🔔 trên đầu trang báo lịch mới / đổi / hủy cho từng người. |
| **App khách** (`/app.html`, điện thoại) | Khách đăng nhập bằng SMS, xem dịch vụ, gói ưu đãi, gói của mình, tự đặt / đổi / hủy lịch (trước hẹn 3 tiếng). |
| **Tài khoản** | Mọi người, link góc trên: đổi mật khẩu, bật / tắt xác thực hai lớp, mã dự phòng, đăng xuất mọi thiết bị. |
| **Tái khám** | Chủ, quản lý, lễ tân, telesale. Kết quả nhắc (đến hạn, đã liên hệ, đặt lại, quay lại, doanh thu); danh sách cần liên hệ / đã có lịch / chưa đồng ý / ngừng liên hệ; gửi ZNS, ghi cuộc gọi, nhắc tại quầy, ghi khách đã đồng ý. |
| **Hóa đơn** | Chủ, quản lý, kế toán, lễ tân. **Danh sách** theo tháng và trạng thái (đang soạn, chờ mã, bị từ chối), cảnh báo khi đang dùng chứng thư thử hay gửi giả lập. **Hóa đơn**: bản xem trước để in, Ký & gửi, sửa người mua / bỏ dòng khi còn nháp, tải XML, kiểm tra chữ ký, ghi kết quả cơ quan thuế (gửi tay), thay thế, điều chỉnh, link tra cứu. **Cuối ngày**: dịch vụ đã làm chưa có hóa đơn theo ngày, lập và ký hóa đơn tổng. **Thuế** (chủ, quản lý, kế toán toàn hệ thống): thuế GTGT tháng / quý, thuế TNDN tạm tính theo quý. Tài khoản khách ở Thu ngân có nút **Xuất hóa đơn** (chọn việc đã làm, thông tin người mua cá nhân hoặc công ty). |
| **Cuộc gọi** | Telesale theo nhân viên (gọi ra, nghe máy, gọi đến, thời gian nói, lịch đặt từ cuộc gọi, khách đến, điểm trung bình; bấm một dòng để lọc), danh sách cuộc gọi 1 ngày / 7 ngày / 30 ngày, lọc theo kết quả; bấm xem ghi âm, bản ghi lời nói, kiểm tra tự động và điểm từng tiêu chí kèm câu trích; quản lý bấm "Chấm lại". Telesale và lễ tân chỉ thấy cuộc gọi của mình. |
| **Chấm công** | Theo tuần: từng nhân viên có bao nhiêu ca xếp, có mặt, vắng, đi trễ / về sớm (số lần, số phút), quên chấm ra, chấm ngoài ca, tổng giờ làm. Danh sách lần chấm từ máy theo ngày, mỗi lần kèm kết quả và lý do (bấm trùng, chưa gán mã, giờ máy sai…). Tình trạng máy (mất liên lạc, mã chưa gán) và nút tải file USB từ máy. Chủ và quản lý. |
| **Nghỉ phép** | Nhân viên: số ngày phép năm (được nghỉ, đã duyệt, đang chờ, còn lại), gửi đơn, xem trạng thái và lý do từ chối, rút đơn đang chờ. Quản lý: đơn chờ duyệt (kèm số phép còn lại trước đơn, ai tạo hộ), duyệt / từ chối, bảng ngày phép cả chi nhánh (phép năm, ốm, việc riêng, không lương), tất cả đơn trong năm, ghi đơn hộ, rút đơn đã duyệt chưa tới ngày. |
| **Báo cáo** | Chọn 7 / 30 ngày qua, hôm nay, ngày mai, 7 ngày tới. **Lấp lịch**: tỷ lệ, giờ còn trống, khung giờ vắng nhất; thanh lấp lịch từng người và biểu đồ theo giờ (di chuột xem số, có dạng bảng). Chỉ tính người làm dịch vụ (có ít nhất một dịch vụ trong ma trận kỹ năng): ca của lễ tân, telesale không phải giờ trống để mời khách. Xem trước ngày mai / tuần tới để biết giờ nào cần ưu đãi hay telesale gọi mời. **KTV & bác sĩ** (hoàn thành, doanh thu, khách quay lại, không đến, hủy), **người đặt lịch** (lịch đặt, tỷ lệ khách đến, doanh thu), **nguồn khách** (lịch theo kênh, khách mới theo nguồn), **trợ lý AI chat** (hội thoại, thời gian phản hồi đầu, tỷ lệ chuyển nhân viên và lý do, tỷ lệ hội thoại thành lịch), **đánh giá của khách** (điểm trung bình, tỷ lệ trả lời, phân bố số sao, điểm từng người, góp ý gần đây, danh sách cần gọi lại và nút "Đã gọi lại"). Chủ, quản lý, marketing, kế toán. |
| **Hoa hồng** | Theo tháng: tổng hoa hồng từng nhân viên (phần bác sĩ / KTV, phần phụ tá, phần CSKH / cộng tác viên), bấm vào xem từng lịch: khách, dịch vụ, số tiền khách trả (gạch giá niêm yết nếu có giảm), mức áp dụng và vì sao (riêng nhân viên / theo dịch vụ / mặc định). Cảnh báo lịch trong tháng chưa xử lý và dòng chưa có mức nào. **Chốt tháng** (chủ, quản lý, kế toán) khi tháng đã hết và mọi lịch đã hoàn thành / không đến / hủy: số liệu đóng băng, sửa mức hay sửa số tiền về sau không làm đổi; chỉ chủ **mở lại** được. Tải CSV. Kỹ thuật viên, bác sĩ, telesale, lễ tân chỉ thấy phần của mình. |
| **💬 Tin nhắn** (mọi người) | Chat riêng và nhóm giữa các tài khoản, gửi tệp, thu hồi tin, số tin chưa đọc trên nút. Chỉ người trong cuộc trò chuyện đọc được. |
| **📁 Tài liệu** (mọi người) | Thư mục chung theo bộ phận (chọn ai được xem / sửa), tài liệu riêng, tìm tệp, thùng rác 30 ngày. |
| **Lương** (chủ, kế toán) | Bảng lương tháng: công, lương, phụ cấp, hoa hồng, thưởng, BHXH, thuế TNCN, tạm ứng, thực lĩnh; bấm từng người xem phiếu lương, thêm thưởng / khấu trừ / tạm ứng. Chốt bảng lương, ghi chi phí lương, tải CSV. Mức lương nhân viên và Cài đặt tính lương (mức trần bảo hiểm, giảm trừ gia cảnh, ngày lễ). Nhân viên khác có tab **Phiếu lương** xem phiếu của mình sau khi chốt. |
| **Cấu hình** | **Mô hình kinh doanh** (chi nhánh chạy mô hình nào, trường hồ sơ từng mô hình, doanh thu từng mô hình) · **Phân quyền** · **Spa & chi nhánh** (tên spa mà AI dùng để tự giới thiệu; địa chỉ, hotline từng chi nhánh để AI chỉ đường và cho số gọi; link đánh giá Google mời khách sau khi chấm; thêm chi nhánh; tắt chi nhánh khi tạm đóng, chỉ được khi không còn lịch hẹn sắp tới hay kênh chat đang bật; không đổi được múi giờ khi đã có ca hoặc lịch) · **Dịch vụ & bảng giá** (AI chỉ báo giá theo bảng này; lọc theo nhóm; cảnh báo dịch vụ cần loại phòng/máy mà chi nhánh chưa có) · **Gói dịch vụ** (gói nhiều buổi, combo, giá gói, hạn dùng) · **App khách hàng** (bật / tắt, giờ hủy-đổi tối đa trước hẹn, số lịch sắp tới mỗi khách, link và mã QR cho khách, số khách đã đăng ký) · **Phòng & máy** (thêm, tạm tắt khi sửa chữa) · **Nhân viên** (hồ sơ, dịch vụ được làm và trình độ, chứng chỉ hành nghề, tạo tài khoản) · **Phân việc theo hạng mục** (trưởng massage, trị liệu, nha khoa…: nhận lịch khách tự đặt "ai cũng được" để chốt người) · **Xếp ca** theo tuần (thêm một ca cho nhiều ngày, mẫu ca sáng/chiều, chép ca tuần trước, không hủy được ca đã kết thúc, đã chấm công hoặc còn lịch hẹn) · **Máy chấm công** (số serial, chỉ nhận từ IP, hướng dẫn cài trên máy, gán mã trên máy cho nhân viên, mã chưa gán kèm số lần chấm đang chờ) · **Tài khoản** (vai trò, giới hạn chi nhánh, khóa/mở, đặt lại mật khẩu, tắt xác thực hai lớp khi nhân viên mất điện thoại, lịch sử đăng nhập và mở khóa tạm; không tự sửa tài khoản mình; không tạo hay đổi được tài khoản thành chủ spa) · **Kênh chat & ZNS** (kết nối Messenger/Zalo/web chat, bật tắt AI từng kênh, mẫu ZNS nhắc lịch, hỏi đánh giá và cách điền tham số) · **Tri thức cho AI** · **Tổng đài** (kết nối Stringee / tổng đài khác, địa chỉ webhook, gán mã nhân viên, thời hạn giữ ghi âm, kịch bản chấm cuộc gọi) · **Nhắc tái khám** (quy tắc: chu kỳ, dịch vụ tính chu kỳ, dịch vụ mời làm, tự gửi ZNS trước / sau hạn) · **Hóa đơn & thuế** (thông tin công ty, ký hiệu, thuế suất mặc định theo nhóm, giá đã gồm thuế, thuế TNDN, gửi tay / giả lập, ngày bắt đầu, tải chứng thư số .p12 hoặc tạo chứng thư thử) · **Báo cáo hằng ngày** (giờ gửi, người nhận qua Zalo, xem trước, gửi thử, lịch sử) · **Hoa hồng** (mức cho bác sĩ / KTV, phụ tá, CSKH / cộng tác viên: mặc định, theo dịch vụ, riêng từng nhân viên; % số tiền khách trả hoặc số tiền cố định mỗi lần; chỉ chủ sửa) · **Nhật ký thay đổi** (ai đổi giá, dịch vụ, mức hoa hồng, chốt / mở lại tháng, nhân viên, kỹ năng, ca làm, tài khoản, kênh chat, tri thức AI, thông tin spa/chi nhánh, lúc nào, từ gì sang gì; lọc theo loại; ghi tự động ở tầng dữ liệu nên không màn hình hay script nào bỏ sót được; mật khẩu và token chỉ ghi là "đã đổi"; quản lý bị giới hạn chi nhánh chỉ thấy chi nhánh mình và phần dùng chung). |

Lễ tân, telesale, quản lý, chủ thấy Hộp thư và Lịch hẹn; chủ và quản lý mở được Cấu hình, nhưng **chỉ chủ spa sửa được** (riêng Xếp ca quản lý cũng sửa được)
(xem mục "Phân quyền" bên dưới). Token kênh chỉ nhập, được mã hóa trong DB, không
bao giờ hiển thị lại; app secret và verify token của Meta/Zalo nằm trong `.env`, không nhập qua giao diện; kỹ thuật viên và bác sĩ chỉ thấy cột lịch của mình, không thấy số
điện thoại khách. API riêng cho giao diện: `GET /calendar/day` (gộp nhân viên, ca, lịch kèm tên khách và dịch vụ),
danh sách hội thoại có tin cuối và tên khách, `GET/PATCH /staff-accounts`, `GET /employees/{id}/certifications`,
`POST /resources/{id}/activate`.

Lấy từ UI interview (`AI_platform_UI`): cùng stack Vite + React + Tailwind, bố cục `MessageList` / `ChatInputForm`.
Bỏ `dangerouslySetInnerHTML` của bản gốc: tin nhắn khách đến từ internet nên luôn hiển thị dạng chữ thường.

## Lấy gì từ interview

| Lấy từ interview | Ở đây |
|---|---|
| `services/interview_scheduling_service.py`: mutex + reservation + idempotency + version | Viết lại cho spa trong `spa/services/bookings.py` |
| `infrastructure/` (rate limiter, distributed lock, circuit breaker, redis store) | Copy nguyên vào `spa/core/infrastructure/` |
| `integrations/llm_providers/provider.py`, `utils/metrics.py` | Copy vào `spa/core/llm/`, `spa/core/metrics.py` (chỉ sửa import) |
| `services/security_utils.py` (PBKDF2) | `spa/security.py`, có thêm so sánh hằng thời gian và định dạng hash có phiên bản |
| `tenant_authorization.py` | `spa/tenancy.py`, gọn hơn, thêm phạm vi chi nhánh |

Ở P1 lấy **ý tưởng** outbox bền vững có retry của `candidate_communication_service` (viết lại trong
`spa/services/outbox.py`) và bộ gọi LLM `generate_structured`.

**Chưa dùng**: `rag/` (bảng giá nằm trong danh mục dịch vụ, FAQ vài chục bài thì tìm từ khóa không dấu là đủ; khi tri
thức thành tài liệu dài thì cắm `rag/` vào `knowledge.search_articles`), LangGraph (vòng lặp công cụ có giới hạn đơn
giản hơn và dễ kiểm thử hơn cho luồng tư vấn + đặt lịch), `voice/` (P3), module tuyển dụng.

## Cấu trúc

```
spa/
  config.py, db.py, security.py, crypto.py (mã hóa bí mật trong DB), tenancy.py, timeutil.py, errors.py
  models/      org, catalog, hr, crm, booking, conversation, commission, daily_report, calls, devices, feedback, finance,
               inventory (nhà cung cấp, vật tư, lô, xuất nhập, labo, phiếu chi), invoice (hóa đơn, dòng, ký hiệu, cài đặt),
               recall (quy tắc nhắc, lần liên hệ)
  services/    setup, catalog, employees, customers, shifts, attendance, bookings, reports,
               channels (webhook, intake), webchat (cài đặt widget), conversations (inbox), knowledge,
               outbox, reminders, commissions, daily_report, calls (tổng đài, chấm cuộc gọi),
               devices (máy chấm công), leave (nghỉ phép), feedback (đánh giá sau khi làm),
               finance (kế hoạch điều trị, phiếu thu, công nợ, chốt két), expenses (sổ chi, chi cố định,
               nhà cung cấp), inventory (định mức, nhập kho, tự trừ vật tư, kiểm kê, seri, labo),
               profit (lãi lỗ, phân tích, mặt yếu), recalls (nhắc tái khám), invoices (hóa đơn điện tử), einvoice_xml (XML, ký số,
               kiểm tra chữ ký), tax (thuế GTGT, thuế TNDN tạm tính), signin (khóa tạm, mật khẩu, phiên, xác thực hai lớp)
  middleware.py header bảo mật, che SĐT / token trong log, kiểm tra cấu hình production
  ratelimit.py  giới hạn thử mã ở trang công khai; backup.py: sao lưu mã hóa, thử khôi phục
  ai/          agent (công cụ + vòng lặp), guardrails, runner (lease, xử lý nền)
  jobs.py      job nền: python -m spa.jobs
web/           giao diện quản lý (Vite + React + Tailwind): src/features/auth, account, inbox, calendar, cashier, stock, profit, invoices, recalls, calls, attendance, leave, reports, commission, settings
Dockerfile, docker-compose.prod.yml, deploy/  chạy thật: API + job + sao lưu, Caddy (HTTPS, giao diện đã build), PostgreSQL
scripts/       seed_demo.py: dữ liệu mẫu; seed_commission.py: mức hoa hồng + tháng trước, phụ tá và cộng tác viên trên các lượt nha khoa gần đây; seed_calls.py: tổng đài mẫu + một tuần cuộc gọi; seed_time_clock.py: máy chấm công mẫu + bốn ngày ca và lần chấm; seed_leave.py: đơn nghỉ phép mẫu; seed_feedback.py: đánh giá mẫu (một khách chấm thấp); seed_finance.py: dịch vụ nha khoa, kế hoạch điều trị, phiếu thu, chốt két mẫu; seed_stock.py: nhà cung cấp, labo, vật tư và định mức, nhập kho, đơn labo, một tháng phiếu chi; seed_invoices.py: thông tin công ty mẫu, chứng thư thử, hóa đơn tổng ngày trước và một hóa đơn cho khách hôm nay; seed_recalls.py: quy tắc nhắc, khách lấy cao răng khoảng 6 tháng trước; rotate_secrets.py: tạo / đổi khóa mã hóa bí mật; check_llm.py: thử key LLM; backup.py, restore_check.py: sao lưu mã hóa, thử khôi phục; demo_website/: trang giả làm website spa để thử widget chat
spa/static/webchat/  widget chat nhúng website: loader.js, trang iframe (frame.html/js/css)
spa/static/landing/  giao diện trang đăng ký công khai (page.css/js), phục vụ ở /l/<địa chỉ>
spa/static/feedback/ trang khách chấm điểm (page.html/js/css), phục vụ ở /f/<mã>
  api/routes/  một file cho mỗi nhóm API
  core/        copy từ interview: infrastructure, llm provider (OpenAI-compatible), metrics;
               llm/anthropic_provider.py: Claude; stt.py: chuyển giọng nói (FPT.AI, OpenAI-compatible)
alembic/       migration (0001 = P0, 0002 = P1 chat, 0003 = nhật ký thay đổi cấu hình, 0004 = hoa hồng, 0005 = báo cáo hằng ngày, 0006 = tổng đài, 0007 = máy chấm công, 0008 = mã hóa bí mật đã lưu, 0009 = nghỉ phép, 0010 = đánh giá của khách, 0011 = kế hoạch điều trị, phiếu thu, chốt két, 0012 = nhà cung cấp, kho, labo, sổ chi, 0013 = hóa đơn điện tử, thuế suất dịch vụ, thuế GTGT đầu vào, 0014 = nhắc tái khám, 0015 = hoa hồng phụ tá, bộ phận phụ tá / cộng tác viên, 0016 = bảo mật đăng nhập: lần đăng nhập, phiên, xác thực hai lớp, 0017 = gói dịch vụ, hạn dùng của kế hoạch, 0018 = app khách, 0019 = phân việc theo hạng mục, 0020 = lương, 0021 = tin nhắn & tài liệu nội bộ, 0022 = thông báo đẩy, 0023 = khách 360 (giai đoạn khách, ghi chú, phiếu khám mã hóa), 0024 = phiếu chuyên môn theo ngành, 0025 = phân loại khách, phụ trách, lịch sử chăm sóc, phân quyền chỉnh được, 0026 = báo giá có phiên bản, hoàn tiền có duyệt, 0027 = hồ sơ dịch vụ theo mô hình (bảng care_records), tái khám, 0028 = mô hình kinh doanh từng chi nhánh, 0029 = mã khách, gộp / xóa (ẩn) khách, khóa sổ)
tests/         test engine, chấm công, báo cáo, chat AI (mô hình giả lập), webhook, outbox, nhắc lịch, API
evals/         chat_agent: bộ hội thoại + chấm điểm trợ lý AI (python -m evals.chat_agent.run)
```

## Lưu ý trước khi chạy thật

- **Khóa mã hóa bí mật** (`DATA_ENCRYPTION_KEYS` trong `.env`): token kênh (Messenger, Zalo OA), khóa ký và API key
  secret của tổng đài được mã hóa trong DB (Fernet: AES-128 + HMAC-SHA256; giá trị lưu dạng `enc1:…`, mỗi lần lưu ra
  chuỗi khác). Code đọc ghi như chữ thường, API không bao giờ trả các giá trị này. Tạo khóa:
  `.\.venv\Scripts\python scripts/rotate_secrets.py --new-key`; production không chạy nếu thiếu khóa (khi để trống,
  máy dev dùng một khóa cố định chỉ dành cho dev). **Cất bản sao khóa** ở nơi an toàn: mất khóa thì không đọc được token,
  phải nhập lại từng kênh. Đổi khóa: `DATA_ENCRYPTION_KEYS=khóa_mới,khóa_cũ`, khởi động lại API và job, chạy
  `scripts/rotate_secrets.py`, bỏ khóa cũ, khởi động lại. Migration 0008 mã hóa các giá trị đã lưu trước đó; nếu DB
  nhầm khóa, hệ thống báo lỗi rõ ràng chứ không dùng token sai. Chưa mã hóa: mã trong địa chỉ webhook tổng đài (dùng
  để tìm kết nối, hiện cho chủ spa; xác thực thật là chữ ký), số serial máy chấm công, API key SID (không bí mật).
- Nội dung tin nhắn của khách được gửi tới nhà cung cấp LLM: cần ghi trong chính sách bảo mật của spa (Nghị định
  13/2023) và chọn nhà cung cấp có cam kết không dùng dữ liệu để huấn luyện.
- Messenger chỉ cho trả lời trong 24 giờ kể từ tin cuối của khách; quá hạn thì API trả `messaging_window_closed`,
  nhân viên gọi điện thay. Nhắc lịch vì vậy đi qua ZNS (theo SĐT), không qua Messenger.
- SQLite chỉ nên chạy **một** worker `spa.jobs`. Nhiều worker cần PostgreSQL (outbox dùng `SKIP LOCKED`).
- Chưa thử với PostgreSQL thật và chưa gọi API Meta/Zalo/Stringee/FPT.AI thật; test dùng HTTP giả lập.
- **Ghi âm cuộc gọi là dữ liệu cá nhân**: báo khách cuộc gọi được ghi âm (lời chào tự động của tổng đài hoặc nhân viên
  nói), ghi việc gửi ghi âm tới dịch vụ chuyển giọng nói và bản ghi lời nói tới Claude vào chính sách bảo mật (Nghị định
  13/2023), đặt thời hạn giữ ghi âm vừa đủ. Khóa ký và API key của tổng đài được mã hóa như token kênh.
- Địa chỉ webhook tổng đài phải truy cập được từ Internet qua HTTPS; trên máy dev cần tunnel (vd cloudflared).
- `PUBLIC_BASE_URL` (link đánh giá trong tin ZNS) phải là HTTPS và trỏ đúng máy chủ API: đổi tên miền thì link đã gửi
  cũ hết dùng được. Ghi việc lưu điểm và góp ý của khách vào chính sách bảo mật của spa.

## Kế hoạch bảo mật hệ thống

Mục tiêu: không để lộ hay mất dữ liệu khách (tên, SĐT, lịch sử điều trị, ghi âm, tiền), không để người ngoài vào hệ
thống, và khi có sự cố thì phát hiện sớm, khôi phục được. Hồ sơ điều trị nha khoa là **dữ liệu sức khỏe**, thuộc nhóm
dữ liệu cá nhân nhạy cảm, nên phải bảo vệ ở mức cao hơn dữ liệu thông thường.

### Đã có trong code

| Lớp | Đang làm |
|---|---|
| Mật khẩu | Băm PBKDF2-SHA256 200.000 vòng, muối riêng, so sánh hằng thời gian; không lưu hay ghi log mật khẩu |
| Đăng nhập | Token JWT ký bằng `SECRET_KEY`, hết hạn sau 12 giờ; mỗi yêu cầu kiểm lại tài khoản còn mở, còn thuộc spa, chi nhánh còn hoạt động và số phiên bản phiên (đổi mật khẩu, khóa, đăng xuất mọi thiết bị là hết hiệu lực ngay). Khóa tạm sau 5 lần sai theo email / 20 lần theo IP; ghi mọi lần đăng nhập. Mật khẩu từ 10 ký tự, chặn mật khẩu phổ biến. Xác thực hai lớp TOTP, bắt buộc với chủ, quản lý, kế toán ở production (giai đoạn 6) |
| Header và log | CSP, nosniff, X-Frame-Options, Referrer-Policy, HSTS (production), `no-store` cho dữ liệu API; log tự che SĐT và token |
| Triển khai và sao lưu | `docker-compose.prod.yml`: chỉ Caddy (HTTPS) mở cổng, PostgreSQL ở mạng kín; sao lưu mã hóa hằng ngày và công cụ thử khôi phục |
| Phân quyền | Kiểm ở API (không chỉ ẩn nút): vai trò, phạm vi chi nhánh, một tài khoản chủ duy nhất, chỉ chủ sửa Cấu hình; KTV / bác sĩ không thấy SĐT khách; mọi truy vấn lọc theo spa (tenant) |
| Bí mật trong DB | Token kênh, khóa tổng đài, chứng thư số mã hóa Fernet; API không bao giờ trả lại; xoay khóa bằng `scripts/rotate_secrets.py` |
| Cấu hình chạy thật | API không khởi động ở `ENVIRONMENT=production` nếu `SECRET_KEY` còn mặc định / ngắn, thiếu `DATA_ENCRYPTION_KEYS`, `ALLOWED_ORIGINS` không phải https, tắt hai lớp hay còn dùng SQLite; `/docs` tắt |
| Webhook | Kiểm chữ ký Messenger (`X-Hub-Signature-256`), Zalo, tổng đài; máy chấm công theo serial và IP cho phép |
| Dữ liệu vào | Schema `extra="forbid"`, giới hạn độ dài; ORM (không ghép chuỗi SQL); tin của khách luôn hiển thị dạng chữ, không chèn HTML |
| Trang công khai | Link đánh giá dùng mã ngẫu nhiên khó đoán và có hạn; mã tra cứu hóa đơn ngẫu nhiên (16 ký tự); một IP thử sai 20 mã / 10 phút thì bị chặn; web chat giới hạn số tin và số hội thoại mới theo IP |
| Truy vết | Nhật ký thay đổi cấu hình ghi tự động ở tầng dữ liệu (ai, lúc nào, từ gì sang gì); lịch sử thay đổi từng lịch hẹn |
| AI | Guardrail không tin mô hình: câu hỏi y khoa, khiếu nại, khách muốn gặp người thì chuyển thẳng nhân viên; mọi giá hay % trong câu trả lời phải lấy từ bảng giá / tri thức; không hứa kết quả y khoa; không nhận là người. AI chỉ gọi được các công cụ khai báo sẵn, có giới hạn số bước |

### Ưu tiên 1: trước khi chạy thật

Trạng thái sau giai đoạn 6: **xong** = có trong code và test; **việc của người vận hành** = code đã sẵn, cần làm trên
máy chủ thật.

| # | Việc | Trạng thái |
|---|---|---|
| 1 | Chặn dò mật khẩu | Xong (cả trang `/tra-cuu/`, `/f/`) |
| 2 | Xác thực hai lớp, mật khẩu mạnh | Xong |
| 3 | Thu hồi phiên | Xong, trừ chuyển token sang cookie `HttpOnly` (để bước sau) |
| 4 | HTTPS, chỉ mở 443 | Caddy + compose đã viết; việc của người vận hành: trỏ tên miền, chạy compose, kiểm tra |
| 5 | Header bảo mật | Xong (API và Caddy cho giao diện) |
| 6 | Tắt `/docs` ở production | Xong |
| 7 | PostgreSQL | Compose đã viết, production từ chối SQLite; việc của người vận hành: bật mã hóa ổ đĩa máy chủ |
| 8 | Sao lưu và thử khôi phục | Script xong (SQLite đã thử); việc của người vận hành: nơi lưu thứ hai, thử khôi phục hằng tháng |
| 9 | Bí mật ngoài code | `.gitignore` đã chặn; **còn việc**: `storage/demo.db`, `storage/spa.db` và file ghi âm mẫu đang có trong lịch sử Git (repo có remote GitHub); gỡ khỏi Git và đổi khóa nếu từng có dữ liệu thật |

Chi tiết từng việc:

1. **Chặn dò mật khẩu**: giới hạn số lần đăng nhập sai theo email và theo IP (vd 5 lần / 15 phút rồi khóa tạm), ghi
   log mỗi lần sai, báo chủ spa khi một tài khoản bị thử nhiều lần. Hiện `/auth/login` chưa có giới hạn này; trang
   `/tra-cuu/` và `/f/` cũng chưa giới hạn số lần thử mã theo IP.
2. **Xác thực hai lớp (2FA)** bằng ứng dụng OTP (TOTP) cho chủ, quản lý, kế toán: các tài khoản xem được tiền, lãi
   lỗ và toàn bộ khách. Bắt buộc mật khẩu tối thiểu 10 ký tự, chặn mật khẩu phổ biến.
3. **Thu hồi phiên**: thêm `token_version` vào tài khoản để "Đăng xuất mọi thiết bị" và tự hủy token khi đổi mật khẩu
   hay đặt lại mật khẩu; rút thời hạn token xuống vài giờ kèm làm mới. Cân nhắc chuyển token từ `localStorage` sang
   cookie `HttpOnly; Secure; SameSite=Strict` để mã độc chèn vào trang không đọc được token.
4. **HTTPS ở mọi nơi**: đặt API sau reverse proxy (Nginx / Caddy) có chứng chỉ TLS, chuyển HTTP sang HTTPS, bật HSTS.
   Chỉ mở cổng 443 ra Internet; cổng 8000, cơ sở dữ liệu, Redis chỉ nghe trong máy hoặc mạng nội bộ.
5. **Header bảo mật** ở proxy hoặc middleware: `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
   `X-Frame-Options` / `frame-ancestors` (trừ trang iframe web chat), `Referrer-Policy`. `ALLOWED_ORIGINS` chỉ ghi đúng
   tên miền giao diện thật.
6. **Tắt `/docs` và `/openapi.json` ở production** (hoặc chỉ cho IP nội bộ) để người ngoài không có bản đồ API.
7. **Chuyển sang PostgreSQL** có mật khẩu mạnh, tài khoản ứng dụng chỉ có quyền trên đúng database, kết nối nội bộ;
   bật mã hóa ổ đĩa của máy chủ. File SQLite hiện không mã hóa: ai lấy được file là đọc được hết.
8. **Sao lưu**: sao lưu tự động hằng ngày, mã hóa bản sao lưu, giữ một bản ở nơi khác (khác máy, khác tài khoản đám
   mây), giữ 30 ngày; **mỗi tháng thử khôi phục một lần**. Bản sao lưu cũng là dữ liệu khách, cần bảo vệ như bản gốc.
   Cất khóa `DATA_ENCRYPTION_KEYS` và `SECRET_KEY` trong trình quản lý mật khẩu của chủ spa, tách khỏi bản sao lưu.
9. **Bí mật ngoài code**: `.env` không đưa vào Git, quyền đọc chỉ cho tài khoản chạy dịch vụ; khi một nhân viên kỹ thuật
   nghỉ việc thì đổi các khóa họ từng biết.

### Trong tháng đầu chạy thật (ưu tiên 2)

1. **Nhật ký truy cập dữ liệu khách** (đã có: Cấu hình → Truy cập dữ liệu): ghi ai mở hồ sơ, xuất danh sách, xem SĐT, nghe ghi âm (không chỉ ai sửa cấu
   hình); cảnh báo khi một tài khoản xem / xuất bất thường nhiều khách trong thời gian ngắn (dấu hiệu nhân viên lấy
   danh sách khách mang đi). Giới hạn và ghi lại mọi lần tải CSV.
2. **Giám sát và cảnh báo**: gom log API vào một chỗ, cảnh báo khi đăng nhập sai nhiều, lỗi 401 / 403 tăng đột biến,
   webhook sai chữ ký, máy chủ đầy ổ hay mất sao lưu. Không ghi SĐT, nội dung tin, token vào log.
3. **Cập nhật phần mềm**: bật cập nhật bảo mật tự động cho hệ điều hành; mỗi tháng chạy `pip-audit` và `npm audit`,
   cập nhật thư viện có lỗ hổng; ghim phiên bản trong `requirements.txt` và `package-lock.json`.
4. **Tường lửa và chống tấn công từ chối dịch vụ**: đặt sau Cloudflare (hoặc dịch vụ tương đương) với WAF và giới hạn
   tốc độ cho các đường dẫn công khai (`/auth/login`, web chat, `/f/`, `/tra-cuu/`, webhook).
5. **Quy trình nhân sự**: mỗi người một tài khoản (không dùng chung), khóa tài khoản ngay ngày nghỉ việc, mỗi quý chủ
   spa rà danh sách tài khoản và vai trò; dạy nhân viên nhận diện tin nhắn / cuộc gọi lừa xin mật khẩu hay mã OTP.
6. **Máy tính tại quầy**: khóa màn hình tự động, không lưu mật khẩu trên trình duyệt dùng chung, có phần mềm diệt mã
   độc; Wi-Fi khách tách khỏi mạng của máy chấm công và máy quầy.

### Về sau (ưu tiên 3)

1. Kiểm thử xâm nhập (pentest) bởi bên ngoài trước khi mở rộng nhiều chi nhánh, và sau mỗi thay đổi lớn.
2. Mã hóa thêm ở mức cột cho dữ liệu nhạy cảm nhất (ghi chú điều trị, ảnh X-quang khi có), tự xóa ghi âm hết hạn.
3. Đăng nhập một lần (SSO) hoặc khóa bảo mật phần cứng cho chủ spa; chỉ cho đăng nhập trang quản trị từ IP chi nhánh.
4. Kế hoạch khôi phục sau thảm họa (đã viết ở [docs/VAN_HANH.md](docs/VAN_HANH.md), chờ duyệt mục tiêu và diễn tập): viết sẵn các bước dựng lại máy chủ từ bản sao lưu, đặt mục tiêu (vd mất tối đa
   1 ngày dữ liệu, chạy lại trong 4 giờ) và diễn tập mỗi năm.

### Khi có sự cố

1. **Chặn**: khóa tài khoản bị chiếm, đổi `SECRET_KEY` (mọi token cũ mất hiệu lực, mọi người đăng nhập lại), xoay
   `DATA_ENCRYPTION_KEYS`, đổi token kênh Zalo / Messenger và khóa tổng đài.
2. **Giữ bằng chứng**: sao lưu log và cơ sở dữ liệu tại thời điểm phát hiện trước khi sửa.
3. **Đánh giá**: dữ liệu nào, của bao nhiêu khách, từ lúc nào, qua đường nào.
4. **Thông báo theo luật**: vi phạm dữ liệu cá nhân phải báo cơ quan chuyên trách bảo vệ dữ liệu cá nhân (Cục A05,
   Bộ Công an) trong **72 giờ** và báo khách bị ảnh hưởng khi cần. Nhờ luật sư xác nhận lại thời hạn và mẫu báo theo
   quy định hiện hành (Nghị định 13/2023 và Luật Bảo vệ dữ liệu cá nhân).
5. **Rút kinh nghiệm**: ghi lại nguyên nhân, sửa lỗ hổng, cập nhật kế hoạch này.

### Hồ sơ pháp lý về dữ liệu cá nhân

- Lập và lưu **hồ sơ đánh giá tác động xử lý dữ liệu cá nhân**, nộp theo quy định; cập nhật khi thêm nhà cung cấp mới
  (LLM, chuyển giọng nói, tổng đài, T-VAN).
- Chính sách bảo mật công khai cho khách: thu gì, dùng làm gì, gửi cho ai (kể cả nhà cung cấp AI ở nước ngoài), giữ bao
  lâu, cách yêu cầu xem, sửa, xóa. Có sự đồng ý riêng cho dữ liệu sức khỏe và cho việc nhận tin quảng cáo.
- Hợp đồng xử lý dữ liệu với từng nhà cung cấp, chọn bên cam kết không dùng dữ liệu để huấn luyện.
- Cam kết bảo mật trong hợp đồng lao động của nhân viên được xem dữ liệu khách.

## Việc tiếp theo

1. Khi có key Anthropic: chạy thử 5 hội thoại, đọc điểm giám khảo cho khớp với đánh giá của người, rồi chạy cả bộ để
   có điểm gốc và chi phí thật (xem evals/chat_agent/README.md).
2. Khi có key Anthropic và dịch vụ chuyển giọng nói: nghe lại 10-20 cuộc gọi thật đã chấm, so với đánh giá của quản
   lý, chỉnh kịch bản; nối Stringee thật và kiểm tra chiều gọi / người nghe máy cuộc gọi đến.
3. Lắp một máy ZKTeco thật: kiểm tra bắt tay, lần chấm thời gian thực và lần máy gửi lại sau khi mất mạng; nếu máy dùng
   giao thức PUSH mới (`/iclock/registry`) thì bổ sung.
4. Hóa đơn điện tử chạy thật: mua chứng thư số loại tệp .p12; ký hợp đồng với một T-VAN (chỉ để chuyển hóa đơn tới
   cơ quan thuế), đối chiếu `XML_VERSION` và cấu trúc XML với tài liệu của họ, thêm cổng gửi tự động; đăng ký sử dụng
   hóa đơn có mã (mẫu 01/ĐKTĐ-HĐĐT). Nhờ kế toán xác nhận: thuế suất từng dịch vụ (nhất là nha khoa thẩm mỹ), cách khấu
   trừ thuế đầu vào dùng chung, thuế suất TNDN. Trước đó để cổng `manual` và kiểm tra vài hóa đơn với kế toán.
5. Nhắc tái khám chạy thật: đăng ký mẫu ZNS "Nhắc tái khám" với Zalo (có cách từ chối nhận tin), thêm câu hỏi đồng ý
   nhận tin vào phiếu thông tin khách lúc đến lần đầu, chạy vài tuần ở chế độ gọi tay rồi mới bật tự gửi.
6. Bảo mật trước khi chạy thật: phần code của "ưu tiên 1" đã xong ở giai đoạn 6. Còn: gỡ `storage/*.db` và ghi âm mẫu
   khỏi Git; chạy `docker-compose.prod.yml` trên máy chủ thật (tên miền, HTTPS, mã hóa ổ đĩa), thử sao lưu / khôi phục
   PostgreSQL thật; chuyển token sang cookie `HttpOnly`; làm "ưu tiên 2"; lập hồ sơ đánh giá tác động xử lý dữ liệu cá
   nhân.
7. Gói dịch vụ: quy định khi khách đặt lịch
   dùng gói mà không đến (hiện không trừ buổi); in thẻ gói / biên nhận gói cho khách; cho trợ lý AI chat biết khách còn
   buổi trong gói khi tư vấn.
8. App khách hàng: ký hợp đồng một nhà cung cấp SMS có brandname, nối `spa/services/sms.py`, thử gửi mã thật; đưa
   chính sách dữ liệu cá nhân trong app cho luật sư đọc. Phân việc theo hạng mục: đã có (giai đoạn 9); còn thông báo
   đẩy khi đóng trình duyệt (Web Push) hoặc tin Zalo cho nhân viên. Giai đoạn C: mua gói và đặt cọc online (VNPay, MoMo), Zalo Mini App hoặc app trên kho ứng dụng.
9. Lương (giai đoạn 10): nhờ kế toán đối chiếu các mức trong Cài đặt tính lương và tính thử một tháng song song với cách
   đang làm; sau đó thêm phụ cấp miễn thuế, tăng ca, xuất file chuyển khoản lương cho ngân hàng và tờ khai BHXH.
10. Tin nhắn và tài liệu (giai đoạn 11): khi chạy thật, đặt `DRIVE_DIR` trên ổ được mã hóa và kiểm tra bản sao lưu
   `BACKUP_DIR/drive/` khôi phục được; đặt `VAPID_SUBJECT` và thử thông báo đẩy trên vài điện thoại thật (Android,
   iPhone đã thêm vào Màn hình chính); sau đó cân nhắc đẩy cả thông báo lịch hẹn, nhắc tên `@`, và mở xem
   Word / Excel ngay trên trình duyệt.
11. Hồ sơ khách và khách tiềm năng (giai đoạn 12): soạn mẫu phiếu đồng ý lưu thông tin sức khỏe cùng luật sư; nhờ bác
   sĩ, kỹ thuật viên ghi thử hồ sơ một tuần để chỉnh mẫu theo ngành (sơ đồ răng cho nha khoa, thang đau cho trị liệu);
   chỉnh trọng số khách nóng / ấm / lạnh theo tỷ lệ chốt thật sau 1–2 tháng; nối form quảng cáo Facebook / TikTok để
   khách tiềm năng tự vào danh sách.
12. Phiếu theo ngành (giai đoạn 13): nhờ bác sĩ và kỹ thuật viên dùng thử 1–2 tuần để chỉnh danh sách tình trạng răng,
   vùng trị liệu, vấn đề da cho đúng cách gọi ở phòng khám; sau đó nối sơ đồ răng với kế hoạch điều trị (răng nào cần
   làm gì, giá bao nhiêu) và cho khách xem sơ đồ răng, ảnh trước / sau của mình trong app khách hàng.
#   Q u a n - l y - d o a n h - n g h i e p 
 
 