# Bảo mật và quản lý truy cập

Áp dụng Điều 8. Các lớp bảo vệ đã có trong mã: xem mục "Kế hoạch bảo mật hệ thống" ở [README.md](../README.md).

## 1. Danh mục tài khoản

Điền trước khi bàn giao, rà lại mỗi quý. **Không ghi mật khẩu hay khóa vào tài liệu này**; chỉ ghi nơi cất.

| Hệ thống | Chủ sở hữu | Người quản trị thứ hai | Hai lớp | Nơi cất khóa |
|---|---|---|---|---|
| Phần mềm quản lý (chủ spa) | Bên A `[tên]` | `[tên]` | Bắt buộc | `[trình quản lý mật khẩu]` |
| Máy chủ | Bên A `[tên]` | `[tên]` | Bắt buộc | `[…]` |
| Tên miền, DNS | Bên A `[tên]` | `[tên]` | Bắt buộc | `[…]` |
| Nơi lưu bản sao lưu thứ hai | Bên A `[tên]` | `[tên]` | Bắt buộc | `[…]` |
| Mã nguồn (GitHub) | `[…]` | `[…]` | Bắt buộc | `[…]` |
| Fanpage, Meta Business | Bên A `[tên]` | `[tên]` | Bắt buộc | `[…]` |
| Zalo OA | Bên A `[tên]` | `[tên]` | Bắt buộc | `[…]` |
| Tổng đài, SMS, AI, kế toán, T-VAN | Bên A `[tên]` | `[tên]` | Nên bật | `[…]` |

Quy tắc: mọi tài khoản đứng tên Bên A; mỗi hệ thống có ít nhất hai người quản trị; **không cá nhân nào giữ quyền quản trị một mình**.

Phần mềm chỉ cho **một tài khoản chủ spa**. Để không phụ thuộc một người, cất mã dự phòng hai lớp của tài khoản này ở nơi người thứ hai mở được khi khẩn cấp.

## 2. Quyền tối thiểu

- Quyền mặc định từng vai trò: [tham-chieu/PHAN_QUYEN.md](tham-chieu/PHAN_QUYEN.md). Chủ spa cấp thêm hoặc bớt ở **Cấu hình → Phân quyền**.
- Tài khoản nhân viên cơ sở nào chỉ gắn cơ sở đó.
- Kỹ thuật viên, phụ tá, marketing thấy số điện thoại khách dạng che.
- Hạ đơn giá, hoặc giảm quá 10%, chỉ quản lý và chủ spa làm được. Lễ tân nhập ở ô giảm giá (đến 10%) hoặc gửi xin duyệt.
- Không ai tự nhập lương, thưởng, ngày công, hoa hồng hay tỷ lệ hoa hồng của chính mình, trừ chủ spa. Tài khoản kế toán phải gắn với hồ sơ nhân viên thì phần mềm mới nhận ra "chính mình".
- **Chỉ chủ spa xóa được hồ sơ khách**, mỗi lần một người và phải ghi lý do; không cấp được quyền này cho ai khác, và không có chức năng xóa hàng loạt. Hồ sơ đã xóa chỉ bị ẩn, chủ và quản lý phục hồi được.
- Hồ sơ điều trị chỉ mở cho bác sĩ, kỹ thuật viên đã hoặc sắp làm cho khách, quản lý và chủ spa.

## 3. Cấp, đổi, thu hồi quyền

| Bước | Ai làm | Hạn |
|---|---|---|
| 1. Người cần quyền điền phiếu (mẫu ở [BIEU_MAU.md](BIEU_MAU.md)) | Quản lý trực tiếp ký | |
| 2. Chủ spa duyệt và tạo tài khoản hoặc đổi vai trò | Chủ spa | 1 ngày làm việc |
| 3. Người dùng đổi mật khẩu, bật hai lớp | Người dùng | Lần đăng nhập đầu |
| 4. Đổi vị trí công việc: đổi vai trò, bỏ quyền cũ | Chủ spa | Trong ngày |
| 5. Nghỉ việc: khóa tài khoản, giao lại khách và việc | Chủ spa | Ngay khi nghỉ |
| 6. Người kỹ thuật nghỉ: đổi các khóa người đó từng biết | Quản trị máy chủ | Trong ngày |
| 7. Rà toàn bộ tài khoản và quyền | Chủ spa | Mỗi quý |

Mọi thay đổi tài khoản và quyền tự ghi vào **Cấu hình → Nhật ký thay đổi**.

## 4. Theo dõi truy cập

**Cấu hình → Truy cập dữ liệu** ghi ai mở hồ sơ khách, hồ sơ điều trị, tệp, công nợ và xuất danh sách; giữ 365 ngày. Phần mềm báo chủ spa khi:

