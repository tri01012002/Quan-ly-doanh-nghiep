# Hệ thống Spa — P0: Nhân sự, Đặt lịch, KPI · P1: Chat AI đa kênh · P2: Hoa hồng, Báo cáo hằng ngày, Tổng đài telesale

Backend FastAPI cho spa / nha khoa. Nền tảng (cấu trúc, kỹ thuật chống trùng lịch, hạ tầng) lấy từ dự án
`../AI-Interviewer-Adaptive-Multimodal-AI-Interview-Platform`. Kiến trúc tổng thể và lộ trình nằm trong
[DE_XUAT_KIEN_TRUC.md](DE_XUAT_KIEN_TRUC.md).

## Chạy thử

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
- Không chỉ định nhân viên thì hệ thống **chọn người ít lịch nhất** trong số người có kỹ năng và đang trong ca,
  để chia việc đều.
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

- **Ai được hưởng**: người làm (KTV / bác sĩ của lịch) và người bán (nhân viên được ghi nhận đưa khách tới; telesale
  tự đặt lịch thì tự được ghi). Mỗi bên một mức.
- **Mức nào áp dụng**: riêng nhân viên cho dịch vụ đó → riêng nhân viên cho mọi dịch vụ → theo dịch vụ → mặc định.
  Không có mức nào thì 0đ và màn hình báo rõ. Mức là % số tiền khách trả (tối đa 2 số lẻ) hoặc số tiền cố định mỗi lần.
- **Tính trên số tiền khách thực trả**: lễ tân nhập khi bấm Hoàn thành (mặc định bằng giá niêm yết, sửa khi có giảm
  giá như ưu đãi 20% khách mới); sửa lại được về sau. KTV tự bấm Hoàn thành lịch của mình nhưng không được nhập số tiền,
  vì hoa hồng của họ phụ thuộc vào số đó. Mọi lần sửa ghi vào lịch sử của lịch hẹn.
- **Chỉ lịch đã hoàn thành**, tính vào tháng của ngày làm dịch vụ (theo múi giờ chi nhánh).
- **Chốt tháng** lưu lại từng dòng kèm mức đã dùng. Lịch thuộc tháng đã chốt không hoàn thành hay sửa số tiền được nữa
  (`commission_month_closed`) cho tới khi chủ mở lại; mở lại thì tính lại theo mức hiện tại.
- API: `GET/PUT/DELETE /commission-rules`, `GET /commissions?branch_id&month=2027-01`, `POST /commissions/close`,
  `POST /commissions/reopen`, `POST /bookings/{id}/complete` (tùy chọn `charged_vnd`), `POST /bookings/{id}/charged`.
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
- **Giá vốn** gắn vào đúng việc: vật tư xuất theo định mức (trừ phần trả lại), labo, hoa hồng (mức hiện tại).
  Labo tính vào kỳ dòng kế hoạch được làm xong; đơn không gắn kế hoạch tính khi lắp cho khách; đơn phải làm lại tính
  lúc nhận (đã trả tiền mà không dùng). Labo đã về nhưng chưa lắp là hàng dở dang, chưa phải chi phí, và được ghi chú.
- **Chi phí vận hành**: phiếu chi (trừ trả nhà cung cấp: hàng mua chỉ thành chi phí khi dùng) chia đều theo ngày của
  tháng nó thuộc về; chi cố định tháng này chưa trả được ước tính (tính từ tháng đầu tiên đã trả, không đoán ngược).
- **Hao hụt kho**: thiếu khi kiểm kê và hàng hủy, tách riêng.
- Lãi gộp = doanh thu − vật tư − labo − hoa hồng; lãi ròng = lãi gộp − chi phí vận hành − hao hụt.
- Bảng: theo **dịch vụ** (lượt, giảm giá, vật tư, labo, hoa hồng, lãi gộp, biên, điểm khách chấm), theo **người làm**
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

## Phân quyền

Hệ thống có **một tài khoản chủ spa**: tài khoản tạo lúc cài đặt (`/setup/bootstrap`, chỉ chạy được khi cơ sở dữ liệu trống).
Không ai tạo thêm hay đổi tài khoản khác thành chủ được (mã lỗi `single_owner`), kể cả chính chủ; tài khoản chủ không sửa
được qua màn hình tài khoản.

