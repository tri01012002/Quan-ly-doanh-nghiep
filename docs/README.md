# Hồ sơ bàn giao

Mỗi dòng là một yêu cầu trong hợp đồng và nơi tìm nội dung đó.

| Điều | Nội dung | Tài liệu |
|---|---|---|
| 2.1, 12.5, 15.4 | Hướng dẫn sử dụng theo từng nhóm người dùng | [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) |
| 2.1 | Kiến trúc, triển khai, sao lưu, khôi phục, bảo trì | [VAN_HANH.md](VAN_HANH.md) |
| 2.1 | Cấu trúc cơ sở dữ liệu | [tham-chieu/CO_SO_DU_LIEU.md](tham-chieu/CO_SO_DU_LIEU.md) |
| 2.1 | Tài liệu API | [tham-chieu/API.md](tham-chieu/API.md) |
| 2.9 | Định nghĩa chỉ số | [tham-chieu/CHI_SO.md](tham-chieu/CHI_SO.md) |
| 4.4 | Trợ lý chat: luồng hội thoại, kịch bản, cấu hình, vận hành, kiểm thử, nền tảng AI | [CHATBOT.md](CHATBOT.md) |
| – | Trợ lý AI cho nhân viên: gợi ý gọi, AI tự gọi, rà sổ, sao kê, bản tin điều hành | [TRO_LY_AI.md](TRO_LY_AI.md) |
| 6.3, 9, 10 | Quy trình truyền thông, fanpage, trang đăng ký | [QUY_TRINH_TRUYEN_THONG.md](QUY_TRINH_TRUYEN_THONG.md) |
| 8.1–8.5 | Bảo mật: tài khoản, cấp và thu hồi quyền, sự cố, rủi ro, nhà cung cấp | [BAO_MAT.md](BAO_MAT.md) |
| 8.2 | Quyền mặc định theo vai trò | [tham-chieu/PHAN_QUYEN.md](tham-chieu/PHAN_QUYEN.md) |
| 12.3, 12.4 | Kết quả kiểm thử | [KET_QUA_KIEM_THU.md](KET_QUA_KIEM_THU.md) |
| 8.5, 12.6, 15.4, 17 | Biên bản bàn giao, biên bản thử khôi phục, phiếu cấp quyền, phiếu sự cố, phiếu yêu cầu thay đổi | [BIEU_MAU.md](BIEU_MAU.md) |

Chạy thử trên máy: [HUONG_DAN_DEMO.md](HUONG_DAN_DEMO.md). Lịch sử và lý do thiết kế từng phần: [README.md](../README.md) ở thư mục gốc.

Bốn tệp trong `tham-chieu/` tạo từ mã nguồn. Sau khi đổi mã, chạy lại:

```powershell
.\.venv\Scripts\python scripts/make_reference_docs.py
```

**Chỗ phải điền trước khi ký bàn giao** được viết trong ngoặc vuông `[…]`: tên máy chủ, tên miền, người giữ khóa, nhà cung cấp. Phần mềm không tự biết những thông tin này.
