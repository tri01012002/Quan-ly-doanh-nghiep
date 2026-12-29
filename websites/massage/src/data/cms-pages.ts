import { findServiceBySlug, SERVICE_CATALOG } from "@/data/services";
import type { CmsPageRecord, LangCode } from "@/types/spa";

export const POLICY_PAGES: CmsPageRecord[] = [
  {
    slug: "payment-policy",
    altSlugs: ["chinh-sach-thanh-toan"],
    kind: "policy",
    title: {
      vi: "Chính Sách Thanh Toán – Danama Spa",
      en: "Payment Policy – Danama Spa",
    },
    seoDescription: {
      vi: "Thông tin chi tiết các phương thức thanh toán tiền mặt và chuyển khoản ngân hàng minh bạch tại Danama Spa Đà Nẵng.",
      en: "Transparent payment methods — pay at the spa by cash, card, or bank transfer at Danama Spa Da Nang.",
    },
    contentHtml: {
      vi: `
        <p>Để mang lại sự thuận tiện và linh hoạt tối đa cho quý khách hàng, <strong>Danama Spa</strong> cung cấp các chính sách thanh toán an toàn, minh bạch và nhanh chóng. Tất cả giá niêm yết trên website và menu tại hai cơ sở đều đã bao gồm tiền tip.</p>
        <h2>1. Thanh toán bằng tiền mặt tại spa</h2>
        <ul>
          <li>Khách hàng có thể lựa chọn thanh toán trực tiếp tại quầy lễ tân của Danama Spa bằng tiền mặt (VND) hoặc thẻ quốc tế sau/trước khi sử dụng dịch vụ.</li>
          <li>Để đảm bảo dịch vụ đã được giữ chỗ, quý khách vui lòng cung cấp <strong>Mã đơn hàng (Booking Code)</strong> hoặc xuất trình Email xác nhận khi đến nhận phòng tại spa.</li>
        </ul>
        <h2>2. Thanh toán qua chuyển khoản ngân hàng</h2>
        <p>Quý khách có thể thanh toán trước để xác nhận giữ chỗ nhanh chóng thông qua hình thức chuyển khoản ngân hàng:</p>
        <ul>
          <li><strong>Ngân hàng:</strong> Ngân hàng Thương Mại Cổ Phần Á Châu (ACB)</li>
          <li><strong>Nội dung chuyển khoản:</strong> [Mã đơn hàng] + [Họ tên khách hàng]</li>
        </ul>
        <p><strong>Lưu ý quan trọng:</strong> Sau khi thực hiện chuyển khoản thành công, quý khách vui lòng lưu lại biên lai giao dịch để đối chiếu. Đội ngũ CSKH sẽ xác nhận đặt lịch thành công qua Email/WhatsApp/Zalo trong vòng 12 giờ.</p>
      `,
      en: `
        <p>For your convenience, <strong>Danama Spa</strong> offers transparent, flexible payment options. All published menu prices already include tips, with no hidden surcharges across both branches.</p>
        <h2>1. Pay at the Spa (Cash or Card)</h2>
        <ul>
          <li>Most guests settle directly at reception in VND or via major credit/debit cards.</li>
          <li>Please present your <strong>Booking Code</strong> or confirmation email upon arrival at 274 2 Thang 9 Street, Da Nang.</li>
        </ul>
        <h2>2. Bank Transfer Pre-Payment</h2>
        <p>For large group bookings or advance reservations, bank transfers via ACB Bank are supported. Simply include your Booking Code and full name in the transfer note and keep a screenshot for reception confirmation.</p>
      `,
    },
  },
  {
    slug: "privacy-policy",
    altSlugs: ["chinh-sach-bao-mat-thong-tin"],
    kind: "policy",
    title: {
      vi: "Chính Sách Bảo Mật Thông Tin Khách Hàng – Danama Spa",
      en: "Customer Privacy Policy – Danama Spa",
    },
    seoDescription: {
      vi: "Cách Danama Spa tiếp nhận, sử dụng và bảo vệ thông tin cá nhân của khách hàng theo pháp luật Việt Nam.",
      en: "How Danama Spa collects, protects, and respects your personal booking information.",
    },
    contentHtml: {
      vi: `
        <p>Tại <strong>Danama Spa</strong>, quyền riêng tư và sự an toàn dữ liệu cá nhân của quý khách luôn được đặt lên hàng đầu. Chính sách này giải thích cách chúng tôi tiếp nhận, sử dụng và bảo vệ thông tin khi bạn truy cập website <code>danamaspa.vn</code> và đặt lịch dịch vụ.</p>
        <h2>1. Mục đích thu thập thông tin cá nhân</h2>
        <ul>
          <li><strong>Hỗ trợ khách hàng:</strong> Xử lý nhanh chóng yêu cầu đặt lịch hẹn massage, tư vấn liệu trình và điều phối xe đưa đón.</li>
          <li><strong>Chăm sóc khách hàng:</strong> Giải đáp thắc mắc trước, trong và sau khi sử dụng dịch vụ tại spa.</li>
          <li><strong>Nâng cao chất lượng:</strong> Lắng nghe góp ý và giải quyết phản hồi để không ngừng cải thiện trải nghiệm tại Danama Spa Đà Nẵng.</li>
        </ul>
        <h2>2. Phạm vi thu thập thông tin</h2>
        <ul>
          <li>Họ và tên</li>
          <li>Số điện thoại liên hệ (và ID WhatsApp/Line/WeChat nếu khách chủ động cung cấp)</li>
          <li>Địa chỉ Email xác nhận đặt lịch</li>
        </ul>
        <h2>3. Cam kết bảo mật & quyền của khách hàng</h2>
        <p>Chúng tôi cam kết <strong>KHÔNG chia sẻ, bán hoặc cho thuê</strong> thông tin cá nhân của quý khách cho bất kỳ bên thứ ba nào vì mục đích thương mại. Quý khách có toàn quyền yêu cầu kiểm tra, cập nhật hoặc xóa dữ liệu bất kỳ lúc nào; mọi khiếu nại được xử lý tối đa trong <strong>03 ngày làm việc</strong>.</p>
        <h2>4. Đơn vị quản lý thông tin</h2>
        <ul>
          <li><strong>Tên doanh nghiệp:</strong> Công ty TNHH Thẩm Mỹ Viện Quốc Tế Danama – Nha khoa Quốc tế Danama</li>
          <li><strong>Địa chỉ trụ sở:</strong> 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng, Việt Nam</li>
          <li><strong>Hotline CSKH:</strong> 0935668313 · <strong>Email:</strong> thammyviennhakhoaquoctedanama@gmail.com</li>
        </ul>
      `,
      en: `
        <p>At <strong>Danama Spa</strong>, protecting your personal data and privacy is fundamental. This policy explains how we collect, use, and safeguard details submitted through <code>danamaspa.vn</code>.</p>
        <h2>1. Purpose of Collection</h2>
        <ul>
          <li>Confirming treatment reservations, therapist preferences, and complimentary 5 km transfers.</li>
          <li>Providing responsive front-desk assistance before and after your spa session.</li>
        </ul>
        <h2>2. Zero Third-Party Sale</h2>
        <p>We <strong>never sell, rent, or trade</strong> guest contact information. You may request access, edits, or deletion of your booking data at any time via <strong>thammyviennhakhoaquoctedanama@gmail.com</strong> or <strong>0935668313</strong> (processed within 3 business days).</p>
        <h2>3. Data Controller</h2>
        <p><strong>Công ty TNHH Thẩm Mỹ Viện Quốc Tế Danama – Nha khoa Quốc tế Danama</strong> · 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang City, Vietnam.</p>
      `,
    },
  },
  {
    slug: "terms-of-service",
    altSlugs: ["chinh-sach-dat-dich-vu-va-van-chuyen"],
    kind: "policy",
    title: {
      vi: "Chính Sách Đặt Dịch Vụ & Giao Nhận – Danama Spa",
      en: "Booking & Electronic Confirmation Policy – Danama Spa",
    },
    seoDescription: {
      vi: "Quy trình đặt dịch vụ 4 bước và chính sách gửi xác nhận điện tử qua email tại Danama Spa Đà Nẵng.",
      en: "4-step online booking workflow and electronic booking confirmation policy at Danama Spa Da Nang.",
    },
    contentHtml: {
      vi: `
        <p>Chào mừng quý khách đến với hệ thống đặt lịch trực tuyến của <strong>Danama Spa</strong>. Dưới đây là quy trình đặt dịch vụ 4 bước và chính sách gửi xác nhận điện tử của chúng tôi.</p>
        <h2>1. Quy trình đặt dịch vụ</h2>
        <ul>
          <li><strong>Bước 1 – Lựa chọn liệu trình:</strong> Chọn dịch vụ spa/massage và thời lượng phù hợp (60, 70, 90, 120 hoặc 180 phút).</li>
          <li><strong>Bước 2 – Chọn cơ sở & khung giờ:</strong> Chọn 274 Đường 2 Tháng 9, Đà Nẵng, ngày và giờ hẹn (7:30 – 19:30).</li>
          <li><strong>Bước 3 – Nhập thông tin liên hệ:</strong> Điền họ tên, số điện thoại và email để lễ tân giữ phòng.</li>
          <li><strong>Bước 4 – Nhận mã xác nhận:</strong> Email xác nhận chi tiết gồm Mã đặt chỗ (Booking Code), danh sách liệu trình và địa chỉ cơ sở.</li>
        </ul>
        <h2>2. Chính sách giao nhận điện tử</h2>
        <ul>
          <li>Danama Spa thực hiện gửi xác nhận dưới dạng vé điện tử (E-voucher / Booking Confirmation) qua email trong vòng <strong>05 phút</strong> (tối đa 30 phút vào giờ cao điểm).</li>
          <li>Mọi hỗ trợ cấp lại mã xác nhận xin liên hệ Hotline <strong>0935668313</strong> hoặc <strong>thammyviennhakhoaquoctedanama@gmail.com</strong>.</li>
        </ul>
      `,
      en: `
        <p>Welcome to <strong>Danama Spa's</strong> online reservation system. Here is how our 4-step booking and electronic confirmation flow works.</p>
        <h2>1. Booking Workflow</h2>
        <ul>
          <li><strong>Step 1 – Select Treatments:</strong> Pick your preferred massage, facial, head spa, or combo and duration.</li>
          <li><strong>Step 2 – Pick Branch & Time:</strong> Choose 274 2 Thang 9 Street, Da Nang and an available slot between 7:30 AM and 7:30 PM.</li>
          <li><strong>Step 3 – Guest Details:</strong> Enter your name, phone number, and optional email/messaging handle.</li>
          <li><strong>Step 4 – Electronic Confirmation:</strong> Receive your Booking Code and appointment summary electronically (typically within 5 minutes).</li>
        </ul>
        <h2>2. Support</h2>
        <p>Need help modifying your appointment? Reach our front desk daily at <strong>0935668313</strong> or <strong>thammyviennhakhoaquoctedanama@gmail.com</strong>.</p>
      `,
    },
  },
  {
    slug: "cancellation-rescheduling",
    altSlugs: ["chinh-sach-huy-va-oi-dich-vu"],
    kind: "policy",
    title: {
      vi: "Chính Sách Hủy Và Đổi Dịch Vụ – Danama Spa",
      en: "Cancellation & Rescheduling Policy – Danama Spa",
    },
    seoDescription: {
      vi: "Quy định thời gian thông báo hủy, đổi lịch hẹn và đổi gói dịch vụ rõ ràng tại Danama Spa Đà Nẵng.",
      en: "Clear cancellation and rescheduling guidelines for reservations at Danama Spa Da Nang.",
    },
    contentHtml: {
      vi: `
        <p><strong>Danama Spa</strong> luôn nỗ lực chuẩn bị phòng trị liệu và kỹ thuật viên chu đáo nhất cho từng lịch hẹn. Quý khách vui lòng tham khảo quy định hủy và đổi lịch dưới đây:</p>
        <h2>1. Chính sách hủy dịch vụ</h2>
        <ul>
          <li><strong>Hủy trước 24 giờ:</strong> Miễn phí hủy và hoàn 100% chi phí nếu đã thanh toán trước qua chuyển khoản.</li>
          <li><strong>Hủy trong vòng 24 giờ:</strong> Áp dụng phí hủy <strong>30% giá trị dịch vụ</strong>; phần còn lại được hoàn trả hoặc bảo lưu cho lần kế tiếp.</li>
          <li><strong>Sau giờ hẹn:</strong> Không hỗ trợ hủy sau thời gian hẹn đã xác nhận.</li>
        </ul>
        <h2>2. Chính sách đổi lịch hẹn / đổi liệu trình</h2>
        <ul>
          <li><strong>Đổi lịch trước 24 giờ:</strong> Hoàn toàn miễn phí, sắp xếp theo khung giờ còn trống tại hai cơ sở.</li>
          <li><strong>Đổi lịch trong vòng 24 giờ:</strong> Phí điều chỉnh tương đương <strong>10% giá trị dịch vụ</strong>.</li>
          <li><strong>Đổi sang liệu trình khác:</strong> Hỗ trợ khi thông báo trước tối thiểu 24 giờ với liệu trình có giá trị tương đương hoặc cao hơn.</li>
        </ul>
        <h2>3. Liên hệ hỗ trợ</h2>
        <p>Vui lòng cung cấp Booking Code qua Hotline <strong>0935668313</strong> hoặc email <strong>thammyviennhakhoaquoctedanama@gmail.com</strong>.</p>
      `,
      en: `
        <p>To help our therapists prepare each private suite thoughtfully, please review our cancellation and rescheduling guidelines below.</p>
        <h2>1. Cancellations</h2>
        <ul>
          <li><strong>24+ hours before appointment:</strong> Free cancellation with 100% refund of any pre-payment.</li>
          <li><strong>Within 24 hours:</strong> 30% cancellation fee applies; remaining balance is refunded or credited.</li>
          <li><strong>After appointment time:</strong> No-show bookings cannot be refunded.</li>
        </ul>
        <h2>2. Rescheduling</h2>
        <ul>
          <li><strong>24+ hours notice:</strong> Free rescheduling subject to suite availability.</li>
          <li><strong>Within 24 hours:</strong> 10% rescheduling fee applies.</li>
        </ul>
        <h2>3. Contact Desk</h2>
        <p>Quote your Booking Code via <strong>0935668313</strong> or <strong>thammyviennhakhoaquoctedanama@gmail.com</strong>.</p>
      `,
    },
  },
];