**Mọi thay đổi trong Cấu hình chỉ chủ spa làm được** (mã lỗi `settings_owner_only`, chặn ở API chứ không chỉ ẩn nút):
bảng giá và dịch vụ, phòng & máy, nhân viên (hồ sơ, kỹ năng, chứng chỉ), xếp ca, tài khoản đăng nhập, chi nhánh và tên spa,
kênh chat & ZNS, tri thức cho AI, mức hoa hồng, tổng đài (kết nối, gán mã nhân viên, kịch bản chấm), máy chấm công (thêm
máy, gán mã), giờ gửi và gửi thử báo cáo hằng ngày. Quản lý vẫn **xem** được toàn bộ Cấu hình (có dòng báo "Bạn đang xem cấu hình") và Nhật ký thay đổi.

| Vai trò | Làm được |
|---|---|
| Chủ spa | Mọi thứ, gồm sửa Cấu hình và mở lại tháng hoa hồng đã chốt |
| Quản lý | Hộp thư, lịch hẹn, khách hàng, thu tiền, chấm công (kể cả chấm hộ, trang Chấm công, tải file từ máy chấm công), duyệt nghỉ phép, báo cáo, xem cuộc gọi của chi nhánh và bấm "Chấm lại", chốt tháng hoa hồng, xem lãi lỗ, nhận báo cáo hằng ngày qua Zalo (quản lý toàn hệ thống); **xem** Cấu hình. Quản lý gắn một chi nhánh chỉ thấy chi nhánh đó |
| Lễ tân | Hộp thư, lịch hẹn, khách hàng, thu tiền, lập kế hoạch điều trị, chốt két, công nợ; nhập hàng, xuất dùng, gửi labo, chi tiền mặt việc nhỏ từ két; cuộc gọi, hoa hồng và đơn nghỉ phép của mình |
| Telesale | Hộp thư, lịch hẹn, khách hàng; cuộc gọi, hoa hồng và đơn nghỉ phép của mình |
| Kỹ thuật viên, bác sĩ, phụ tá | Cột lịch, hoa hồng và đơn nghỉ phép của mình; lập kế hoạch điều trị, đánh dấu đã làm và chọn seri implant (không thu tiền); xem kho, định mức, gửi và nhận labo; không thấy số điện thoại khách |
| Kế toán | Báo cáo, thu tiền, chốt két, công nợ, hoa hồng của mọi người (xem, chốt tháng); sổ chi, chi cố định, nhà cung cấp, nhập kho, kiểm kê, hủy hàng; lãi lỗ |
| Marketing | Báo cáo (gồm đánh giá của khách, không thấy SĐT khách cần gọi lại). Trước đây được sửa Tri thức cho AI; nay phần đó cũng chỉ chủ sửa |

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
| **Thu ngân** | **Hôm nay**: tiền thu thực tế theo hình thức, dịch vụ đã làm trong ngày và chênh lệch (khách trả trước / còn nợ), danh sách phiếu (in lại, đối soát, hủy). **Chốt két**: két phải có, nhập số đếm được và để lại, lịch sử các lần chốt kèm lệch. **Công nợ**: khách còn nợ, quá hạn, kỳ tới, lần trả gần nhất; khách trả trước. **Báo giá**: báo giá chờ khách, quá hạn, cần gửi lại, đã chốt, từ chối. **Hoàn tiền**: đề nghị chờ duyệt, duyệt / từ chối. **Phải thu** (chủ, quản lý, kế toán): đầu kỳ, phát sinh, đã thu, cuối kỳ theo cơ sở, người làm, người thu, kèm chi tiết và CSV. **Khách & kế hoạch**: tài khoản từng khách (còn nợ, kế hoạch, lịch trả góp, lịch sử tiền), thu tiền, hoàn tiền, lập báo giá. Từ lịch hẹn bấm sang tài khoản khách. Bác sĩ, KTV thấy tab này dưới tên "Kế hoạch điều trị". Tài khoản khách có thêm implant đã cắm (seri) và đơn labo. |
| **Hồ sơ** | Hồ sơ dịch vụ theo mô hình nha khoa / thẩm mỹ / vật lý trị liệu: thông tin theo mô hình (trường chuyên môn chỉ bác sĩ ghi), lịch sử có ký tên, chuyển người phụ trách, tệp đính kèm (chỉ người có quyền mở), hẹn tái khám và danh sách tái khám 7 ngày tới. |
| **Kho & chi** | **Tồn kho**: giá trị tồn, sắp hết, âm kho, lô hết hạn; từng vật tư: tồn, dùng 30 ngày, đủ dùng bao nhiêu ngày, các lô (truy xuất, hủy hàng); xuất dùng, kiểm kê; xuất nhập gần đây. **Nhập hàng**: phiếu nhập theo tháng, hủy phiếu chưa dùng. **Định mức**: vật tư mỗi dịch vụ, giá vốn vật tư và % giá bán (chủ sửa). **Labo**: đơn đang ở labo, đã về chờ lắp, trễ hẹn; làm lại. **Sổ chi**: chi phí, trả nhà cung cấp, theo khoản; chi cố định tháng này; danh sách phiếu chi. **Nhà cung cấp**: đã mua, đã trả, còn nợ, chi tiết, trả tiền. Bác sĩ, KTV thấy "Kho & labo" (tồn kho, định mức, labo). Màn Chốt két có nút "Chi tiền mặt từ két". |
| **Lãi lỗ** | Chủ, quản lý, kế toán: doanh thu (việc đã làm), lãi gộp, chi phí, lãi ròng so với kỳ trước; thẻ "Cần xem lại" với nguyên nhân và việc nên làm; báo cáo lãi lỗ; biểu đồ 6 tháng; bảng theo dịch vụ, người làm, nguồn khách, báo giá, giờ trong ngày. |
| **Cuộc gọi** | Telesale theo nhân viên (gọi ra, nghe máy, gọi đến, thời gian nói, lịch đặt từ cuộc gọi, khách đến, điểm trung bình; bấm một dòng để lọc), danh sách cuộc gọi 1 ngày / 7 ngày / 30 ngày, lọc theo kết quả; bấm xem ghi âm, bản ghi lời nói, kiểm tra tự động và điểm từng tiêu chí kèm câu trích; quản lý bấm "Chấm lại". Telesale và lễ tân chỉ thấy cuộc gọi của mình. |
| **Chấm công** | Theo tuần: từng nhân viên có bao nhiêu ca xếp, có mặt, vắng, đi trễ / về sớm (số lần, số phút), quên chấm ra, chấm ngoài ca, tổng giờ làm. Danh sách lần chấm từ máy theo ngày, mỗi lần kèm kết quả và lý do (bấm trùng, chưa gán mã, giờ máy sai…). Tình trạng máy (mất liên lạc, mã chưa gán) và nút tải file USB từ máy. Chủ và quản lý. |
| **Nghỉ phép** | Nhân viên: số ngày phép năm (được nghỉ, đã duyệt, đang chờ, còn lại), gửi đơn, xem trạng thái và lý do từ chối, rút đơn đang chờ. Quản lý: đơn chờ duyệt (kèm số phép còn lại trước đơn, ai tạo hộ), duyệt / từ chối, bảng ngày phép cả chi nhánh (phép năm, ốm, việc riêng, không lương), tất cả đơn trong năm, ghi đơn hộ, rút đơn đã duyệt chưa tới ngày. |
| **Báo cáo** | Chọn 7 / 30 ngày qua, hôm nay, ngày mai, 7 ngày tới. **Lấp lịch**: tỷ lệ, giờ còn trống, khung giờ vắng nhất; thanh lấp lịch từng người và biểu đồ theo giờ (di chuột xem số, có dạng bảng). Chỉ tính người làm dịch vụ (có ít nhất một dịch vụ trong ma trận kỹ năng): ca của lễ tân, telesale không phải giờ trống để mời khách. Xem trước ngày mai / tuần tới để biết giờ nào cần ưu đãi hay telesale gọi mời. **KTV & bác sĩ** (hoàn thành, doanh thu, khách quay lại, không đến, hủy), **người đặt lịch** (lịch đặt, tỷ lệ khách đến, doanh thu), **nguồn khách** (lịch theo kênh, khách mới theo nguồn), **trợ lý AI chat** (hội thoại, thời gian phản hồi đầu, tỷ lệ chuyển nhân viên và lý do, tỷ lệ hội thoại thành lịch), **đánh giá của khách** (điểm trung bình, tỷ lệ trả lời, phân bố số sao, điểm từng người, góp ý gần đây, danh sách cần gọi lại và nút "Đã gọi lại"). Chủ, quản lý, marketing, kế toán. |
| **Hoa hồng** | Theo tháng: tổng hoa hồng từng nhân viên (phần người làm, phần người bán), bấm vào xem từng lịch: khách, dịch vụ, số tiền khách trả (gạch giá niêm yết nếu có giảm), mức áp dụng và vì sao (riêng nhân viên / theo dịch vụ / mặc định). Cảnh báo lịch trong tháng chưa xử lý và dòng chưa có mức nào. **Chốt tháng** (chủ, quản lý, kế toán) khi tháng đã hết và mọi lịch đã hoàn thành / không đến / hủy: số liệu đóng băng, sửa mức hay sửa số tiền về sau không làm đổi; chỉ chủ **mở lại** được. Tải CSV. Kỹ thuật viên, bác sĩ, telesale, lễ tân chỉ thấy phần của mình. |
| **Cấu hình** | **Mô hình kinh doanh** (chi nhánh chạy mô hình nào, trường hồ sơ từng mô hình, doanh thu từng mô hình) · **Spa & chi nhánh** (tên spa mà AI dùng để tự giới thiệu; địa chỉ, hotline từng chi nhánh để AI chỉ đường và cho số gọi; link đánh giá Google mời khách sau khi chấm; thêm chi nhánh; tắt chi nhánh khi tạm đóng, chỉ được khi không còn lịch hẹn sắp tới hay kênh chat đang bật; không đổi được múi giờ khi đã có ca hoặc lịch) · **Dịch vụ & bảng giá** (AI chỉ báo giá theo bảng này; cảnh báo dịch vụ cần loại phòng/máy mà chi nhánh chưa có) · **Phòng & máy** (thêm, tạm tắt khi sửa chữa) · **Nhân viên** (hồ sơ, dịch vụ được làm và trình độ, chứng chỉ hành nghề, tạo tài khoản) · **Xếp ca** theo tuần (thêm một ca cho nhiều ngày, mẫu ca sáng/chiều, chép ca tuần trước, không hủy được ca đã kết thúc, đã chấm công hoặc còn lịch hẹn) · **Máy chấm công** (số serial, chỉ nhận từ IP, hướng dẫn cài trên máy, gán mã trên máy cho nhân viên, mã chưa gán kèm số lần chấm đang chờ) · **Tài khoản** (vai trò, giới hạn chi nhánh, khóa/mở, đặt lại mật khẩu; không tự sửa tài khoản mình; không tạo hay đổi được tài khoản thành chủ spa) · **Kênh chat & ZNS** (kết nối Messenger/Zalo/web chat, bật tắt AI từng kênh, mẫu ZNS nhắc lịch, hỏi đánh giá và cách điền tham số) · **Tri thức cho AI** · **Tổng đài** (kết nối Stringee / tổng đài khác, địa chỉ webhook, gán mã nhân viên, thời hạn giữ ghi âm, kịch bản chấm cuộc gọi) · **Báo cáo hằng ngày** (giờ gửi, người nhận qua Zalo, xem trước, gửi thử, lịch sử) · **Hoa hồng** (mức mặc định, theo dịch vụ, riêng từng nhân viên; % số tiền khách trả hoặc số tiền cố định mỗi lần; chỉ chủ sửa) · **Nhật ký thay đổi** (ai đổi giá, dịch vụ, mức hoa hồng, chốt / mở lại tháng, nhân viên, kỹ năng, ca làm, tài khoản, kênh chat, tri thức AI, thông tin spa/chi nhánh, lúc nào, từ gì sang gì; lọc theo loại; ghi tự động ở tầng dữ liệu nên không màn hình hay script nào bỏ sót được; mật khẩu và token chỉ ghi là "đã đổi"; quản lý bị giới hạn chi nhánh chỉ thấy chi nhánh mình và phần dùng chung). |

