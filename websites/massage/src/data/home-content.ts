import { SITE_PHONE_DISPLAY } from "@/data/site-config";
import { viEn } from "@/lib/i18n";
import type { HeroSlide, LangCode } from "@/types/spa";

export const MOBILE_HERO_IMAGES = [
  "/images/danama/danama_hero_lobby.jpg",
  "/images/danama/danama_hero_foot_soak.jpg",
  "/images/danama/danama_hero_couple_suite.jpg",
  "/images/danama/danama_hero_sanctuary.jpg",
];

export function getHeroSlides(lang: LangCode): HeroSlide[] {
  if (lang === "vi") {
    return [
      {
        imageUrl: "/images/danama/danama_hero_lobby.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[0],
        kicker: "Danama Spa & Massage · 274 Đường 2 Tháng 9",
        heading: "Chậm lại một nhịp – Để cơ thể được vỗ về từ gốc",
        subheading: "Không gian dưỡng sinh yên tĩnh tại 274 Đường 2 Tháng 9, Đà Nẵng — mở cửa 7:30 – 19:30 mỗi ngày.",
      },
      {
        imageUrl: "/images/danama/danama_hero_foot_soak.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[1],
        kicker: "Nhóm Thư Giãn Bằng Nước · Từ 190.000đ",
        heading: "Gội đầu dưỡng sinh thảo mộc & thư giãn chân",
        subheading: "Gội đầu dưỡng sinh 45–120 phút từ 190.000đ và ngâm chân bấm huyệt từ 250.000đ.",
      },
      {
        imageUrl: "/images/danama/danama_hero_couple_suite.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[2],
        kicker: "Nhóm Danama VIP Massage",
        heading: "Không gian riêng tư & trải nghiệm VIP trọn vẹn",
        subheading: "Gói Danama VIP, Intermediate & Premium 120–150 phút trong phòng trị liệu yên tĩnh.",
      },
      {
        imageUrl: "/images/danama/danama_hero_sanctuary.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[3],
        kicker: "Vững trong chuyên môn • Mềm trong chăm sóc",
        heading: "Dưỡng sinh chuyên sâu & Massage thư giãn Body",
        subheading: "Massage Đầu, Vai, Lưng (Thận), Bụng (Tỳ Vị), Gan, Body & Thái — bảng giá niêm yết rõ ràng.",
      },
    ];
  }

  return [
    {
      imageUrl: "/images/danama/danama_hero_lobby.jpg",
      mobileImageUrl: MOBILE_HERO_IMAGES[0],
      kicker: viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang"),
      heading: viEn(
        lang,
        "Chậm lại một nhịp – Để cơ thể được vỗ về từ gốc",
        "Slow down a beat — Deep restoration from within"
      ),
      subheading: viEn(
        lang,
        "274 Đường 2 Tháng 9, Đà Nẵng. Ghé Danama Spa để thư giãn theo cách của riêng bạn.",
        "274 2 Thang 9 Street, Da Nang. Choose a treatment that fits your time in Da Nang."
      ),
    },
    {
      imageUrl: "/images/danama/danama_hero_foot_soak.jpg",
      mobileImageUrl: MOBILE_HERO_IMAGES[1],
      kicker: viEn(lang, "Thư Giãn Bằng Nước · Từ 190.000đ", "Water & Head Spa · From 190,000 VND"),
      heading: viEn(
        lang,
        "Gội đầu dưỡng sinh thảo mộc & thư giãn chân",
        "Herbal Head Spa & Foot Relaxation"
      ),
      subheading: viEn(
        lang,
        "Chọn liệu trình và thời lượng phù hợp với lịch trình của bạn.",
        "Choose a treatment and duration that fit your schedule."
      ),
    },
    {
      imageUrl: "/images/danama/danama_hero_couple_suite.jpg",
      mobileImageUrl: MOBILE_HERO_IMAGES[2],
      kicker: viEn(lang, "Nhóm Danama VIP Massage", "Danama VIP Massage Packages"),
      heading: viEn(
        lang,
        "Không gian riêng tư để nghỉ ngơi",
        "A private space to unwind"
      ),
      subheading: viEn(
        lang,
        "Khám phá các liệu trình massage và spa tại Danama Spa Đà Nẵng.",
        "Explore massage and spa treatments at Danama Spa in Da Nang."
      ),
    },
    {
      imageUrl: "/images/danama/danama_hero_sanctuary.jpg",
      mobileImageUrl: MOBILE_HERO_IMAGES[3],
      kicker: viEn(lang, "Vững trong chuyên môn • Mềm trong chăm sóc", "Skilled hands • Gentle care"),
      heading: viEn(
        lang,
        "Chăm chút trong từng trải nghiệm",
        "Thoughtful care in every touch"
      ),
      subheading: viEn(
        lang,
        "Trị liệu chuyên sâu & chăm sóc toàn thân — giá niêm yết đã gồm tip.",
        "Holistic body therapy & serene private rooms — transparent prices with tips included."
      ),
    },
  ];
}

