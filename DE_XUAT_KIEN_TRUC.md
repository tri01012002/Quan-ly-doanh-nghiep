# Đề xuất kiến trúc — Hệ thống AI quản lý & marketing cho Spa / Nha khoa

> Bản nháp v0.1 — 10/12/2026. Viết dựa trên ý tưởng ban đầu và khảo sát mã nguồn
> `interview/AI-Interviewer-Adaptive-Multimodal-AI-Interview-Platform` (gọi tắt là **interview**).

---

## 0. Những điểm cần điều chỉnh trước khi thiết kế

Ba ý trong bản ý tưởng sẽ gây rủi ro pháp lý hoặc không làm được về kỹ thuật. Bên dưới mỗi ý là cách thay thế
để vẫn đạt cùng mục tiêu kinh doanh.

### 0.1 "Biết ai vừa tìm kiếm spa/nha khoa trên TikTok, Facebook rồi nhắn tin cho họ"

- **Không có cách hợp lệ để lấy lịch sử tìm kiếm của người khác.** Meta và TikTok không cung cấp API nào cho
  việc này. Các repo trên GitHub chỉ là công cụ cào (scrape) **nội dung công khai** như bài đăng, bình luận. Chúng
  vi phạm điều khoản nền tảng, và fanpage hoặc tài khoản quảng cáo của spa có thể bị khóa vĩnh viễn.
- **Messenger không cho Page nhắn trước cho người lạ.** Page chỉ được trả lời trong 24 giờ sau khi khách nhắn
  trước. Nếu nhắn bằng tài khoản cá nhân ảo thì đó là spam, và các tài khoản này sẽ bị khóa hàng loạt.
- **Pháp lý tại Việt Nam:** Luật Bảo vệ dữ liệu cá nhân (hiệu lực 01/01/2026) và Nghị định 13/2023 yêu cầu có sự
  đồng ý của người dùng trước khi thu thập dữ liệu để làm marketing. Nghị định 91/2020 cấm tin nhắn và cuộc gọi
  quảng cáo khi người nhận chưa đồng ý. Mức phạt nặng, nên xác nhận lại với luật sư.

**Thay thế hợp lệ, cho cùng kết quả "tiếp cận đúng người đang có nhu cầu":**

| Kênh | Cách hoạt động | Mức độ nhu cầu |
|---|---|---|
| Google Search Ads + Google Maps | Hiện quảng cáo khi người dùng gõ "niềng răng gần đây", "spa trị mụn quận 3"… | Rất cao |
| Facebook/Instagram/TikTok Ads | Nền tảng tự nhắm người quan tâm spa/nha khoa (gồm cả hành vi tìm kiếm, nhưng xử lý nội bộ, hợp pháp) | Cao |
| Quảng cáo Click-to-Messenger / Click-to-Zalo | Khách bấm quảng cáo rồi **tự nhắn trước**, sau đó AI tiếp nhận ngay | Cao |
| Lead Ads (form có tick đồng ý) | Khách để lại số điện thoại kèm sự đồng ý, sau đó AI gọi lại trong vòng 1–2 phút | Cao |
| Comment-to-DM trên bài của chính Page | Khách bình luận "giá?", Page gửi 1 tin nhắn riêng (Private Reply API cho phép) | Trung bình–cao |
| Retargeting (Pixel + Conversions API) | Bám lại người đã vào web hoặc nhắn tin nhưng chưa đặt lịch | Cao |
| Zalo OA + ZNS | Nhắc lịch, chăm sóc sau dịch vụ cho khách đã có số điện thoại | Khách cũ |

→ Phần "AI marketing" nên tập trung vào: **AI tạo nội dung & mẫu quảng cáo, tối ưu ngân sách, và nhất là phản hồi
tức thì 24/7** cho mọi khách nhắn tin hoặc để lại số. Tốc độ phản hồi là yếu tố quyết định tỷ lệ chốt lịch.

### 0.2 "AI nói chuyện như người thật, tránh bị phát hiện là AI"

