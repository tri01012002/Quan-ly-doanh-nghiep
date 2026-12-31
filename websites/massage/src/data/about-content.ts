import { phrase, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export const ABOUT_HERO_IMAGE = "/images/danama/real-space-sanh-le-tan.jpg";

export const ABOUT_CORE_VALUES_IMAGE = "/images/danama/danama_arch_lounge.jpg";

export const ABOUT_COMMUNITY_IMAGE = "/images/danama/danama_herbal_oils.jpg";

export const ABOUT_GALLERY_IMAGES = [
  "/images/danama/real-space-mat-tien.jpg",
  "/images/danama/real-space-sanh-le-tan.jpg",
  "/images/danama/real-phong-massage-giuong.jpg",
  "/images/danama/real-space-phong-vip.jpg",
  "/images/danama/real-goi-dau-duong-sinh.jpg",
  "/images/danama/real-space-tra-sua-chua.jpg",
];

export function getAboutContent(lang: LangCode) {
  const isVi = lang === "vi";
  return {
    eyebrow: viEn(lang, "Câu chuyện thương hiệu", "Our Story"),
    title: viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang"),
    lead: viEn(lang, "“Chậm lại một nhịp – Để cơ thể được vỗ về từ gốc”. Tọa lạc tại 274 Đường 2 Tháng 9, Đà Nẵng, Danama Spa mang đến giải pháp dưỡng sinh và massage thư giãn chỉn chu với phương châm Vững trong chuyên môn • Mềm trong chăm sóc.", "“Slow down a beat — Deep restoration from within.” Located at 274 2 Thang 9 Street in Da Nang, Danama Spa unites skilled Eastern wellness craft with gentle modern care."),
    stats: [
      { value: "274", label: viEn(lang, "Đường 2 Tháng 9, Đà Nẵng", "2 Thang 9 Street, Da Nang") },
      {
        value: "7:30–19:30",
        label: viEn(lang, "Mở cửa mỗi ngày", "Open daily"),
      },
      { value: "12", label: viEn(lang, "gói dịch vụ", "menu packages") },
      { value: "4", label: viEn(lang, "nhóm trị liệu", "service tiers") },
    ],
    ingredients: [
      {
        icon: "star" as const,
        title: viEn(lang, "Chăm sóc da chuyên dụng", "Professional Facial Skincare"),
        body: viEn(lang, "Sản phẩm chăm sóc da dịu nhẹ, lành tính, phù hợp nhiều loại da cho toàn bộ liệu trình chăm sóc da mặt.", "Gentle, soothing professional facial skincare formulations suited for sensitive and sun-stressed skin."),
      },
      {
        icon: "leaf" as const,
        title: viEn(lang, "Thảo dược Việt", "Vietnamese Botanicals"),
        body: viEn(lang, "Thảo dược núi Trà My, trầm hương Quảng Nam; dầu dừa ép lạnh trong gội đầu dưỡng sinh.", "Tra My highland herbs, Quang Nam agarwood, and cold-pressed organic coconut oil for head spa rituals."),
      },
      {
        icon: "drop" as const,
        title: viEn(lang, "Tinh dầu thiên nhiên", "Pure Essential Oils"),
        body: viEn(lang, "Dầu nền olive nhập từ Ý, tinh dầu chưng cất hơi nước — oải hương, cam, ngọc lan tây.", "Italian olive carrier oil infused with steam-distilled lavender, sweet orange, and ylang-ylang essences."),
      },
      {
        icon: "luggage" as const,
        title: viEn(lang, "Tiện cho khách du lịch", "Traveler-Friendly Care"),
        body: viEn(lang, "Giữ hành lý và phòng tắm miễn phí, đưa đón miễn phí cho liệu trình từ 90 phút (1 khách 1 chiều, từ 2 khách 2 chiều), mở cửa 7:30 – 19:30.", "Free luggage storage and showers, free transfer for 90+ min treatments (1 guest one way, 2+ guests both ways), open 7:30 AM – 7:30 PM."),
      },
    ],
    vows: [
      {
        title: viEn(lang, "Chất lượng", "Uncompromising Quality"),
        body: viEn(lang, "Không chạy đua về giá — chỉ kiên định với chất lượng dịch vụ không thỏa hiệp, từ tiêu chuẩn vệ sinh đến từng thao tác của kỹ thuật viên.", "We never cut corners on price competition — upholding strict hygiene standards and disciplined hands-on technique in every session."),
      },
      {
        title: viEn(lang, "Minh bạch", "Complete Transparency"),
        body: viEn(lang, "Giá niêm yết rõ ràng theo menu tại 274 Đường 2 Tháng 9, đã gồm tip, không phụ thu — khách biết trước mình trả bao nhiêu.", "Every price is clearly posted at 274 2 Thang 9 Street, includes tips, and carries zero hidden fees."),
      },
    ],
    coreValues: [
      {
        title: viEn(lang, "Sự Chuyên Nghiệp và Tận Tâm", "Professionalism & Care"),
        body: viEn(lang, "Từ khâu tư vấn đến chăm sóc sau liệu trình, mọi quy trình đều được thực hiện bài bản và chỉn chu, mang đến trải nghiệm massage thư giãn tại Đà Nẵng.", "From pre-session consultation to post-treatment herbal tea, every detail is thoughtfully tailored to your comfort."),
      },
      {
        title: viEn(lang, "Chất Lượng Là Ưu Tiên Hàng Đầu", "Quality Above All"),
        body: viEn(lang, "Chúng tôi luôn tuân thủ quy trình vệ sinh và tiêu chuẩn phục vụ chỉn chu, xây dựng niềm tin bền vững với khách hàng tại Đà Nẵng.", "Rigorous therapist training and authentic botanical materials keep Danama Spa a trusted wellness destination in Da Nang."),
      },
      {
        title: viEn(lang, "Không Ngừng Đổi Mới", "Continuous Refinement"),
        body: viEn(lang, "Chúng tôi liên tục cập nhật, hoàn thiện các kỹ thuật và phác đồ trị liệu phù hợp thể trạng từng vị khách.", "We continuously evolve our therapy protocols to meet the recovery needs of international travelers and local guests alike."),
      },
      {
        title: viEn(lang, "Không Gian Thư Giãn Đầy Nghệ Thuật", "Artful Sanctuary Design"),
        body: viEn(lang, "Mỗi phòng trị liệu đều được chăm chút tỉ mỉ với sự hòa quyện tinh tế giữa ánh sáng, hương thơm và âm nhạc du dương.", "Every treatment room harmonizes warm lighting, natural fragrance, and gentle acoustic ambience for deep calm."),
      },
    ],
    communityBullets: isVi
      ? [
          "Sử dụng các sản phẩm thân thiện với môi trường.",
          "Giảm thiểu rác thải nhựa.",
          "Hạn chế tối đa các hóa chất độc hại.",
          "Chung tay giữ gìn môi trường xanh – sạch tại Đà Nẵng.",
        ]
      : [
          "Eco-conscious botanical products throughout every ritual.",
          "Reducing single-use plastics throughout our spa.",
          "Minimizing harsh synthetic chemicals.",
          "Supporting community wellness & a cleaner, greener Da Nang.",
        ].map((text) => phrase(lang, text)),
  };
}