- một tài khoản mở nhiều hồ sơ bất thường trong một giờ;
- mở dữ liệu khách ngoài giờ làm việc;
- xuất danh sách lớn;
- nhiều lần đăng nhập sai.

Chủ spa đặt các ngưỡng này trên cùng trang. Đóng cảnh báo phải ghi rõ đó là việc gì.

### Bảo vệ trên màn hình

Trình duyệt **không chặn được chụp màn hình**. Các lớp dưới đây làm giảm dữ liệu bị lộ và cho biết từ ai. Chủ spa bật tắt ở **Cấu hình → Truy cập dữ liệu → Bảo vệ trên màn hình**.

| Lớp | Cách hoạt động |
|---|---|
| Che số trong danh sách | Bấm **Hiện số** mới thấy từng số, tự che lại sau 2 phút; bấm xem, gọi, chép đều ghi nhật ký. Quá gấp đôi ngưỡng "số khách mỗi giờ" thì phần mềm ngừng đưa số (trừ chủ spa) |
| Chữ chìm | Tên người dùng và giờ hiện mờ trên mọi màn hình |
| Không chọn, không chép | Áp dụng ở màn hình khách, trừ chủ spa. Người rành máy tính vẫn vượt được |
| Tự khóa màn hình | Sau 15 phút không ai dùng; mở lại bằng mật khẩu, việc đang làm dở vẫn còn |
| Tải tệp | Luôn phải ghi lý do; tên người, giờ, số dòng và lý do vào nhật ký |

Trang của từng khách vẫn hiện đủ số; mỗi lần mở được ghi lại. Ảnh hồ sơ điều trị và nội dung chat với khách không bị che.

Phần mềm không thay được: cam kết bảo mật có chữ ký của từng nhân viên (nhờ luật sư soạn), mỗi người một tài khoản, khóa tài khoản ngay khi nghỉ việc.

## 5. Dữ liệu gửi cho AI bên ngoài

| Chức năng | Mặc định | Dữ liệu gửi đi khi bật |
|---|---|---|
| Trợ lý chat với khách (`LLM_PROVIDER`) | Tắt | Hội thoại với khách (có thể có tên, số điện thoại khách tự nhắn) và bảng giá, tri thức của spa |
| Chấm cuộc gọi (`LLM_PROVIDER`) | Tắt | Bản chữ của cuộc gọi, tiêu chí chấm, bảng giá |
| Nhận xét trong báo cáo hằng ngày (`LLM_PROVIDER`) | Tắt | Số liệu tổng hợp trong ngày |
| Hỏi đáp nội bộ | Tắt | Câu hỏi đã bỏ số điện thoại, email; số liệu tổng hợp. Không gửi tên khách, hồ sơ điều trị |
| Lời thoại cho telesale | Tắt | Nhu cầu của khách, nguồn khách, tên dịch vụ. Không gửi tên, số điện thoại |
| Nhận xét sổ sách, phân loại chi phí | Tắt | Loại việc cần kiểm tra và tổng tiền; nội dung phiếu chi đã bỏ dãy số dài |
| Nhận xét bản tin điều hành | Tắt | Số liệu tổng hợp. Không gửi tên khách, tên nhân viên |
| AI tự gọi điện (tổng đài, không phải Claude) | Tắt | Số điện thoại, tên khách, giờ hẹn. Không nêu dịch vụ |
| Chuyển ghi âm thành chữ (`STT_PROVIDER`) | Tắt | Tệp ghi âm cuộc gọi |

Phần mềm không gửi hồ sơ điều trị, phim, ảnh sang AI. Tuy vậy khách có thể tự nhắn hoặc nói tình trạng sức khỏe. Tin nhắn có từ khóa về triệu chứng, bệnh, thuốc được chuyển thẳng cho nhân viên và không hỏi AI, nhưng cách nói khác có thể lọt qua, và ghi âm cuộc gọi không được lọc. Vì vậy, trước khi bật từng mục, Bên A duyệt bằng văn bản và ký thỏa thuận xử lý dữ liệu với nhà cung cấp.

## 6. Nhà cung cấp

| Dịch vụ | Phần mềm đã sẵn cổng | Nhà cung cấp đã chọn | Hợp đồng, thỏa thuận dữ liệu |
|---|---|---|---|
| Máy chủ | Bất kỳ máy Linux có Docker | `[…]` | `[…]` |
| AI trò chuyện | Claude, OpenAI hoặc tương thích | `[…]` | `[…]` |
| Chuyển giọng nói | FPT.AI, OpenAI hoặc tương thích | `[…]` | `[…]` |
| Tổng đài | Stringee, hoặc tổng đài khác gửi webhook | `[…]` | `[…]` |
| Zalo OA, ZNS | Zalo | Zalo | `[…]` |
| Messenger, fanpage | Meta | Meta | `[…]` |
| SMS mã đăng nhập app | Cổng HTTP chung | `[…]` | `[…]` |
| Phần mềm kế toán | Cổng thử (sandbox) | `[Bên A chọn]` | `[…]` |
| Hóa đơn điện tử | Xuất tệp, gửi tay | `[T-VAN]` | `[…]` |