Phần **văn phong tự nhiên, gần gũi, xưng "em – chị"** thì làm được và nên làm. Phần **cố tình che giấu là AI** thì
tôi không thiết kế, vì các lý do sau:
- Đây là lừa dối khách hàng. Trong lĩnh vực nha khoa và thẩm mỹ, khách đang hỏi về sức khỏe và chi phí lớn. Khi họ
  phát hiện ra, uy tín spa mất rất nhanh, nhất là khi bị chụp màn hình lên mạng.
- Luật Trí tuệ nhân tạo của Việt Nam (thông qua cuối 2025) có nghĩa vụ minh bạch khi người dùng tương tác với AI.
  Chính sách Messenger cũng yêu cầu có lối chuyển sang người thật. Nên xác nhận chi tiết với luật sư.

**Cách làm đề xuất:** AI có persona riêng, ví dụ "Linh – trợ lý tư vấn của [Tên Spa]". AI nói chuyện tự nhiên, không
máy móc, và **trả lời thật nếu khách hỏi "em là người hay máy"**. Khi khách muốn, hoặc khi câu hỏi vượt phạm vi
(chẩn đoán y khoa, khiếu nại, giảm giá ngoài chính sách), AI chuyển ngay cho nhân viên. Thực tế cho thấy khách quan
tâm đến việc được trả lời nhanh và đúng hơn là việc người trả lời là ai.

### 0.3 Gọi điện chủ động

- **Gọi vào (inbound):** AI nghe máy hotline khi không có nhân viên trực. Làm được, rủi ro thấp.
- **Gọi ra (outbound):** chỉ gọi cho số **khách đã đồng ý**, gồm form có tick đồng ý, khách đã đặt lịch, và khách
  cũ chưa từ chối nhận liên lạc. Phải có danh sách "không gọi lại" và giới hạn khung giờ gọi.
- **Cuộc gọi qua Messenger:** hiện chưa chắc Meta mở API để bot tự nghe cuộc gọi Messenger. Hướng chắc chắn là
  **hotline qua tổng đài SIP** (Stringee, VNPT, Viettel, FPT…), sau đó nối vào AI voice. Trong tin nhắn Messenger,
  AI có thể đề nghị "em gọi lại cho chị qua số … nhé".

---

## 1. Tổng quan kiến trúc

```
                    ┌──────────────── KÊNH KHÁCH HÀNG ─────────────────┐
  Messenger · Instagram · Zalo OA · TikTok DM* · Web chat · Hotline (SIP) · Lead Ads webhook
                    └──────────────────────┬───────────────────────────┘
                                           ▼
                         Channel Gateway (webhook → hàng đợi Redis/Celery)
                                           ▼
 ┌──────────────────────── AI CONVERSATION ENGINE (LangGraph) ────────────────────────┐
 │ intent → trích slot (dịch vụ, ngân sách, thời gian, SĐT) → RAG bảng giá/FAQ        │
 │ → kiểm tra lịch trống → đề xuất giờ → giữ chỗ → xác nhận → guardrail → trả lời     │
 │ Voice: STT streaming ↔ LLM ↔ TTS tiếng Việt (tái sử dụng voice/ của interview)      │
 │ Handoff: chuyển nhân viên thật (inbox chung)                                        │
 └───────────────┬──────────────────────────────┬─────────────────────────────────────┘
                 ▼                              ▼
   BOOKING ENGINE (tái sử dụng            CRM khách hàng: hồ sơ, liệu trình,
   scheduling của interview)              lịch sử, đồng ý marketing, nguồn lead
                 ▼                              ▼
 ┌──────────────────────────── HR & VẬN HÀNH ───────────────────────────────┐
 │ Nhân viên · Ca làm · Chấm công · Kỹ năng/chứng chỉ · Hoa hồng · KPI      │
 └──────────────────────────────────┬──────────────────────────────────────┘
                                    ▼
          Dashboard quản lý · Báo cáo AI hằng ngày · Cảnh báo
```
\* TikTok DM API rất hạn chế, nên ưu tiên dùng TikTok Lead Ads.