const BAMBOO_DETAIL_HTML_VI = `
  <p><em><strong>Massage tre (Warm Bamboo Therapy)</strong> là liệu pháp trị liệu độc đáo sử dụng ống tre hấp nóng 40–45°C tác động sâu vào từng lớp cơ, giúp giảm đau nhức, thư giãn toàn thân và hỗ trợ thải độc hiệu quả tại <strong>Danama Spa Đà Nẵng</strong>.</em></p>
  <figure><img src="/images/danama/danama_bamboo_massage.jpg" alt="Quy trình massage tre chuẩn spa 5 bước" /><figcaption>Quy trình massage tre chuẩn spa 5 bước tại Danama Spa</figcaption></figure>
  <h2>1. Quy trình massage tre chuẩn spa 5 bước</h2>
  <h3>1.1. Bước 1 – Tư vấn thể trạng & hấp nóng ống tre</h3>
  <p>Kỹ thuật viên trao đổi về vùng cơ đau mỏi, lựa chọn kích thước ống tre phù hợp và hấp nóng bộ tre tự nhiên ở nhiệt độ 40–45°C trong phòng trị liệu ánh sáng dịu nhẹ.</p>
  <h3>1.2. Bước 2 – Khởi động bằng tay & thoa tinh dầu thiên nhiên</h3>
  <p>Thoa tinh dầu thảo mộc chưng cất tự nhiên và vuốt ấm cơ bắp trong 5–10 phút để mở lỗ chân lông, giúp ống tre lướt êm ái.</p>
  <h3>1.3. Bước 3 – Lăn, ấn và miết sâu bằng ống tre nóng</h3>
  <p>Thanh tre lớn lăn dọc hai bên cột sống, đùi và bắp chân; ống tre nhỏ ấn huyệt sâu vùng cổ vai gáy và lòng bàn chân giúp nhiệt thẩm thấu sâu hơn đá nóng thông thường.</p>
  <h3>1.4. Bước 4 – Bấm huyệt tay kết hợp kéo giãn khớp</h3>
  <p>Hoàn thiện bằng các động tác day ấn tinh tế bằng bàn tay và kéo giãn nhẹ vùng cổ, vai, lưng nhằm tăng biên độ vận động.</p>
  <h3>1.5. Bước 5 – Thư giãn hồi phục & thưởng trà thảo mộc</h3>
  <p>Kết thúc bằng động tác vỗ nhẹ đánh thức năng lượng và mời trà thảo mộc ấm giúp cơ thể thanh lọc trọn vẹn.</p>
  <h2>2. 4 lợi ích nổi bật của Liệu Pháp Tre Nóng</h2>
  <ul>
    <li><strong>Giảm đau nhức cơ bắp chuyên sâu:</strong> Phân bổ áp lực đều trên bề mặt tròn láng mịn, giải phóng các nút cơ căng cứng lâu ngày.</li>
    <li><strong>Thúc đẩy tuần hoàn máu & thải độc:</strong> Nhiệt ấm ổn định từ ống tre giúp giãn mạch và tăng dẫn lưu bạch huyết.</li>
    <li><strong>Cải thiện giấc ngủ & giảm stress:</strong> Kích hoạt hệ thần kinh thư giãn tự nhiên sau chuyến bay dài hoặc lịch trình du lịch dày đặc.</li>
    <li><strong>Làm mềm mịn làn da:</strong> Mở rộng lỗ chân lông giúp dưỡng chất tinh dầu thiên nhiên thẩm thấu sâu.</li>
  </ul>
`;

