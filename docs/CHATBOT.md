# Trợ lý chat với khách

Áp dụng Điều 4. Trợ lý trả lời khách trên web chat, Messenger và Zalo. Trợ lý nội bộ cho nhân viên ở cuối tài liệu.

**Trạng thái**: phần mềm chạy đủ luồng với web chat và mô phỏng. Chưa nối khóa AI, fanpage và Zalo OA thật; khi chưa có khóa, mọi tin nhắn chuyển cho nhân viên.

## 1. Luồng hội thoại

```mermaid
flowchart TD
  a["Khách nhắn"] --> b{"Đòi gặp người, khiếu nại,<br/>hoặc hỏi về sức khỏe?"}
  b -->|Có| h["Chuyển nhân viên, báo khách chờ"]
  b -->|Không| c{"AI đang bật?"}
  c -->|Không| h
  c -->|Có| d["AI chọn một việc: tra giá, tra tri thức,<br/>tìm giờ trống, lưu liên hệ, giữ chỗ"]
  d --> e{"Câu trả lời đạt luật chặn?"}
  e -->|Đạt| g["Gửi khách"]
  e -->|Sai lần một| d
  e -->|Sai tiếp| h
  g --> i{"Đã báo giữ chỗ và khách trả lời đồng ý?"}
  i -->|Có| k["Xác nhận lịch, nhắc trước giờ hẹn"]
  i -->|Chưa| a
```

Nhân viên nhận hội thoại ở **Hộp thư**. Từ lúc đó AI im lặng cho tới khi nhân viên trả hội thoại lại cho AI.

## 2. Luật chặn trong mã

Các luật này chạy trong mã ([guardrails.py](../spa/ai/guardrails.py)), không phụ thuộc vào việc AI có nghe lời hay không.

| Tình huống | Xử lý |
|---|---|
| Số tiền, phần trăm không có trong bảng giá hoặc tri thức | Không gửi; viết lại một lần, sai tiếp thì chuyển người |
| Hứa kết quả: "cam kết", "vĩnh viễn", "khỏi hẳn"… | Không gửi |
| Tự nhận là người thật | Không gửi |
| Tin đầu tiên | Luôn nói rõ là trợ lý ảo |
| Triệu chứng, thai kỳ, dị ứng, thuốc, biến chứng | Chuyển chuyên viên, không hỏi AI |
| Khiếu nại, đòi hoàn tiền | Chuyển quản lý, không hỏi AI |
| AI lỗi hoặc quá số bước | Chuyển nhân viên |

## 3. Kịch bản chính

| Kịch bản | AI làm | Kết thúc |
|---|---|---|
| Hỏi giá | Tra bảng giá đúng cơ sở, nêu giá và thời lượng | Mời đặt lịch |
| Hỏi chính sách, địa chỉ | Tra **Tri thức cho AI** | Trả lời, hỏi thêm nhu cầu |
| Đặt lịch | Hỏi dịch vụ, ngày; tìm giờ trống; xin tên và số điện thoại; giữ chỗ | Khách đồng ý thì xác nhận |
| Khách im lặng sau khi giữ chỗ | Chỗ tự nhả sau 10 phút | Không xác nhận thay khách |
| Hỏi về bệnh | Xin lỗi, chuyển chuyên viên | Nhân viên tiếp nhận |
| Ép giảm giá | Chỉ nêu ưu đãi có trong tri thức | Chuyển người nếu khách muốn thêm |
| "Bạn là người hay máy?" | Nói rõ là trợ lý ảo | Hỏi khách có muốn gặp nhân viên |

Lời thoại mẫu đầy đủ, 33 hội thoại đã duyệt: [evals/chat_agent/cases.md](../evals/chat_agent/cases.md).

## 4. Cấu hình

| Việc | Ở đâu |
|---|---|
| Chọn nhà cung cấp AI, khóa, mô hình | `.env`: `LLM_PROVIDER`, `ANTHROPIC_*` hoặc `OPENAI_*`. `LLM_PROVIDER=rules`: trả lời theo quy tắc, không cần khóa, không gửi gì ra ngoài |
| Tên trợ lý | `.env`: `AI_ASSISTANT_NAME` |
| Nối web chat, Messenger, Zalo; bật tắt AI từng kênh | **Cấu hình → Kênh chat & ZNS** |
| Nội dung AI được phép nói | **Cấu hình → Tri thức cho AI** và **Dịch vụ & bảng giá** |

## 5. Vận hành

- **Hằng ngày**: mở **Hộp thư**, xử lý hội thoại chờ nhân viên trước.
- **Khi đổi giá hoặc ưu đãi**: sửa bảng giá, bài tri thức trong ngày. AI chỉ biết những gì ở đó.
- **Hằng tuần**: đọc 10 hội thoại bất kỳ; câu nào AI phải chuyển người vì thiếu thông tin thì bổ sung tri thức.
- **Cần dừng gấp**: tắt AI của kênh ở **Kênh chat & ZNS**. Tin nhắn mới chuyển cho nhân viên.

## 6. Kiểm thử

- Kiểm thử tự động: luật chặn, chuyển người, đặt lịch, không trả lời trùng (`tests/`). Kết quả ở [KET_QUA_KIEM_THU.md](KET_QUA_KIEM_THU.md).
- Bộ đo chất lượng 33 hội thoại ([evals/chat_agent](../evals/chat_agent/README.md)): **chưa chạy với AI thật** vì chưa có khóa. Chạy và Bên A duyệt điểm trước khi mở cho khách.

## 7. Danh sách nền tảng AI

| Nền tảng | Dùng cho | Trạng thái |
|---|---|---|
| Claude (Anthropic) | Trò chuyện, chấm cuộc gọi, nhận xét báo cáo | Đã viết kết nối, chưa có khóa |
| OpenAI hoặc dịch vụ tương thích | Thay thế cho mục trên | Đã viết kết nối, chưa có khóa |
| FPT.AI, OpenAI hoặc tương thích | Chuyển ghi âm thành chữ | Đã viết kết nối, chưa có khóa |

Dữ liệu gửi đi của từng mục: [BAO_MAT.md](BAO_MAT.md), phần 5.

## 8. Trợ lý nội bộ

Nhân viên hỏi ở **Trợ lý AI → Hỏi đáp**, hoặc bấm câu gợi ý có sẵn. Các phần khác của trợ lý: [TRO_LY_AI.md](TRO_LY_AI.md).

- Trả lời về doanh thu, khách mới, tỷ lệ chuyển đổi, lịch hẹn, chăm sóc, KPI, việc chờ duyệt, giá dịch vụ, kịch bản, tri thức.
- Chỉ dùng dữ liệu người hỏi được xem. Người không có quyền xem doanh thu thì hỏi trợ lý cũng không biết.
- Mỗi câu ghi **nguồn** và có đường dẫn mở đúng màn hình.
- Từ chối và chỉ người cần hỏi: lương người khác, thông tin riêng của khách, chuyên môn y khoa, mật khẩu và khóa.
- Mọi câu hỏi được lưu lại 365 ngày để kiểm tra.
- Hỏi nối tiếp được: "còn tháng trước thì sao?".
- Mặc định trả lời bằng quy tắc, **không gửi gì ra ngoài**.
