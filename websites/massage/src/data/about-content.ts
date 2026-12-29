import type { LangCode } from "@/types/spa";

export const ABOUT_HERO_IMAGE = "/images/danama/danama_arch_lounge.jpg";

export const ABOUT_CORE_VALUES_IMAGE = "/images/danama/danama_hot_stone.jpg";

export const ABOUT_COMMUNITY_IMAGE = "/images/danama/danama_botanical_window.jpg";

export const ABOUT_GALLERY_IMAGES = [
  "/images/danama/danama_hero_lobby.jpg",
  "/images/danama/danama_hero_foot_soak.jpg",
  "/images/danama/danama_hero_couple_suite.jpg",
  "/images/danama/danama_booking_sanctuary.jpg",
  "/images/danama/danama_aroma_massage.jpg",
  "/images/danama/danama_bamboo_massage.jpg",
  "/images/danama/danama_facial_care.jpg",
  "/images/danama/danama_head_spa.jpg",
];

export function getAboutContent(lang: LangCode) {
  const isVi = lang === "vi";
  return {
    eyebrow: isVi ? "Câu chuyện thương hiệu" : "Our Story",
    title: isVi ? "Danama Spa & Massage Đà Nẵng" : "Danama Spa & Massage Da Nang",
    lead: isVi
      ? "Tại Danama Spa, chúng tôi không chỉ cung cấp dịch vụ massage, mà mang đến một giải pháp trị liệu toàn diện cho sức khỏe và tinh thần của bạn. Giữa thị trường spa đa dạng tại Đà Nẵng, Danama Spa khẳng định vị thế nhờ vào sự kết hợp hoàn hảo giữa kỹ thuật cổ truyền và tiêu chuẩn phục vụ hiện đại."
      : "At Danama Spa, we go beyond simple massage to deliver holistic restoration for both body and mind. Located at 274 2 Thang 9 Street in Da Nang, we unite time-honored Eastern therapy techniques with attentive modern hospitality.",
    stats: [
      { value: "274", label: isVi ? "Đường 2 Tháng 9, Đà Nẵng" : "2 Thang 9 Street, Da Nang" },
      {
        value: isVi ? "4,9★" : "4.9★",
        label: isVi ? "Đánh giá khách hàng" : "Guest rating",
      },
      { value: "18", label: isVi ? "liệu trình" : "treatments" },
      { value: "6", label: isVi ? "ngôn ngữ menu" : "menu languages" },
    ],
    ingredients: [
      {
        icon: "star" as const,
        title: isVi ? "Dermalogica chính hãng" : "Authentic Dermalogica",
        body: isVi
          ? "Thương hiệu chăm sóc da chuyên nghiệp từ California (Mỹ) — không cồn, không paraben, dùng cho toàn bộ liệu trình da mặt."
          : "Professional California skincare — alcohol-free and paraben-free formulas used across all facial treatments.",
      },
      {
        icon: "leaf" as const,
        title: isVi ? "Thảo dược Việt" : "Vietnamese Botanicals",
        body: isVi
          ? "Thảo dược núi Trà My, trầm hương Quảng Nam; dầu dừa ép lạnh trong gội đầu dưỡng sinh."
          : "Tra My highland herbs, Quang Nam agarwood, and cold-pressed organic coconut oil for head spa rituals.",
      },
      {
        icon: "drop" as const,
        title: isVi ? "Tinh dầu thiên nhiên" : "Pure Essential Oils",
        body: isVi
          ? "Dầu nền olive nhập từ Ý, tinh dầu chưng cất hơi nước — oải hương, cam, ngọc lan tây."
          : "Italian olive carrier oil infused with steam-distilled lavender, sweet orange, and ylang-ylang essences.",
      },
      {
        icon: "luggage" as const,
        title: isVi ? "Tiện cho khách du lịch" : "Traveler-Friendly Care",
        body: isVi
          ? "Giữ hành lý và phòng tắm miễn phí, đưa đón cho liệu trình từ 90 phút, mở cửa 7:30 – 19:30."
          : "Free luggage storage and showers, complimentary pickup for 90+ min treatments, open 7:30 AM – 7:30 PM.",
      },
    ],
    vows: [
      {
        title: isVi ? "Chất lượng" : "Uncompromising Quality",
        body: isVi
          ? "Không chạy đua về giá — chỉ kiên định với chất lượng dịch vụ không thỏa hiệp, từ tiêu chuẩn vệ sinh đến từng thao tác của kỹ thuật viên."
          : "We never cut corners on price competition — upholding strict hygiene standards and disciplined hands-on technique in every session.",
      },
      {
        title: isVi ? "Minh bạch" : "Complete Transparency",
        body: isVi
          ? "Giá niêm yết rõ ràng theo menu tại 274 Đường 2 Tháng 9, đã gồm tip, không phụ thu — khách biết trước mình trả bao nhiêu."
          : "Every price is clearly posted at 274 2 Thang 9 Street, includes tips, and carries zero hidden fees.",
      },
    ],
    coreValues: [
      {
        title: isVi ? "Sự Chuyên Nghiệp và Tận Tâm" : "Professionalism & Care",
        body: isVi
          ? "Từ khâu tư vấn đến chăm sóc sau liệu trình, mọi quy trình đều được thực hiện bài bản và chỉn chu, mang đến trải nghiệm massage Đà Nẵng trọn vẹn nhất."
          : "From pre-session consultation to post-treatment herbal tea, every detail is thoughtfully tailored to your comfort.",
      },
      {
        title: isVi ? "Chất Lượng Là Ưu Tiên Hàng Đầu" : "Quality Above All",
        body: isVi
          ? "Chúng tôi luôn tuân thủ những tiêu chuẩn khắt khe nhất, khẳng định vững chắc vị thế của Danama Spa trong top những spa uy tín tại Đà Nẵng."
          : "Rigorous therapist training and authentic botanical materials keep Danama Spa among Da Nang's top-rated wellness destinations.",
      },
      {
        title: isVi ? "Không Ngừng Đổi Mới" : "Continuous Refinement",
        body: isVi
          ? "Chúng tôi liên tục cập nhật, hoàn thiện các kỹ thuật và phác đồ trị liệu phù hợp thể trạng từng vị khách."
          : "We continuously evolve our therapy protocols to meet the recovery needs of international travelers and local guests alike.",
      },
      {
        title: isVi ? "Không Gian Thư Giãn Đầy Nghệ Thuật" : "Artful Sanctuary Design",
        body: isVi
          ? "Mỗi phòng trị liệu đều được chăm chút tỉ mỉ với sự hòa quyện tinh tế giữa ánh sáng, hương thơm và âm nhạc du dương."
          : "Every treatment room harmonizes warm lighting, natural fragrance, and gentle acoustic ambience for deep calm.",
      },
    ],
    communityBullets: isVi
      ? [
          "Sử dụng các sản phẩm thân thiện với môi trường.",
          "Giảm thiểu rác thải nhựa.",
          "Hạn chế tối đa các hóa chất độc hại.",
          "Chung tay bảo vệ môi trường biển Đà Nẵng.",
        ]
      : [
          "Eco-conscious botanical products throughout every ritual.",
          "Reducing single-use plastics across both spa branches.",
          "Minimizing harsh synthetic chemicals.",
          "Monthly wellness workshops & My Khe Beach cleanups.",
        ],
  };
}