## 7. Xử lý sự cố

Người nhận tin đầu tiên: `[tên, số điện thoại]`. Người thay: `[tên, số điện thoại]`.

| Bước | Việc | Hạn |
|---|---|---|
| 1. Ghi nhận | Mở phiếu sự cố, ghi giờ phát hiện và người báo | Ngay |
| 2. Chặn | Khóa tài khoản liên quan; cần thì ngắt máy chủ khỏi Internet | 1 giờ |
| 3. Giữ bằng chứng | Sao lưu cơ sở dữ liệu và log **trước khi** sửa | 2 giờ |
| 4. Đánh giá | Dữ liệu nào, của bao nhiêu khách, từ lúc nào, qua đường nào | 24 giờ |
| 5. Báo | Bên A; cơ quan chuyên trách và khách bị ảnh hưởng theo luật | 72 giờ kể từ khi phát hiện |
| 6. Khôi phục | Từ bản sao lưu, theo [VAN_HANH.md](VAN_HANH.md) | Theo RTO |
| 7. Rút kinh nghiệm | Nguyên nhân, việc sửa, cập nhật sổ rủi ro | 7 ngày |

Nhờ luật sư xác nhận hạn 72 giờ và mẫu báo theo quy định đang có hiệu lực.

**Lộ dữ liệu**
- Tài khoản bị chiếm: khóa tài khoản, xem **Truy cập dữ liệu** để biết đã mở và xuất gì.
- Lộ `SECRET_KEY`: đổi khóa, mọi người phải đăng nhập lại.
- Lộ `DATA_ENCRYPTION_KEYS`: xoay khóa bằng `scripts/rotate_secrets.py`, rồi đổi mọi token kênh và tổng đài.
- Lộ `BACKUP_ENCRYPTION_KEY`: tạo khóa mới, tạo bản sao lưu mới, hủy các bản mã hóa bằng khóa cũ mà người lạ có thể lấy được.

**Mất dữ liệu**
- Xóa nhầm khách: **Khách hàng**, phục hồi hồ sơ đã xóa.
- Xóa nhầm tài liệu: **Tài liệu → Thùng rác**, trong 30 ngày.
- Hỏng cơ sở dữ liệu hoặc ổ đĩa: dừng API, khôi phục bản sao lưu mới nhất, nhập lại phần phát sinh sau bản đó.

## 8. Sổ rủi ro

Mức do Bên B đề xuất, Bên A duyệt.

| Rủi ro | Khả năng | Ảnh hưởng | Đang giảm bằng | Còn phải làm |
|---|---|---|---|---|
| Nhân viên mang danh sách khách đi | Trung bình | Cao | Che số, quyền xuất riêng, ghi truy cập, cảnh báo | Đặt ngưỡng phù hợp; cam kết bảo mật trong hợp đồng lao động |
| Lộ mật khẩu tài khoản xem tiền | Trung bình | Cao | Hai lớp, khóa khi sai nhiều, thu hồi phiên | Bật hai lớp cho mọi vai trò |
| Mất máy chủ hoặc ổ đĩa | Thấp | Cao | Sao lưu mã hóa hằng ngày | Đặt `BACKUP_COPY_DIR`; diễn tập khôi phục PostgreSQL trên máy chủ thật |
| Mất khóa sao lưu | Thấp | Rất cao | Tách khóa khỏi bản sao lưu | Hai người giữ khóa |
| Mã độc chèn vào trang lấy token | Thấp | Cao | CSP, không chèn HTML của khách | Chuyển token sang cookie `HttpOnly` |
| Lỗ hổng chưa biết | Trung bình | Cao | Kiểm thử tự động về quyền và phạm vi | Thuê bên độc lập kiểm thử xâm nhập |
| Trợ lý chat trả lời sai | Trung bình | Trung bình | Luật chặn trong mã, chuyển người | Chạy bộ đo 33 hội thoại với khóa AI thật |
| Dữ liệu mẫu và ghi âm mẫu còn trong lịch sử Git | Chắc chắn | Thấp nếu chỉ là mẫu | `.gitignore` chặn tệp mới | Xác nhận không có dữ liệu thật, gỡ khỏi lịch sử |
| Gọi khách đã từ chối | Thấp | Trung bình | Phần mềm loại khỏi mọi danh sách tự động | Đối chiếu danh sách không quảng cáo quốc gia |