**Điểm nối giữa HR và Marketing:** booking engine biết **khung giờ nào của kỹ thuật viên hay bác sĩ còn trống**. Từ
đó hệ thống tự đề xuất ưu đãi "giờ vàng" để lấp lịch, và telesale (người hoặc AI) ưu tiên mời khách vào các khung
này. Đây là chức năng tạo ra doanh thu trực tiếp.

---

## 2. Tái sử dụng từ dự án interview

Dự án interview có nền tảng kỹ thuật tốt (FastAPI, PostgreSQL + Alembic, Redis, Celery, LangGraph, multi-tenant,
audit, kiểm thử bài bản). Khoảng 50–60% phần hạ tầng có thể dùng lại.

| Thành phần trong interview | Dùng cho hệ thống spa | Mức tái sử dụng | Cần sửa |
|---|---|---|---|
| `voice/contracts.py`, `voice/providers.py`, `voice/session.py` (protocol, VAD/STT/TTS, AnswerRunner, idempotency theo `utterance_id`, cancel, giới hạn buffer) | AI voice tư vấn qua hotline/web | Cao | Xem mục 2.1 |
| `apps/api/websocket/interview.py` (`_VoiceConnection`, xác thực WS) | Kết nối voice web / cầu nối tổng đài | Cao | Đổi `interview_id` → `conversation_id` |
| `agents/interview_agent/graph` (LangGraph: analyze → extract → gaps → decide → retrieve → generate → validate) | Đồ thị hội thoại tư vấn bán hàng | Trung bình (giữ khung, viết lại node) | analyze→intent, extract_evidence→trích slot, identify_gaps→slot còn thiếu, generate_question→câu trả lời, validate_question→guardrail giá/y khoa, finish→đặt lịch/handoff |
| `rag/` (parser PDF/DOCX/XLSX, chunking, indexing, retrieval, đánh giá RAG) | Bảng giá, quy trình dịch vụ, FAQ, chính sách bảo hành; trợ lý nội quy cho nhân viên | Cao | Thay corpus |
| `services/candidate_availability_service.py` + `interview_scheduling_service.py` (khung giờ, **reservation, mutex, `exclusive_resources`, idempotency_key, reschedule theo version**) | **Booking engine**: KTV/bác sĩ = interviewer, phòng/ghế nha/máy laser = exclusive_resources | **Rất cao**, đây là phần đáng giá nhất | Thêm ca làm, kỹ năng, thời lượng dịch vụ, buffer dọn phòng |
| `services/candidate_communication_service.py` + `email_provider.py` (outbox bền vững, retry, template, trạng thái gửi) | Nhắc lịch, chăm sóc sau dịch vụ qua Zalo ZNS / SMS / Messenger | Cao | Thêm provider ZNS/SMS/Messenger, kiểm tra consent trước khi gửi |
| `recruitment_campaign_*` (orchestrator, worker, lease, approval) | (1) Chiến dịch chăm sóc/tái kích hoạt khách; (2) **module tuyển dụng HR** dùng gần như nguyên vẹn | Cao | Đổi đối tượng candidate → customer |
| `interview_turns` + `services/turn_state.py` | Lưu tin nhắn/lượt hội thoại, idempotent | Cao | Đổi tên bảng |
| `organizations`, `organization_memberships`, `tenant_authorization.py` | Nhiều chi nhánh, phân quyền theo vai trò | Cao | Thêm vai trò: telesale, lễ tân, KTV, bác sĩ, marketing, quản lý |
| `access_audit`, `retention_policy.py`, `candidate_data_deletion.py` | Tuân thủ Luật BVDLCN: nhật ký truy cập hồ sơ, xóa dữ liệu khi khách yêu cầu | Cao | Hồ sơ nha khoa có quy định lưu trữ riêng |
| `infrastructure/` (rate limiter, distributed lock, provider circuit breaker, Redis store), `utils/metrics.py`, `logger.py` | Giữ nguyên | Rất cao | — |
| `integrations/llm_providers/provider.py` (`generate_structured`, retry, mock) | Giữ nguyên | Rất cao | — |
| `AI_platform_UI` (React: TranscriptPanel, MessageList, ChatInput, AiSpeaking) | Màn hình **giám sát hội thoại AI realtime** cho quản lý, widget chat web | Trung bình | Bỏ phần phòng phỏng vấn/avatar 3D |
| Đánh giá năng lực, CV parser, competency | Chỉ dùng cho module tuyển dụng | Thấp | — |