Lễ tân, telesale, quản lý, chủ thấy Hộp thư và Lịch hẹn; chủ và quản lý mở được Cấu hình, nhưng **chỉ chủ spa sửa được**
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
               inventory (nhà cung cấp, vật tư, lô, xuất nhập, labo, phiếu chi)
  services/    setup, catalog, employees, customers, shifts, attendance, bookings, reports,
               channels (webhook, intake), webchat (cài đặt widget), conversations (inbox), knowledge,
               outbox, reminders, commissions, daily_report, calls (tổng đài, chấm cuộc gọi),
               devices (máy chấm công), leave (nghỉ phép), feedback (đánh giá sau khi làm),
               finance (kế hoạch điều trị, phiếu thu, công nợ, chốt két), expenses (sổ chi, chi cố định,
               nhà cung cấp), inventory (định mức, nhập kho, tự trừ vật tư, kiểm kê, seri, labo),
               profit (lãi lỗ, phân tích, mặt yếu)
  ai/          agent (công cụ + vòng lặp), guardrails, runner (lease, xử lý nền)
  jobs.py      job nền: python -m spa.jobs
web/           giao diện quản lý (Vite + React + Tailwind): src/features/inbox, calendar, cashier, stock, calls, attendance, leave, reports, commission, settings
scripts/       seed_demo.py: dữ liệu mẫu; seed_commission.py: mức hoa hồng + tháng trước; seed_calls.py: tổng đài mẫu + một tuần cuộc gọi; seed_time_clock.py: máy chấm công mẫu + bốn ngày ca và lần chấm; seed_leave.py: đơn nghỉ phép mẫu; seed_feedback.py: đánh giá mẫu (một khách chấm thấp); seed_finance.py: dịch vụ nha khoa, kế hoạch điều trị, phiếu thu, chốt két mẫu; seed_stock.py: nhà cung cấp, labo, vật tư và định mức, nhập kho, đơn labo, một tháng phiếu chi; rotate_secrets.py: tạo / đổi khóa mã hóa bí mật; check_llm.py: thử key LLM; demo_website/: trang giả làm website spa để thử widget chat
spa/static/webchat/  widget chat nhúng website: loader.js, trang iframe (frame.html/js/css)
spa/static/feedback/ trang khách chấm điểm (page.html/js/css), phục vụ ở /f/<mã>
  api/routes/  một file cho mỗi nhóm API
  core/        copy từ interview: infrastructure, llm provider (OpenAI-compatible), metrics;
               llm/anthropic_provider.py: Claude; stt.py: chuyển giọng nói (FPT.AI, OpenAI-compatible)