const BAMBOO_DETAIL_HTML_EN = `
  <p><em><strong>Warm Bamboo Therapy</strong> is a distinctive deep-tissue ritual using natural bamboo stalks heated to 40–45°C to melt chronic muscle knots, stimulate circulation, and deeply restore your body at <strong>Danama Spa Da Nang</strong>.</em></p>
  <figure><img src="/images/danama/danama_bamboo_massage.jpg" alt="5-step warm bamboo massage ritual" /><figcaption>5-Step Warm Bamboo Ritual at Danama Spa Da Nang</figcaption></figure>
  <h2>1. Our 5-Step Warm Bamboo Ritual</h2>
  <ul>
    <li><strong>Step 1 – Consultation & Bamboo Warming:</strong> Personalized pressure check while natural bamboo tools heat evenly to 40–45°C.</li>
    <li><strong>Step 2 – Aromatic Warm-Up:</strong> Hand effleurage with Italian olive carrier oil and steam-distilled essential oils.</li>
    <li><strong>Step 3 – Deep Rolling & Meridian Gliding:</strong> Broad bamboo rods work the back and legs while slender stalks target neck, shoulders, and feet.</li>
    <li><strong>Step 4 – Manual Acupressure & Stretching:</strong> Gentle joint mobilization and palm kneading to lock in deep relief.</li>
    <li><strong>Step 5 – Rest & Herbal Tea:</strong> Unhurried recovery with warm ginger-herbal tea in our calm lounge.</li>
  </ul>
  <h2>2. Ideal For</h2>
  <p>Perfect for travelers experiencing flight stiffness, desk-related neck/back tightness, post-workout soreness, or anyone seeking deeper warmth than traditional hot stone therapy. Listed prices already include tips.</p>
`;