### 2.1 Lưu ý khi đưa voice vào telesale

1. **Độ trễ:** pipeline hiện tại xử lý theo lượt. Hệ thống chờ `audio.end`, upload lên AssemblyAI rồi poll kết quả,
   nên mất vài giây mỗi lượt. Gọi điện cần dưới 1 giây, vì vậy phải dùng **STT streaming** hoặc **mô hình
   speech-to-speech realtime**. Có thể cắm vào sau cùng `STTProvider`/`TTSProvider` protocol mà không phải viết lại
   session.
2. **Ngắt lời (barge-in):** khách hay nói chen. Cần dừng TTS ngay khi VAD phát hiện khách nói. `utterance.cancel`
   đã có, chỉ cần nối thêm vào VAD.
3. **Tiếng Việt:** `ElevenLabsTTSProvider` đang để mặc định `eleven_monolingual_v1`, model này chỉ hỗ trợ tiếng Anh.
   Cần chuyển sang model đa ngôn ngữ hoặc nhà cung cấp TTS tiếng Việt (FPT.AI, Viettel AI, Zalo AI…), và test giọng
   miền Nam/Bắc theo khách hàng mục tiêu.
4. **Âm thanh tổng đài:** audio điện thoại là 8 kHz μ-law, trong khi protocol hiện tại cố định PCM16/16 kHz. Cần
   thêm một adapter resample ở cầu nối SIP.
5. **Ghi âm và đồng ý:** báo khách "cuộc gọi được ghi âm để nâng cao chất lượng dịch vụ" ngay đầu cuộc gọi.

---

## 3. Module HR & vận hành (tham khảo Odoo, bổ sung đặc thù spa)

### 3.1 Có nên dùng Odoo không?

**Khuyến nghị: không fork Odoo.** Nên lấy mô hình dữ liệu HR của Odoo làm tham khảo và xây trên nền interview, vì:
- Odoo có framework và ORM riêng. Nếu ghép vào sẽ phải duy trì hai stack song song với FastAPI/SQLAlchemy.
- Các module quan trọng với spa là **Appointment** và **Payroll**, nhưng chúng nằm ở bản Enterprise (trả phí). Bản
  Community phải dùng module OCA thay thế.
- Lõi giá trị của hệ thống là booking, KPI và AI. Phần này dù sao cũng phải tự viết.

Nếu sau này cần kế toán hoặc kho đầy đủ, có thể dùng Odoo/MISA làm hệ thống kế toán và đồng bộ qua API.

### 3.2 Chức năng HR cơ bản (tương đương Odoo)

- Hồ sơ nhân viên, phòng ban, chức vụ, hợp đồng, tài liệu đính kèm
- Ca làm việc và xếp ca: ca cố định, ca xoay, đổi ca, đăng ký ca
- **Chấm công:** máy vân tay/FaceID (ví dụ ZKTeco có SDK) hoặc app check-in với điều kiện wifi spa + GPS + selfie
- Nghỉ phép: loại phép, duyệt nhiều cấp, số ngày còn lại
- Lương: lương cứng, phụ cấp, OT, phạt, **hoa hồng**
- Tuyển dụng: dùng lại module recruitment của interview
- Đánh giá định kỳ (appraisal)

### 3.3 Chức năng đặc thù spa / nha khoa (đề xuất thêm)

- **Ma trận kỹ năng:** KTV nào được làm dịch vụ nào, ở cấp độ nào. Booking chỉ xếp người đủ chuyên môn.
- **Chứng chỉ hành nghề:** quản lý chứng chỉ của bác sĩ nha khoa và KTV phun xăm/laser, cảnh báo trước khi hết hạn.
- **Hoa hồng theo "tua"/dịch vụ/liệu trình:** tính tự động khi hóa đơn hoàn tất. Hỗ trợ chia hoa hồng khi nhiều
  người cùng làm và khi telesale là người mang khách về.