alembic/       migration (0001 = P0, 0002 = P1 chat, 0003 = nhật ký thay đổi cấu hình, 0004 = hoa hồng, 0005 = báo cáo hằng ngày, 0006 = tổng đài, 0007 = máy chấm công, 0008 = mã hóa bí mật đã lưu, 0009 = nghỉ phép, 0010 = đánh giá của khách, 0011 = kế hoạch điều trị, phiếu thu, chốt két, 0012 = nhà cung cấp, kho, labo, sổ chi)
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

## Việc tiếp theo

1. Khi có key Anthropic: chạy thử 5 hội thoại, đọc điểm giám khảo cho khớp với đánh giá của người, rồi chạy cả bộ để
   có điểm gốc và chi phí thật (xem evals/chat_agent/README.md).
2. Khi có key Anthropic và dịch vụ chuyển giọng nói: nghe lại 10-20 cuộc gọi thật đã chấm, so với đánh giá của quản
   lý, chỉnh kịch bản; nối Stringee thật và kiểm tra chiều gọi / người nghe máy cuộc gọi đến.
3. Lắp một máy ZKTeco thật: kiểm tra bắt tay, lần chấm thời gian thực và lần máy gửi lại sau khi mất mạng; nếu máy dùng
   giao thức PUSH mới (`/iclock/registry`) thì bổ sung.
4. Kế toán giai đoạn 4: hóa đơn điện tử qua nhà cung cấp được cấp phép và câu hỏi thuế; cần biết spa là hộ kinh doanh
   hay công ty và đang dùng nhà cung cấp hóa đơn nào.
#   Q u a n - l y - d o a n h - n g h i e p 
 
 