export function getHomeTickerItems(lang: LangCode) {
  return [
    {
      icon: "star" as const,
      text: viEn(
        lang,
        "274 Đường 2 Tháng 9, Đà Nẵng",
        "274 2 Thang 9 Street, Da Nang"
      ),
    },
    {
      icon: "price" as const,
      text: viEn(lang, "Vững trong chuyên môn • Mềm trong chăm sóc", "Skilled hands • Gentle care"),
    },
    {
      icon: "luggage" as const,
      text: viEn(lang, "Gội đầu dưỡng sinh từ 190.000đ", "Herbal Head Spa from 190,000 VND"),
    },
    {
      icon: "shuttle" as const,
      text: viEn(lang, "Đặt lịch trực tuyến", "Online booking"),
    },
    {
      icon: "drop" as const,
      text: viEn(
        lang,
        "Mở cửa mỗi ngày 7:30 – 19:30",
        "Open daily 7:30 AM – 7:30 PM"
      ),
    },
  ];
}

export function getPrivileges(lang: LangCode) {
  return [
    {
      icon: "luggage" as const,
      title:
        lang === "vi"
          ? "Phòng trị liệu riêng tư & giữ hành lý miễn phí"
          : "Private Suites & Complimentary Luggage Storage",
      description:
        lang === "vi"
          ? "Không gian giường trị liệu tách biệt ấm cúng, phòng tắm sạch sẽ và khu gửi hành lý tiện lợi tại 274 Đường 2 Tháng 9."
          : "Serene private treatment suites, clean showers, and complimentary luggage storage at 274 2 Thang 9 Street.",
      image: "/images/danama/danama_couple_arches.jpg",
    },
    {
      icon: "leaf" as const,
      title:
        lang === "vi"
          ? "Trà thảo mộc ấm & tráng miệng sau liệu trình"
          : "Warm Herbal Tea & Light Refreshments",
      description:
        lang === "vi"
          ? "Thưởng thức trà thảo mộc ấm nóng cùng trái cây tươi và sữa chua nhẹ sau mỗi buổi trị liệu giúp cơ thể hồi sức êm ái."
          : "Unwind after every session with steaming herbal tea, fresh fruit, and light refreshments.",
      image: "/images/danama/danama_herbal_oils.jpg",
    },
    {
      icon: "price" as const,
      title:
        lang === "vi"
          ? "Quầy đón tiếp & bảng giá minh bạch từ 190.000đ"
          : "Welcoming Desk & Transparent Menu from 190,000 VND",
      description:
        lang === "vi"
          ? "4 nhóm dịch vụ niêm yết rõ ràng ngay tại quầy lễ tân 274 Đường 2 Tháng 9 — đã bao gồm tip, không phụ thu ẩn."
          : "4 clear service tiers published at our 274 2 Thang 9 Street front desk — tips included, zero hidden fees.",
      image: "/images/danama/danama_floral_desk.jpg",
    },
  ];
}

export const SPACE_GALLERY = [
  {
    src: "/images/danama/real-space-mat-tien.jpg",
    captionVi: "Mặt tiền Danama Spa · 274 Đường 2 Tháng 9, Đà Nẵng",
    captionEn: "Danama Spa Storefront · 274 2 Thang 9 Street, Da Nang",
  },
  {
    src: "/images/danama/real-space-sanh-le-tan.jpg",
    captionVi: "Sảnh đón tiếp với bảng hiệu Danama Beauty – Dental – Massage",
    captionEn: "Welcome Lounge with Danama Beauty – Dental – Massage Backdrop",
  },
  {
    src: "/images/danama/real-phong-massage-giuong.jpg",
    captionVi: "Phòng trị liệu giường êm ái, rèm riêng và khăn thêu logo Danama",
    captionEn: "Private Curtained Treatment Beds with Embroidered Danama Towels",
  },
  {
    src: "/images/danama/real-goi-dau-duong-sinh.jpg",
    captionVi: "Khu vực Gội Đầu Dưỡng Sinh thảo mộc với gối thêu logo và sả tươi",
    captionEn: "Herbal Head Spa Suite with Fresh Lemongrass & Branded Bolsters",
  },
  {
    src: "/images/danama/real-space-phong-vip.jpg",
    captionVi: "Phòng VIP cửa kính hướng Đường 2 Tháng 9 với khăn thêu logo Danama",
    captionEn: "Private VIP Window Room Overlooking 2 Thang 9 Street",
  },
  {
    src: "/images/danama/real-space-tra-sua-chua.jpg",
    captionVi: "Khay trà thảo mộc ấm, chuối và sữa chua phục vụ sau liệu trình",
    captionEn: "Warm Herbal Tea, Banana & Yogurt After-Care Tray",
  },
];

