// NỘI DUNG CỦA WEBSITE APEC: ảnh đầu trang, ưu đãi, bác sĩ, kết quả trước và sau, cảm nhận của khách.
//
// Cách thêm:
//   1. Chép ảnh vào thư mục websites/apec-v2/photos (tên không dấu, không khoảng trắng, ví dụ bs-minh.jpg).
//   2. Thêm một dòng vào đúng danh sách bên dưới, bắt chước dòng "Ví dụ". Nhớ dấu phẩy ở cuối dòng.
//   3. Lưu file, dựng lại website.
// Danh sách còn rỗng [] thì phần đó tự ẩn trên website, không hiện ô trống.
// Ảnh và lời của khách chỉ đăng khi khách đã đồng ý bằng văn bản.
const CONTENT = {

  // Ảnh lớn ở đầu trang chủ, chạy theo đúng thứ tự. Nên để 3 đến 4 ảnh.
  //   photo: ảnh ngang từ 1200x800, người nằm giữa hoặc lệch phải (mép trái được làm mờ vào nền).
  //   title, text: chữ ở thẻ trắng dưới ảnh. focus: phần ảnh cần giữ khi bị cắt, "50% 50%" là chính giữa.
  hero: [
    { photo: "photos/tu-van.jpg", title: "Tư vấn trực tiếp 1:1", text: "Bác sĩ giải thích rõ từng lựa chọn trước khi điều trị.", focus: "42% 50%" },
    { photo: "photos/sanh.jpg", title: "Không gian sáng và thoáng", text: "Phòng khám tại 14 Nguyễn Hữu Thọ, Đà Nẵng.", focus: "58% 50%" },
    { photo: "photos/may-ct.jpg", title: "Chẩn đoán kỹ thuật số", text: "CT Cone Beam OSSTEM cho hình ảnh 3D xương hàm.", focus: "70% 50%" },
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

  // Cảm nhận thật của khách; photo và stars (1 đến 5) có thể bỏ. Ví dụ: { name: "Anh Tuấn", service: "Implant", text: "Lời của khách", stars: 5 },
  feedback: [
  ],

  // Khách hàng tại phòng khám (ảnh dọc hoặc vuông). text có thể bỏ. Tên ảnh bắt đầu bằng khach- thì không lên GitHub.
  moments: [
    { photo: "photos/khach-1.jpg", text: "Ghé APEC cùng nhau" },
    { photo: "photos/khach-2.jpg", text: "Thăm khám cùng bác sĩ" },
    { photo: "photos/khach-3.jpg", text: "Kiểm tra trước điều trị" },
  ],

  // Các chương trình APEC tài trợ, mới nhất để trên cùng. photos: ảnh đầu tiên hiện lớn, khách bấm ảnh nhỏ để đổi.
  sponsors: [
    { name: "Miss & Mr UD 2026", role: "Đơn vị tài trợ bạc", date: "04/12/2026", text: "Vòng chung kết cuộc thi Đại sứ Sinh viên Đại học Đà Nẵng, chủ đề Unleash the Icon, tại Nhà hát Trưng Vương.",
      photos: ["photos/miss-ud-1.jpg", "photos/miss-ud-2.jpg", "photos/miss-ud-3.jpg", "photos/miss-ud-4.jpg", "photos/miss-ud-5.jpg"] },
  ],

  // Video giới thiệu: file .mp4 trong thư mục video và ảnh hiện trước khi bấm xem. Để null thì nút xem video thành nút xem ảnh phòng khám.
  video: { file: "video/gioi-thieu.mp4", poster: "video/poster.jpg" },

  // Số giấy phép hoạt động, hiện ở cuối trang.
  licence: "",
}
