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
  //   photo: ảnh ngang 2000x1250, phần chính (nụ cười, bảng tên) nằm đúng giữa vì khung kính nét ở giữa màn hình.
  //   tall: ảnh dọc 900x1300 cho điện thoại, phần chính ở khoảng một phần ba phía trên.
  hero: [
    { photo: "photos/dau-1.jpg", tall: "photos/dau-1-doc.jpg", title: "Khám tổng quát" },
    { photo: "photos/dau-2.jpg", tall: "photos/dau-2-doc.jpg", title: "Tư vấn trực tiếp 1:1" },
    { photo: "photos/dau-3.jpg", tall: "photos/dau-3-doc.jpg", title: "Tẩy trắng răng" },
    { photo: "photos/dau-4.jpg", tall: "photos/dau-4-doc.jpg", title: "Sảnh đón khách" },
    { photo: "photos/dau-5.jpg", tall: "photos/dau-5-doc.jpg", title: "CT Cone Beam OSSTEM" },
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
  // Ảnh bị cắt mất mặt người thì ghi { photo, focus }: số thứ hai của focus càng nhỏ càng giữ phần trên ("50% 0%" là sát mép trên).
  sponsors: [
    { name: "Miss & Mr UD 2026", role: "Đơn vị tài trợ bạc", date: "04/12/2026", text: "Vòng chung kết cuộc thi Đại sứ Sinh viên Đại học Đà Nẵng, chủ đề Unleash the Icon, tại Nhà hát Trưng Vương.",
      photos: ["photos/miss-ud-1.jpg", { photo: "photos/miss-ud-2.jpg", focus: "50% 20%" }, "photos/miss-ud-3.jpg", "photos/miss-ud-4.jpg", "photos/miss-ud-5.jpg"] },
  ],

  // Video giới thiệu: file .mp4 trong thư mục video và ảnh hiện trước khi bấm xem. Để null thì nút xem video thành nút xem ảnh phòng khám.
  video: { file: "video/gioi-thieu.mp4", poster: "video/poster.jpg" },

  // Số giấy phép hoạt động, hiện ở cuối trang.
  licence: "",
}
