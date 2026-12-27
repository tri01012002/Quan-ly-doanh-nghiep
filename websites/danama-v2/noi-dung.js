// NỘI DUNG BỔ SUNG CHO WEBSITE DANAMA BẢN 2: ảnh bác sĩ, khách hàng, feedback, video, máy móc.
//
// Cách thêm:
//   1. Chép ảnh vào thư mục websites/danama-v2/photos (tên không dấu, không khoảng trắng, ví dụ bs-minh.jpg).
//   2. Thêm một dòng vào đúng danh sách bên dưới, bắt chước dòng "Ví dụ". Nhớ dấu phẩy ở cuối dòng.
//   3. Lưu file, chạy lại lan.ps1 (hoặc demo.ps1).
// Danh sách còn rỗng [] thì website hiện các ô trống. Có dòng đầu tiên thì ô trống của phần đó tự biến mất.
// Bản tiếng Anh: thêm _en vào tên mục, ví dụ role: "Chỉnh nha", role_en: "Orthodontics" (dùng được cho role, service, text, title).
// Không có _en thì trang tiếng Anh hiện nguyên chữ tiếng Việt.
// Ảnh và lời của khách chỉ đăng khi khách đã đồng ý bằng văn bản.
const CONTENT = {

  // Bác sĩ. Ví dụ: { photo: "photos/bs-minh.jpg", name: "BS. Nguyễn Văn Minh", role: "Phục hình, Implant" },
  doctors: [
  ],

  // Khách hàng tiêu biểu (ảnh). Ví dụ: { photo: "photos/khach-1.jpg", name: "Chị Lan", service: "Dán sứ Veneer" },
  customers: [
  ],

  // Feedback bằng chữ; photo và stars (1 đến 5) có thể bỏ. Ví dụ: { name: "Anh Tuấn", service: "Implant", text: "Lời của khách", stars: 5, photo: "photos/khach-2.jpg" },
  feedback: [
  ],

  // Video khách hàng: link YouTube, Facebook, TikTok. Ví dụ: { photo: "photos/video-1.jpg", title: "Hành trình niềng răng", link: "https://youtu.be/..." },
  videos: [
  ],

  // Ảnh kết quả theo từng dịch vụ. Ví dụ: 'rang-su': ["photos/su-1.jpg", "photos/su-2.jpg"],
  gallery: {
    'rang-su': [],
    'implant': [],
    'nieng-rang': [],
    'tay-trang': [],
    'tong-quat': [],
  },

  // Ảnh máy, đúng thứ tự: CT Cone Beam, iTero, Piezotome, X-quang, ghế nha khoa. Ví dụ: ["photos/ct.jpg", "", "", "", ""],
  machines: ["", "", "", "", ""],

  // Ảnh cho 5 cam kết, đúng thứ tự: vô trùng, bảo hành, bác sĩ tư vấn, hội chẩn, công nghệ.
  pledges: ["", "", "", "", ""],

  // Ảnh phòng khám ở trang Giới thiệu, và số giấy phép hoạt động ở cuối trang.
  clinicPhoto: "",
  licence: "",
}
