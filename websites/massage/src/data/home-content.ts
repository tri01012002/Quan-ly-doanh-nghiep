import { SITE_MAP_URL, SITE_PHONE_DISPLAY } from "@/data/site-config";
import { viEn } from "@/lib/i18n";
import type { HeroSlide, LangCode } from "@/types/spa";

export const MOBILE_HERO_IMAGES = [
  "/images/danama/danama_hero_lobby.jpg",
  "/images/danama/danama_hero_foot_soak.jpg",
  "/images/danama/danama_hero_couple_suite.jpg",
  "/images/danama/danama_hero_thai_shiatsu.jpg",
  "/images/danama/danama_bamboo_massage.jpg",
];

export function getHeroSlides(lang: LangCode): HeroSlide[] {
  if (lang === "vi") {
    return [
      {
        imageUrl: "/images/danama/danama_hero_lobby.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[0],
        kicker: "Danama Spa & Massage Đà Nẵng",
        heading: "Thư giãn trọn vẹn giữa lòng phố biển",
        subheading: "274 Đường 2 Tháng 9, Đà Nẵng — không gian trị liệu yên tĩnh mỗi ngày.",
      },
      {
        imageUrl: "/images/danama/danama_hero_foot_soak.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[1],
        kicker: "Danama Spa & Massage Đà Nẵng",
        heading: "Dành một chút thời gian cho bản thân",
        subheading: "Chọn liệu trình và thời lượng phù hợp với lịch trình của bạn.",
      },
      {
        imageUrl: "/images/danama/danama_hero_couple_suite.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[2],
        kicker: "Danama Spa & Massage Đà Nẵng",
        heading: "Không gian riêng tư để nghỉ ngơi",
        subheading: "Khám phá các liệu trình massage và spa tại Danama Spa Đà Nẵng.",
      },
      {
        imageUrl: "/images/danama/danama_hero_thai_shiatsu.jpg",
        mobileImageUrl: MOBILE_HERO_IMAGES[3],
        kicker: "Danama Spa & Massage Đà Nẵng",
        heading: "Chăm chút trong từng trải nghiệm",
        subheading: "Trị liệu chuyên sâu & chăm sóc toàn thân — giá niêm yết đã gồm tip.",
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
        "Thư giãn trọn vẹn giữa lòng phố biển",
        "A restorative pause in Da Nang"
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
      kicker: viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang"),
      heading: viEn(
        lang,
        "Dành một chút thời gian cho bản thân",
        "Take a little time for yourself"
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
      kicker: viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang"),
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
      imageUrl: "/images/danama/danama_hero_thai_shiatsu.jpg",
      mobileImageUrl: MOBILE_HERO_IMAGES[3],
      kicker: viEn(lang, "Danama Spa & Massage Đà Nẵng", "Danama Spa & Massage Da Nang"),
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
      text: viEn(lang, "Mở cửa mỗi ngày", "Open daily"),
    },
    {
      icon: "luggage" as const,
      text: viEn(lang, "Nhiều lựa chọn massage & spa", "Massage and spa treatments"),
    },
    {
      icon: "shuttle" as const,
      text: viEn(lang, "Đặt lịch trực tuyến", "Online booking"),
    },
    {
      icon: "drop" as const,
      text: viEn(
        lang,
        "Thông tin cho khách quốc tế",
        "Information for international guests"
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
          ? "Giữ hành lý & phòng tắm miễn phí"
          : "Complimentary Luggage Storage & Shower",
      description:
        lang === "vi"
          ? "Thuận tiện cho khách check-out khách sạn hoặc chuẩn bị ra sân bay Đà Nẵng."
          : "Ideal for guests checking out of hotels or refreshing before an evening flight from Da Nang.",
      image: "/images/danama/danama_arch_lounge.jpg",
    },
    {
      icon: "shuttle" as const,
      title:
        lang === "vi"
          ? "Dịch vụ xe đưa đón tại Danama Spa"
          : "Complimentary Shuttle Pickup in Da Nang",
      description:
        lang === "vi"
          ? "Hỗ trợ đưa đón miễn phí bán kính 5km cho liệu trình từ 90 phút (1 chiều nhóm 2 khách, 2 chiều nhóm 4 khách)."
          : "Free transfer within 5 km for 90+ min treatments (one-way for 2 guests, round-trip for 4+ guests).",
      image: "/images/danama/danama_floral_desk.jpg",
    },
    {
      icon: "price" as const,
      title:
        lang === "vi"
          ? "Giá niêm yết, đã gồm tiền tip"
          : "Transparent Pricing, Tips Included",
      description:
        lang === "vi"
          ? "Bảng giá rõ ràng ngay tại 274 Đường 2 Tháng 9, đã bao gồm tiền tip, không phụ thu ẩn."
          : "Clear published menu at 274 2 Thang 9 Street with tips included and zero hidden fees.",
      image: "/images/danama/danama_herbal_oils.jpg",
    },
  ];
}

export const SPACE_GALLERY = [
  {
    src: "/images/danama/danama_hero_lobby.jpg",
    captionVi: "Sảnh đón khách Danama Spa · 274 Đường 2 Tháng 9",
    captionEn: "Danama Spa Reception Lobby · 274 2 Thang 9 Street",
  },
  {
    src: "/images/danama/danama_couple_arches.jpg",
    captionVi: "Phòng trị liệu vòm xanh rừng ấm cúng ánh nến",
    captionEn: "Warm Forest-Green Arched Treatment Suites",
  },
  {
    src: "/images/danama/danama_booking_sanctuary.jpg",
    captionVi: "Liệu pháp tre nóng & tinh dầu thảo mộc tại phòng riêng",
    captionEn: "Warm Bamboo & Herbal Oil Private Therapy Suite",
  },
  {
    src: "/images/danama/danama_hero_couple_suite.jpg",
    captionVi: "Không gian phòng đôi riêng tư tại Danama Spa",
    captionEn: "Private Couple Suite at Danama Spa",
  },
  {
    src: "/images/danama/danama_botanical_window.jpg",
    captionVi: "Kiến trúc sinh thái thanh lịch giữa lòng Đà Nẵng",
    captionEn: "Botanical Architectural Sanctuary in Da Nang",
  },
  {
    src: "/images/danama/danama_rose_towels.jpg",
    captionVi: "Nghi thức đón tiếp khăn ấm & trà hoa thảo mộc",
    captionEn: "Warm Linen & Botanical Tea Welcome Ritual",
  },
];

export const GUEST_REVIEWS = [
  {
    author: "Zack Pace",
    platform: "Google",
    rating: 5,
    avatar: "",
    text: "Very good massage, went for the Danama Signature Therapy and will definitely be coming back.",
    sourceUrl: SITE_MAP_URL,
  },
  {
    author: "David",
    platform: "Google",
    rating: 5,
    avatar: "",
    text: "Exceptional 90-minute 4-handed massage that included hot stones. I feel like a new man!",
    sourceUrl: SITE_MAP_URL,
  },
  {
    author: "Min-Ji Kim",
    platform: "Google",
    rating: 5,
    avatar: "",
    text: "Clean rooms, attentive therapists, tips already included so no awkwardness at checkout. Loved the bamboo massage in Da Nang!",
    sourceUrl: SITE_MAP_URL,
  },
];

export const PRESS_ARTICLES = [
  {
    source: "Gia Đình & Sức Khỏe Đời Sống",
    titleVi: "Danama Spa – Thiên đường massage thư giãn đích thực tại Đà Nẵng",
    titleEn: "Danama Spa – An Authentic Relaxation Sanctuary in Da Nang",
    date: "31/12/2025",
    image: "/images/danama/danama_hero_lobby.jpg",
    href: "/vi/gioi-thieu",
  },
  {
    source: "Báo Đà Nẵng",
    titleVi: "Gội đầu chuyên sâu: Xu hướng chăm sóc sức khỏe và tinh thần đang được ưa chuộng",
    titleEn: "Nourishing Head Spa: The Rising Holistic Wellness Trend in Da Nang",
    date: "03/10/2025",
    image: "/images/danama/danama_head_spa.jpg",
    href: "/vi/goi-dau-duong-sinh",
  },
  {
    source: "ArtTimes / 24h",
    titleVi: "Foot Massage tại Đà Nẵng – Bí quyết phục hồi cơ thể và tinh thần tại Danama Spa",
    titleEn: "Foot Massage in Da Nang – Restoring Body & Spirit at Danama Spa",
    date: "18/07/2025",
    image: "/images/danama/danama_hero_foot_soak.jpg",
    href: "/vi/foot-massage",
  },
  {
    source: "Golook",
    titleVi: "Massage – Liệu pháp chăm sóc sức khỏe và thư giãn toàn diện",
    titleEn: "Massage – Comprehensive Wellness & Restorative Body Care",
    date: "26/09/2025",
    image: "/images/danama/danama_hot_stone.jpg",
    href: "/vi/dich-vu",
  },
];

export const HOME_FAQS_VI = [
  {
    question: "Danama Spa có dịch vụ xe đưa đón khách du lịch không?",
    answer:
      "Danama Spa hỗ trợ đưa đón miễn phí trong bán kính 5km khi sử dụng dịch vụ massage từ 90 phút trở lên. Nhóm 2 người được miễn phí 1 chiều (đón đi hoặc đưa về), nhóm 4 người được miễn phí cả 2 chiều. Ngoài ra, spa hỗ trợ đưa đón sân bay có phụ phí theo khoảng cách thực tế.",
  },
  {
    question: "Danama Spa có những tiện ích đặc biệt nào?",
    answer:
      "Danama Spa có phòng trị liệu riêng tư, phòng đôi, phòng nhóm 2–5 giường, nước thảo mộc chào đón, phòng tắm miễn phí, hỗ trợ gửi hành lý và lễ tân giao tiếp tiếng Việt, tiếng Anh, tiếng Hàn.",
  },
  {
    question: "Danama Spa có phòng tắm và phòng massage riêng không?",
    answer:
      "Có. Danama Spa cung cấp phòng riêng cho khách cá nhân, cặp đôi và gia đình cùng phòng tắm sạch sẽ đầy đủ khăn ấm và đồ dùng cá nhân miễn phí.",
  },
  {
    question: "Danama Spa mở cửa đến mấy giờ?",
    answer:
      "Danama Spa tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng mở cửa hằng ngày từ 7:30 sáng đến 19:30 tối.",
  },
  {
    question: "Đến Danama Spa nên đặt dịch vụ nào?",
    answer:
      "Khách lần đầu thường chọn Trị Liệu Toàn Thân Kiểu Danama (90 phút), Liệu Pháp Tre Nóng, Massage Aroma tinh dầu hoặc Gội Đầu Dưỡng Sinh kết hợp thư giãn cổ vai gáy.",
  },
  {
    question: "Tôi có thể gửi hành lý tại Danama Spa trước khi ra sân bay không?",
    answer:
      "Hoàn toàn được. Quầy lễ tân giữ hành lý miễn phí suốt thời gian bạn sử dụng dịch vụ và hỗ trợ gọi xe ra sân bay Đà Nẵng nhanh chóng.",
  },
  {
    question: "Giá dịch vụ massage tại Danama Spa đã bao gồm tip chưa?",
    answer:
      "Tất cả giá niêm yết trên website và menu tại 274 Đường 2 Tháng 9, Đà Nẵng đều đã bao gồm tiền tip, không phát sinh phụ thu ẩn.",
  },
  {
    question: "Làm thế nào để đặt lịch massage tại Danama Spa Đà Nẵng?",
    answer: `Bạn có thể nhấn nút Đặt lịch ngay trên website để chọn liệu trình và khung giờ trong 1 phút, hoặc gọi trực tiếp hotline ${SITE_PHONE_DISPLAY}.`,
  },
];

export const HOME_FAQS_EN = [
  {
    question: "Does Danama Spa offer free pickup & drop-off in Da Nang?",
    answer:
      "Yes. Danama Spa offers complimentary transfer within 5 km for 90-minute or longer treatments: one-way free transfer for groups of 2 guests, and round-trip free transfer for groups of 4 or more.",
  },
  {
    question: "Are tips included in the listed prices?",
    answer:
      "Yes. Every listed price on our website and in-spa menu at 274 2 Thang 9 Street already includes tips, with zero hidden fees.",
  },
  {
    question: "Do you have private rooms and complimentary showers?",
    answer:
      "Yes. We feature private single, couple, and family rooms (2–5 beds), along with clean private shower facilities and complimentary luggage storage.",
  },
  {
    question: "What are Danama Spa's opening hours?",
    answer:
      "We are open daily from 7:30 AM to 7:30 PM at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang.",
  },
  {
    question: "Which treatment is most popular for first-time guests?",
    answer:
      "First-time visitors love our 90-minute Danama Signature Therapy, Warm Bamboo Therapy, Four Hands Therapy, and the Head Spa & Full Body Relaxation Combo.",
  },
  {
    question: "Can I store my luggage before heading to Da Nang Airport?",
    answer:
      "Yes. Ask our front desk for complimentary luggage storage during your treatment; we are also happy to help arrange airport transport afterwards.",
  },
  {
    question: "How do I book an appointment at Danama Spa?",
    answer: `Click 'Book now' on the website to reserve your treatment, date, and time in under a minute, or call our hotline ${SITE_PHONE_DISPLAY}.`,
  },
];