- **Định mức vật tư tiêu hao theo dịch vụ,** để phát hiện KTV dùng vượt định mức.
- **Phòng, ghế, máy là tài nguyên có lịch,** ví dụ chỉ có 1 máy laser thì không thể nhận 2 khách cùng giờ.
- **SOP và đào tạo:** quy trình chuẩn từng dịch vụ, kèm trợ lý AI nội bộ trả lời "quy trình X làm thế nào" (dùng
  RAG của interview).
- **Đánh giá của khách sau dịch vụ** (qua Zalo ZNS), gắn với từng KTV.

### 3.4 KPI theo bộ phận

| Bộ phận | KPI chính | Nguồn dữ liệu tự động |
|---|---|---|
| **Telesale** | Số cuộc gọi, tỷ lệ kết nối, thời lượng, **số lịch đặt được**, **tỷ lệ khách đến (show-up)**, doanh thu từ lịch đã đặt, điểm chất lượng cuộc gọi do AI chấm theo kịch bản | Tổng đài SIP (CDR + ghi âm), booking |
| **Lễ tân** | Check-in đúng giờ, thời gian khách chờ, tỷ lệ no-show sau nhắc lịch, số lần upsell tại quầy, chênh lệch thu chi cuối ca | Booking, POS |
| **Kỹ thuật viên** | Số ca thực hiện, doanh thu, **tỷ lệ khách quay lại**, điểm đánh giá, khiếu nại, thời gian làm so với chuẩn, tỷ lệ bán thêm liệu trình, vật tư dùng so với định mức | Booking, hóa đơn, khảo sát |
| **Bác sĩ nha khoa** | Số ca, loại thủ thuật, **tỷ lệ chốt kế hoạch điều trị sau tư vấn**, tỷ lệ tái khám đúng hẹn, ca bảo hành/làm lại | Hồ sơ điều trị, booking |
| **Marketing** | Chi phí/lead (CPL), chi phí/khách đến (CPA), **ROAS** theo kênh/chiến dịch, tỷ lệ lead → lịch → đến → chi tiêu | Ads API, CRM (gắn nguồn lead) |
| **AI agent** | Thời gian phản hồi, tỷ lệ đặt lịch, tỷ lệ chuyển sang người thật, khiếu nại, chi phí mỗi hội thoại | Conversation engine |
| **Toàn spa** | **Tỷ lệ lấp lịch (utilization %)** theo KTV/bác sĩ/phòng/khung giờ, doanh thu/giờ, đi trễ/về sớm/quên chấm công | Ca làm, chấm công, booking |

**Báo cáo AI hằng ngày cho chủ spa** (gửi qua Zalo lúc 21h), ví dụ:
> "Hôm nay 42 lịch, đến 37 (88%). KTV Hoa kín 100%, KTV Mai chỉ đạt 40%. Ngày mai 14h–17h còn 9 slot trống, đề xuất
> chạy ưu đãi giờ vàng. Telesale Tuấn gọi 120 cuộc, đặt 3 lịch, thấp bất thường so với trung bình 9; nên nghe lại
> ghi âm. Có 2 nhân viên đi trễ quá 15 phút."

---

## 4. Module AI Marketing & Telesale

### 4.1 Luồng chính

```
Quảng cáo (FB/IG/TikTok/Google) ──► khách nhắn tin / để lại số (kèm đồng ý)
        ▼
AI phản hồi < 10 giây (chat) hoặc gọi lại < 2 phút (voice)
        ▼
Tư vấn: hỏi nhu cầu → báo giá theo bảng giá (RAG, không bịa) → xử lý từ chối
        ▼
Tra lịch trống thật → giữ chỗ 10 phút → xác nhận → nhắc lịch (ZNS: 1 ngày & 2 giờ trước)
        ▼
Sau dịch vụ: hỏi cảm nhận → nhắc liệu trình buổi tiếp → mời đánh giá Google
        ▼
Khách lâu không quay lại (chỉ khách đã đồng ý): chiến dịch tái kích hoạt
```