export const HOME_FAQS_VI = [
  {
    question: "Danama Spa có những nhóm dịch vụ nào?",
    answer:
      "Menu chính thức tại Danama Spa gồm 4 nhóm: I. Dưỡng sinh chuyên sâu (Đầu, Vai, Lưng-Thận, Bụng-Tỳ Vị, Gan — đồng giá 600.000đ/90 phút); II. Massage thư giãn Body & Thái (60–120 phút, từ 600.000đ); III. Thư giãn bằng nước (Gội đầu dưỡng sinh từ 190.000đ, Thư giãn chân từ 250.000đ); IV. Danama VIP Massage (800.000đ – 1.500.000đ).",
  },
  {
    question: "Danama Spa có dịch vụ xe đưa đón khách du lịch không?",
    answer:
      "Danama Spa hỗ trợ đưa đón miễn phí trong bán kính 5km khi sử dụng dịch vụ massage từ 90 phút trở lên (nhóm 2 người miễn phí 1 chiều, nhóm từ 4 người miễn phí 2 chiều). Vui lòng đặt trước qua hotline để lễ tân sắp xếp.",
  },
  {
    question: "Danama Spa có phòng riêng và giữ hành lý miễn phí không?",
    answer:
      "Có. Danama Spa có khu vực giường riêng có rèm ngăn ấm cúng, phòng VIP cửa kính, phòng tắm sạch sẽ, giữ hành lý miễn phí và phục vụ trà thảo mộc, tráng miệng nhẹ sau liệu trình.",
  },
  {
    question: "Danama Spa mở cửa từ mấy giờ đến mấy giờ?",
    answer:
      "Danama Spa tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng mở cửa hằng ngày từ 7:30 sáng đến 19:30 tối.",
  },
  {
    question: "Đến Danama Spa lần đầu nên chọn gói nào?",
    answer:
      "Nếu muốn thư giãn nhanh nhẹ nhàng, bạn có thể chọn Gội Đầu Dưỡng Sinh (từ 190.000đ) hoặc Thư Giãn Chân (từ 250.000đ). Nếu cần phục hồi sâu, khách thường chọn nhóm Dưỡng Sinh Chuyên Sâu (Đầu / Vai / Lưng 90 phút — 600.000đ), Massage Body/Thái hoặc Gói Danama VIP 120 phút (800.000đ).",
  },
  {
    question: "Giá dịch vụ trên bảng giá đã bao gồm tip chưa?",
    answer:
      "Tất cả giá niêm yết trên website và bảng giá tại 274 Đường 2 Tháng 9, Đà Nẵng đều minh bạch, đã bao gồm tiền tip và không phụ thu ẩn.",
  },
  {
    question: "Làm thế nào để đặt lịch tại Danama Spa Đà Nẵng?",
    answer: `Bạn có thể nhấn nút Đặt lịch ngay trên website để chọn gói dịch vụ và khung giờ trong 1 phút, hoặc gọi/nhắn Zalo trực tiếp hotline ${SITE_PHONE_DISPLAY}.`,
  },
];

export const HOME_FAQS_EN = [
  {
    question: "What service groups are on Danama Spa's official menu?",
    answer:
      "Our menu features 4 groups: I. Deep Wellness (Head, Shoulder, Back, Abdominal, Eastern Herbal — 600,000 VND / 90 min); II. Body & Thai Relaxation Massage (60–120 min from 600,000 VND); III. Water & Head Spa (Herbal Head Spa from 190,000 VND, Foot Relaxation from 250,000 VND); IV. Danama VIP Packages (800,000 – 1,500,000 VND).",
  },
  {
    question: "Are tips included in the listed prices?",
    answer:
      "Yes. Every listed price on our website and in-spa menu at 274 2 Thang 9 Street already includes tips, with zero hidden fees.",
  },
  {
    question: "Do you offer private rooms, showers, and luggage storage?",
    answer:
      "Yes. We provide cozy curtained treatment suites, VIP window rooms, clean shower facilities, complimentary luggage storage, and warm post-treatment tea & light fruit.",
  },
  {
    question: "What are Danama Spa's opening hours?",
    answer:
      "We are open daily from 7:30 AM to 7:30 PM at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang.",
  },
  {
    question: "Which treatments are best for first-time guests?",
    answer:
      "For a light refresh, try our Herbal Head Spa (from 190,000 VND) or Foot Relaxation (from 250,000 VND). For deeper relief, guests love our 90-min Deep Wellness series (600,000 VND), Full Body / Thai Massage, or the 120-min Danama VIP Massage (800,000 VND).",
  },
  {
    question: "How do I book an appointment at Danama Spa?",
    answer: `Click 'Book now' on the website to reserve your treatment, date, and time in under a minute, or call/Zalo our hotline ${SITE_PHONE_DISPLAY}.`,
  },
];