export function findPolicyPage(slug: string): CmsPageRecord | undefined {
  const clean = slug.trim().toLowerCase();
  return POLICY_PAGES.find(
    (p) => p.slug === clean || p.altSlugs?.includes(clean)
  );
}

export function getServiceDetailHtml(slug: string, lang: LangCode): string {
  const isVi = lang === "vi";
  if (slug === "bamboo-massage") {
    return isVi ? BAMBOO_DETAIL_HTML_VI : BAMBOO_DETAIL_HTML_EN;
  }

  const service = findServiceBySlug(slug, lang);
  const seed = SERVICE_CATALOG.find((s) => s.slug === slug);
  const title = service?.name ?? slug;
  const desc =
    service?.description ||
    (isVi
      ? "Liệu trình trị liệu chuyên sâu được thiết kế riêng bởi đội ngũ kỹ thuật viên giàu kinh nghiệm tại Danama Spa Đà Nẵng."
      : "A signature restorative treatment crafted by Danama Spa's experienced therapists in Da Nang.");
  const img = service?.imageUrl ?? seed?.imageUrl ?? "";

  if (isVi) {
    return `
      <p><em>${desc}</em></p>
      ${img ? `<figure><img src="${img}" alt="${title}" /><figcaption>${title} tại Danama Spa Đà Nẵng</figcaption></figure>` : ""}
      <h2>Quy trình trải nghiệm tại Danama Spa</h2>
      <ul>
        <li><strong>Bước 1 – Tiếp đón & tư vấn:</strong> Thưởng thức trà thảo mộc chào đón, trao đổi vùng cơ cần chăm sóc và mức lực phù hợp (nhẹ / vừa / mạnh).</li>
        <li><strong>Bước 2 – Chuẩn bị & thư giãn khởi đầu:</strong> Ngâm chân thảo mộc ấm hoặc làm sạch dịu nhẹ tùy theo loại liệu trình.</li>
        <li><strong>Bước 3 – Trị liệu trọng tâm (${title}):</strong> Thực hiện bài bản trong phòng riêng yên tĩnh với tinh dầu thiên nhiên, thảo dược Việt Nam hoặc mỹ phẩm Dermalogica chính hãng.</li>
        <li><strong>Bước 4 – Thư giãn kết thúc & trà ấm:</strong> Thả lỏng tinh thần và dùng trà gừng thảo mộc sau buổi trị liệu.</li>
      </ul>
      <h2>Quyền lợi đi kèm tại 274 Đường 2 Tháng 9, Đà Nẵng</h2>
      <ul>
        <li>Giá niêm yết <strong>đã bao gồm tiền tip</strong>, không phát sinh phụ thu.</li>
        <li>Miễn phí gửi hành lý và sử dụng phòng tắm riêng sạch sẽ.</li>
        <li>Hỗ trợ xe đưa đón miễn phí bán kính 5km cho liệu trình từ 90 phút trở lên (nhóm từ 2 khách).</li>
      </ul>
    `;
  }

  return `
    <p><em>${desc}</em></p>
    ${img ? `<figure><img src="${img}" alt="${title}" /><figcaption>${title} at Danama Spa Da Nang</figcaption></figure>` : ""}
    <h2>What to Expect During Your Session</h2>
    <ul>
      <li><strong>Step 1 – Welcome Tea & Consultation:</strong> Choose your preferred pressure level and focus areas before entering your private suite.</li>
      <li><strong>Step 2 – Gentle Preparation:</strong> Warm Tra My herbal foot bath or calming prep ritual tailored to your selected therapy.</li>
      <li><strong>Step 3 – Signature Treatment (${title}):</strong> Attentive hands-on care using authentic botanical oils, warming bamboo/basalt stones, or Dermalogica formulations.</li>
      <li><strong>Step 4 – Unhurried Finish:</strong> Rehydrate with warm ginger herbal tea and seasonal refreshments.</li>
    </ul>
    <h2>Included Guest Privileges</h2>
    <ul>
      <li><strong>Tips included</strong> in every posted price at 274 2 Thang 9 Street, Da Nang.</li>
      <li>Complimentary private shower rooms and luggage storage.</li>
      <li>Free transfer within 5 km for 90+ minute treatments (2+ guests).</li>
    </ul>
  `;
}
