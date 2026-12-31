// NỘI DUNG CỦA WEBSITE APEC: ảnh đầu trang, ưu đãi, bác sĩ, kết quả trước và sau, cảm nhận của khách.
//
// Cách thêm:
//   1. Chép ảnh vào thư mục websites/apec-v2/photos (tên không dấu, không khoảng trắng, ví dụ bs-minh.jpg).
//   2. Thêm một dòng vào đúng danh sách bên dưới, bắt chước dòng "Ví dụ". Nhớ dấu phẩy ở cuối dòng.
//   3. Lưu file, dựng lại website.
// Danh sách còn rỗng [] thì phần đó tự ẩn trên website, không hiện ô trống.
// Ảnh và lời của khách chỉ đăng khi khách đã đồng ý bằng văn bản.
const CONTENT = {

  // Ảnh băng chuyền ở đầu trang chủ, chạy theo đúng thứ tự, mỗi ảnh 5 giây.
  //   photo: ảnh nền ngang 1600x1000, hiện mờ phía sau.
  //   lens: ảnh nét trong khung kính ở giữa, 920x1076. Bỏ trống thì khung lấy phần giữa của ảnh nền.
  //   Ảnh dau-6 đến dau-9 lấy từ Pexels (dùng miễn phí cho thương mại): 4270940, 4269493, 5355906, 4269681.
  //   tall: ảnh dọc 900x1300 cho điện thoại, phần chính ở khoảng một phần ba phía trên.
  hero: [
    { photo: "photos/dau-1.jpg", lens: "photos/dau-1-khung.jpg", tall: "photos/dau-1-doc.jpg", title: "Khám tổng quát" },
    { photo: "photos/dau-2.jpg", lens: "photos/dau-2-khung.jpg", tall: "photos/dau-2-doc.jpg", title: "Tư vấn trực tiếp 1:1" },
    { photo: "photos/dau-6.jpg", lens: "photos/dau-6-khung.jpg", tall: "photos/dau-6-doc.jpg", title: "Khám và điều trị", title_en: "Examination and treatment", title_ko: "검진과 치료", title_zh: "检查与治疗", title_ja: "検診と治療", title_ru: "Осмотр и лечение" },
    { photo: "photos/dau-3.jpg", lens: "photos/dau-3-khung.jpg", tall: "photos/dau-3-doc.jpg", title: "Tẩy trắng răng" },
    { photo: "photos/dau-7.jpg", lens: "photos/dau-7-khung.jpg", tall: "photos/dau-7-doc.jpg", title: "Dụng cụ nha khoa", title_en: "Dental instruments", title_ko: "치과 기구", title_zh: "牙科器械", title_ja: "歯科器具", title_ru: "Стоматологические инструменты" },
    { photo: "photos/dau-4.jpg", lens: "photos/dau-4-khung.jpg", tall: "photos/dau-4-doc.jpg", title: "Sảnh đón khách" },
    { photo: "photos/dau-8.jpg", lens: "photos/dau-8-khung.jpg", tall: "photos/dau-8-doc.jpg", title: "Kiểm tra răng miệng", title_en: "Dental check", title_ko: "구강 검사", title_zh: "口腔检查", title_ja: "お口のチェック", title_ru: "Проверка полости рта" },
    { photo: "photos/dau-5.jpg", lens: "photos/dau-5-khung.jpg", tall: "photos/dau-5-doc.jpg", title: "CT Cone Beam OSSTEM" },
    { photo: "photos/dau-9.jpg", lens: "photos/dau-9-khung.jpg", tall: "photos/dau-9-doc.jpg", title: "Giải thích trên mô hình răng", title_en: "Explained on a tooth model", title_ko: "치아 모형으로 설명", title_zh: "用牙齿模型讲解", title_ja: "歯の模型でご説明", title_ru: "Объяснение на модели зубов" },
  ],

  // Chương trình ưu đãi. Để null thì ô đó giới thiệu buổi tư vấn 1:1. Hết ngày until thì ưu đãi tự ẩn. Ví dụ:
  //   offer: { title: "Tên chương trình", text: "Nội dung và điều kiện áp dụng", until: "31/01/2027", service: "tay-trang" },
  offer: null,

  // Bác sĩ. Ví dụ: { photo: "photos/bs-minh.jpg", name: "BS. Nguyễn Văn Minh", role: "Phục hình, Implant", text: "10 năm kinh nghiệm" },
  doctors: [
  ],

  // Kết quả trước và sau, hai ảnh chụp cùng góc, cùng cỡ. Ví dụ: { before: "photos/ca1-truoc.jpg", after: "photos/ca1-sau.jpg", title: "Dán sứ Veneer" },
  results: [
  ],

  // Cảm nhận thật của khách; photo và stars (1 đến 5) có thể bỏ. Trang chủ hiện 3 cảm nhận đầu, trang Cảm nhận hiện tất cả.
  // Ví dụ: { name: "Anh Tuấn", service: "Implant", text: "Lời của khách", stars: 5, photo: "photos/khach-tuan.jpg" },
  // Ảnh tạo bằng AI hoặc ảnh mẫu thì thêm ai: true, website tự gắn nhãn "Ảnh minh họa". Lời của khách luôn phải là lời thật.
  feedback: [
  ],

  // Khách hàng tại phòng khám (ảnh dọc hoặc vuông). text có thể bỏ, ảnh AI thêm ai: true. Tên ảnh bắt đầu bằng khach- thì không lên GitHub.
  moments: [
    { photo: "photos/khach-1.jpg", text: "Ghé APEC cùng nhau" },
    { photo: "photos/khach-2.jpg", text: "Thăm khám cùng bác sĩ" },
    { photo: "photos/khach-3.jpg", text: "Kiểm tra trước điều trị" },
  ],

  // Các chương trình APEC tài trợ, mới nhất để trên cùng. photos: ảnh đầu tiên hiện lớn, khách bấm ảnh nhỏ để đổi.
  // Ảnh bị cắt mất mặt người thì ghi { photo, focus }: số thứ hai của focus càng nhỏ càng giữ phần trên ("50% 0%" là sát mép trên).
  sponsors: [
    { name: "Miss & Mr UD 2026", role: "Đơn vị tài trợ bạc", date: "04/12/2026", text: "Vòng chung kết cuộc thi Đại sứ Sinh viên Đại học Đà Nẵng, chủ đề Unleash the Icon, tại Nhà hát Trưng Vương.",
      photos: ["photos/miss-ud-1.jpg", { photo: "photos/miss-ud-2.jpg", focus: "50% 20%" }, "photos/miss-ud-3.jpg", "photos/miss-ud-4.jpg", "photos/miss-ud-5.jpg"] },
  ],

  // Video giới thiệu: file .mp4 trong thư mục video và ảnh hiện trước khi bấm xem. Để null thì nút xem video thành nút xem ảnh phòng khám.
  video: { file: "video/gioi-thieu.mp4", poster: "video/poster.jpg" },

  // Link và mã QR của các ứng dụng nhắn tin, lấy trong chính ứng dụng của phòng khám. Đổi tài khoản thì thay cả link và ảnh.
  //   line, kakao: link nằm trong mã QR. Trên điện thoại, link mở thẳng tài khoản APEC trong ứng dụng.
  //   Mã WeChat chỉ quét được bằng WeChat, bấm link không mở được, nên không có link.
  //   qr: ảnh mã QR vuông, chỉ có mã, nền trắng. Khách dùng máy tính lấy điện thoại quét.
  // Để trống thì website hiện số điện thoại để khách sao chép và tìm trong ứng dụng.
  channels: {
    line: "https://line.me/ti/p/HzYrf_nuWH",
    kakao: "https://qr.kakao.com/talk/fyaGmtOUHtehF_6ILOQqhDbwzXE-",
    qr: { messenger: "photos/qr-messenger.png", zalo: "photos/qr-zalo.png", wa: "photos/qr-whatsapp.png", line: "photos/qr-line.png", wechat: "photos/qr-wechat.png", kakao: "photos/qr-kakaotalk.png" },
  },

  // Số giấy phép hoạt động, hiện ở cuối trang.
  licence: "",
}
