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

  // Băng chuyền lớn ở đầu trang chủ, chạy theo đúng thứ tự bên dưới. Nên để tối đa 8 ảnh. Ảnh dau-trang-* là ảnh minh họa miễn phí từ Unsplash.
  //   photo: ảnh ngang từ 1600x1000, người hoặc nụ cười nằm bên phải (chữ nằm bên trái).
  //   title, text: tiêu đề và lời giới thiệu. service: mã dịch vụ, nút Đặt lịch sẽ chọn sẵn dịch vụ đó.
  //   color: màu hoa sen, "xanh" hoặc "hong" (nền luôn xanh lá). focus: phần ảnh cần giữ khi bị cắt, "50% 50%" là chính giữa.
  // Ưu đãi: thêm offer. Có thời hạn thì thêm until (ngày/tháng/năm): hết ngày đó ảnh tự ẩn, ghi sai ngày thì ảnh cũng không hiện.
  // Không có until thì ưu đãi hiện mãi cho tới khi xóa dòng đó. Ví dụ:
  //   { photo: "photos/uu-dai-1.jpg", title: "Tên chương trình", text: "Điều kiện áp dụng", offer: "Mức ưu đãi", until: "31/01/2027", service: "tay-trang", color: "hong" },
  banners: [
    { photo: "photos/dau-trang-tham-kham.jpg", title: "Thăm khám và cạo vôi răng", title_en: "Dental exam and scaling", offer: "Miễn phí", offer_en: "Free of charge", text: "Bác sĩ kiểm tra răng miệng, làm sạch vôi răng và tư vấn trực tiếp cho bạn.", text_en: "The dentist checks your teeth and gums, removes tartar and advises you in person.", service: "tong-quat", color: "hong", focus: "50% 40%" },
    { photo: "photos/kq-nieng-rang.jpg", title: "Bắt đầu hành trình niềng răng", title_en: "Start your orthodontic journey", service: "nieng-rang", color: "xanh", focus: "50% 45%" },
    { photo: "photos/dau-trang-cham-soc.jpg", title: "Chăm sóc tận tâm, kiến tạo nụ cười", text: "Một nụ cười khỏe đẹp bắt đầu từ sự thấu hiểu, chăm sóc đúng cách và lựa chọn phương pháp điều trị phù hợp.", color: "hong", focus: "50% 35%" },
    { photo: "photos/tay-trang.jpg", title: "Làm sáng nụ cười của bạn", title_en: "Brighten your smile", service: "tay-trang", color: "xanh", focus: "50% 40%" },
    { photo: "photos/dau-trang-nieng-rang.jpg", title: "Bắt đầu hành trình niềng răng", title_en: "Start your orthodontic journey", service: "nieng-rang", color: "hong", focus: "50% 35%" },
    { photo: "photos/tong-quat.jpg", title: "Thăm khám và cạo vôi răng", title_en: "Dental exam and scaling", offer: "Miễn phí", offer_en: "Free of charge", text: "Bác sĩ kiểm tra răng miệng, làm sạch vôi răng và tư vấn trực tiếp cho bạn.", text_en: "The dentist checks your teeth and gums, removes tartar and advises you in person.", service: "tong-quat", color: "xanh", focus: "60% 50%" },
    { photo: "photos/dau-trang-tay-trang.jpg", title: "Làm sáng nụ cười của bạn", title_en: "Brighten your smile", service: "tay-trang", color: "hong", focus: "50% 35%" },
    { photo: "photos/kq-rang-su.jpg", title: "Chăm sóc tận tâm, kiến tạo nụ cười", text: "Một nụ cười khỏe đẹp bắt đầu từ sự thấu hiểu, chăm sóc đúng cách và lựa chọn phương pháp điều trị phù hợp.", color: "xanh", focus: "40% 30%" },
  ],

  // Các lần tài trợ cuộc thi và hoạt động cộng đồng, mới nhất để trên cùng. Lần đầu tiên hiện lớn như bìa tạp chí, các lần sau nằm bên phải; khách bấm vào thì đổi chỗ.
  //   photo: ảnh từ 1200x1200, ảnh chụp bình thường, KHÔNG cần chèn chữ hay logo: website tự ghép tên cuộc thi, logo và ngày lên ảnh.
  //   name: tên cuộc thi. cover: chữ lớn trên bìa (bỏ trống thì dùng name). role: vai trò tài trợ. date: thời gian. tags: các nhãn.
  //   text: vài câu giới thiệu. link: bài báo hoặc album (https). focus: phần ảnh cần giữ khi bị cắt, "50% 20%" là lấy nhiều phía trên.
  // Chỉ đăng ảnh thí sinh và tên cuộc thi khi ban tổ chức cho phép. Ví dụ:
  //   { photo: "photos/tai-tro-1.jpg", name: "Tên cuộc thi", cover: "Tỏa sáng", role: "Nhà tài trợ", date: "Tháng 12/2026", tags: ["Tài trợ", "Đà Nẵng"], text: "Danama đã đồng hành thế nào", link: "https://...", focus: "50% 20%" },
  sponsors: [
    { photo: "photos/hien-mau-1.jpg", name: "Ngày hội hiến máu tại Trường Đại học Kinh tế, Đại học Đà Nẵng", name_en: "Blood donation day at the University of Economics, Da Nang", cover: "Trao giọt hồng", cover_en: "Give blood", role: "Đơn vị đồng hành", role_en: "Supporting partner", date: "Tháng 12/2026", date_en: "December 2026", tags: ["Hiến máu", "Cộng đồng"], tags_en: ["Blood donation", "Community"], text: "Danama góp mặt với gian vòng quay và quà tặng dành cho các bạn sinh viên.", text_en: "Danama joined with a lucky wheel and gifts for the students.", focus: "50% 20%" },
  ],

  // Bác sĩ. Ví dụ: { photo: "photos/bs-minh.jpg", name: "BS. Nguyễn Văn Minh", role: "Phục hình, Implant" },
  doctors: [
  ],

  // Khách hàng tiêu biểu (ảnh). Ví dụ: { photo: "photos/khach-lan.jpg", name: "Chị Lan", service: "Dán sứ Veneer" },
  customers: [
  ],

  // Feedback bằng chữ; photo và stars (1 đến 5) có thể bỏ. Ví dụ: { name: "Anh Tuấn", service: "Implant", text: "Lời của khách", stars: 5, photo: "photos/khach-tuan.jpg" },
  feedback: [
  ],

  // Video khách hàng: link YouTube, Facebook, TikTok. Ví dụ: { photo: "photos/video-1.jpg", title: "Hành trình niềng răng", link: "https://youtu.be/..." },
  videos: [
  ],

  // Ảnh kết quả theo từng dịch vụ. Ví dụ: 'rang-su': ["photos/su-1.jpg", "photos/su-2.jpg"],
  gallery: {
    'rang-su': ["photos/kq-rang-su.jpg"],
    'implant': ["photos/kq-implant.jpg"],
    'nieng-rang': ["photos/kq-nieng-rang.jpg"],
    'tay-trang': ["photos/kq-tay-trang.jpg"],
    'tong-quat': ["photos/kq-tong-quat.jpg"],
  },

  // Ảnh máy, đúng thứ tự: CT Cone Beam, iTero, Piezotome, X-quang, ghế nha khoa. Ví dụ: ["photos/ct.jpg", "", "", "", ""],
  machines: ["photos/may-ct.jpg", "photos/may-itero.jpg", "photos/may-piezotome.jpg", "photos/may-x-quang.jpg", "photos/may-ghe.jpg"],

  // Ảnh cho 5 cam kết, đúng thứ tự: vô trùng, bảo hành, bác sĩ tư vấn, hội chẩn, công nghệ.
  pledges: ["", "", "", "", ""],

  // Ảnh phòng khám ở trang Giới thiệu, và số giấy phép hoạt động ở cuối trang.
  clinicPhoto: "",
  licence: "",
}