### 4.2 Các AI agent

1. **Agent tư vấn chat:** đa kênh, có persona, dùng RAG bảng giá, tự đặt lịch.
2. **Agent voice:** nghe hotline ngoài giờ hoặc khi tất cả máy bận, gọi lại lead mới, gọi nhắc lịch.
3. **Agent QA telesale:** phân tích ghi âm của nhân viên, chấm điểm theo kịch bản, gợi ý cải thiện.
4. **Agent nội dung:** viết bài, caption, kịch bản video TikTok, nhiều phiên bản mẫu quảng cáo để A/B test. Có bước
   **người duyệt trước khi đăng**, vì quảng cáo dịch vụ y tế/thẩm mỹ phải tuân thủ Luật Quảng cáo và chính sách
   Meta (không cam kết kết quả, không ảnh before/after gây hiểu nhầm).
5. **Agent tối ưu quảng cáo:** đọc dữ liệu Ads API và CRM, đề xuất tăng/giảm ngân sách. Giai đoạn đầu **chỉ đề xuất,
   người bấm duyệt**.
6. **Agent lấp lịch:** thấy khung trống ngày mai thì đề xuất ưu đãi hoặc danh sách khách nên mời.

### 4.3 Guardrail bắt buộc

- Giá chỉ lấy từ bảng giá trong hệ thống, không để LLM tự nghĩ ra.
- Không chẩn đoán hay cam kết kết quả y khoa. Gặp câu hỏi chuyên môn thì chuyển bác sĩ.
- Giảm giá chỉ trong khung chính sách đã cấu hình.
- Kiểm tra consent và danh sách không liên lạc trước mọi tin nhắn hoặc cuộc gọi chủ động.
- Mọi hội thoại đều lưu lại và quản lý xem được realtime (dùng UI transcript của interview).

---

## 5. Lộ trình đề xuất

| Giai đoạn | Nội dung | Giá trị |
|---|---|---|
| **P0 — Nền tảng** | Tách khung dự án từ interview (infra, auth, tenant, LLM, RAG). Dữ liệu: nhân viên, dịch vụ, khách hàng. **Booking engine** dựa trên scheduling. Ca làm và chấm công. Dashboard lấp lịch | Quản lý lịch và nhân sự ngay |
| **P1 — Chat AI inbound** | Messenger + Zalo OA + web chat, RAG bảng giá, đặt lịch tự động, inbox chung để handoff, nhắc lịch ZNS | Trả lời 24/7, tăng tỷ lệ chốt |
| **P2 — KPI & hoa hồng** | KPI theo bộ phận, tính hoa hồng, báo cáo AI hằng ngày, tích hợp tổng đài cho telesale người thật (CDR + ghi âm) | Minh bạch hiệu suất |
| **P3 — Voice AI** | Nâng voice lên streaming tiếng Việt, AI nghe hotline, gọi lại lead có đồng ý, QA cuộc gọi | Không bỏ lỡ cuộc gọi |
| **P4 — Marketing automation** | Lead Ads/CTWA webhook, Conversions API, agent nội dung và tối ưu ngân sách, chiến dịch lấp lịch | Giảm chi phí/khách |

Lý do làm booking trước: mọi chức năng AI đều cần một nguồn lịch trống đáng tin cậy.

---

## 6. Câu hỏi cần chủ spa trả lời

1. Hiện có bao nhiêu chi nhánh? Bao nhiêu nhân viên ở mỗi bộ phận?
2. Đang dùng phần mềm gì (quản lý spa, nha khoa, POS, máy chấm công)? Có cần chuyển dữ liệu cũ sang không?
3. Kênh nào đang mang về nhiều khách nhất: Facebook, TikTok, Zalo, Google hay khách giới thiệu?
4. Đã có tổng đài/hotline chưa, và của nhà cung cấp nào?
5. Cách tính hoa hồng hiện tại (theo tua, % doanh thu, theo liệu trình…)?
6. Hồ sơ nha khoa (phim X-quang, sơ đồ răng) có cần quản lý trong hệ thống này không, hay đã có phần mềm nha khoa riêng?
