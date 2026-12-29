import { buildPublicHref } from "@/lib/i18n";
import type { LangCode, NavItem, PriceOption, ServiceItem, ServiceMenuEntry } from "@/types/spa";

interface ServiceSeed {
  id: number;
  key: string;
  groupKey: "massage" | "facial" | "hair";
  categoryBucket: "massage" | "foot" | "head" | "face" | "family" | "combo";
  slug: string;
  imageUrl: string;
  names: Record<LangCode, string>;
  descriptions: Partial<Record<LangCode, string>>;
  priceOptions: PriceOption[];
}

export const SERVICE_CATALOG: ServiceSeed[] = [
  {
    id: 1,
    key: "facial-treatment",
    groupKey: "facial",
    categoryBucket: "face",
    slug: "intensive-facial-care",
    imageUrl: "/images/danama/danama_facial_care.jpg",
    names: {
      vi: "Chăm Sóc Da Mặt Chuyên Sâu",
      en: "Intensive Facial Skincare",
      ko: "인텐시브 페이셜 트리트먼트",
      zh: "深层脸部护理",
      ja: "フェイシャル・ディープケア",
      ru: "Глубокий уход за лицом",
    },
    descriptions: {
      vi: "Làm sạch sâu, cấp ẩm và phục hồi làn da bằng mỹ phẩm Dermalogica chính hãng không cồn, không paraben.",
      en: "Deep cleansing, hydration, and skin rejuvenation using authentic Dermalogica skincare formulations.",
    },
    priceOptions: [
      { id: 279, code: "70min", price: 850000, durationMinutes: 70 },
      { id: 280, code: "90min", price: 1150000, durationMinutes: 90 },
    ],
  },
  {
    id: 2,
    key: "aroma-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "massage-aroma",
    imageUrl: "/images/danama/danama_aroma_massage.jpg",
    names: {
      vi: "Thư Giãn Bằng Tinh Dầu Thơm",
      en: "Aroma Body Therapy",
      ko: "아로마 바디 테라피",
      zh: "芳香精油全身按摩",
      ja: "アロマボディトリートメント",
      ru: "Аромамассаж всего тела",
    },
    descriptions: {
      vi: "Thư giãn toàn thân với tinh dầu thiên nhiên chưng cất hơi nước cùng dầu nền olive Ý trong không gian riêng tư.",
      en: "Unwind with aromatic steam-distilled essential oils and Italian olive carrier oil in a calm private setting.",
    },
    priceOptions: [
      { id: 218, code: "60min", price: 550000, durationMinutes: 60 },
      { id: 219, code: "90min", price: 700000, durationMinutes: 90 },
      { id: 220, code: "120min", price: 850000, durationMinutes: 120 },
    ],
  },
  {
    id: 3,
    key: "foot-massage",
    groupKey: "massage",
    categoryBucket: "foot",
    slug: "foot-massage",
    imageUrl: "/images/danama/danama_hero_foot_soak.jpg",
    names: {
      vi: "Trị Liệu Chân Đá Nóng & Dầu Nóng Thảo Mộc",
      en: "Hot Stone & Warming Herbal Balm Foot Therapy",
      ko: "핫스톤 & 온열 허브 오일 발 마사지",
      zh: "热石足部护理与温感草本热油疗法",
      ja: "ホットストーン＆温感ハーブオイル フットセラピー",
      ru: "Терапия для ног с горячими камнями и согревающим травяным бальзамом",
    },
    descriptions: {
      vi: "Bấm huyệt lòng bàn chân kết hợp đá bazan ấm và dầu thảo mộc giúp giảm nhức mỏi nhanh sau khi di chuyển.",
      en: "Targeted foot reflexology paired with heated basalt stones and warming herbal balm to soothe tired legs.",
    },
    priceOptions: [
      { id: 268, code: "60min", price: 600000, durationMinutes: 60 },
      { id: 269, code: "90min", price: 750000, durationMinutes: 90 },
      { id: 270, code: "120min", price: 900000, durationMinutes: 120 },
    ],
  },
  {
    id: 4,
    key: "4-hands-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "four-hand-massage",
    imageUrl: "/images/danama/danama_couple_arches.jpg",
    names: {
      vi: "Liệu Pháp 4 Tay Cao Cấp",
      en: "Four Hands Therapy",
      ko: "4핸드 마사지",
      zh: "高端四手疗法",
      ja: "4ハンドプレミアムセラピー",
      ru: "Терапия четырьмя руками",
    },
    descriptions: {
      vi: "Trải nghiệm massage đồng bộ đẳng cấp do hai kỹ thuật viên phối hợp nhịp nhàng cùng đá nóng thảo mộc.",
      en: "A synchronized luxury treatment performed seamlessly by two therapists working in harmony with hot stones.",
    },
    priceOptions: [{ id: 239, code: "90min", price: 1300000, durationMinutes: 90 }],
  },
  {
    id: 5,
    key: "thai-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "thai-massage",
    imageUrl: "/images/danama/danama_thai_shiatsu.jpg",
    names: {
      vi: "Thư Giãn Truyền Thống Thái",
      en: "Traditional Thai Therapy",
      ko: "태국 마사지",
      zh: "传统泰式放松按摩（不使用精油）",
      ja: "伝統的タイマッサージ（オイル不使用）",
      ru: "Традиционная тайская терапия (без масла)",
    },
    descriptions: {
      vi: "Kết hợp động tác kéo giãn cơ thể và bấm huyệt sâu không dùng dầu, giải tỏa căng cứng khớp vai lưng.",
      en: "Oil-free traditional therapy combining assisted yoga stretching and focused acupressure to restore flexibility.",
    },
    priceOptions: [
      { id: 240, code: "60min", price: 600000, durationMinutes: 60 },
      { id: 241, code: "90min", price: 800000, durationMinutes: 90 },
      { id: 242, code: "120min", price: 1050000, durationMinutes: 120 },
    ],
  },
  {
    id: 6,
    key: "shiatsu-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "shiatsu-massage",
    imageUrl: "/images/danama/danama_botanical_window.jpg",
    names: {
      vi: "Bấm Huyệt Kiểu Shiatsu",
      en: "Traditional Shiatsu Japanese Style",
      ko: "일본 SHIATSU 스타일 마사지 (오일 없음)",
      zh: "指压（SHIATSU）穴位按摩（不使用精油）",
      ja: "指圧マッサージ（オイル不使用）",
      ru: "Традиционный японский шиацу (без масла)",
    },
    descriptions: {
      vi: "Nghệ thuật bấm huyệt truyền thống Nhật Bản không dùng dầu, khai thông kinh lạc và cân bằng năng lượng.",
      en: "Authentic Japanese oil-free finger-pressure therapy along meridian pathways to balance energy and relieve stiffness.",
    },
    priceOptions: [
      { id: 235, code: "60min", price: 600000, durationMinutes: 60 },
      { id: 236, code: "90min", price: 800000, durationMinutes: 90 },
      { id: 237, code: "120min", price: 1050000, durationMinutes: 120 },
    ],
  },
  {
    id: 7,
    key: "sensitive-skin-recovery",
    groupKey: "facial",
    categoryBucket: "face",
    slug: "cham-soc-da-mat-nhay-cam",
    imageUrl: "/images/danama/danama_floral_desk.jpg",
    names: {
      vi: "Chăm Sóc Phục Hồi Da Nhạy Cảm",
      en: "Sensitive Skin Recovery Treatment",
      ko: "민감성 피부 페이셜",
      zh: "深层面部护理",
      ja: "インテンシブフェイシャルトリートメント",
      ru: "Интенсивный уход за лицом",
    },
    descriptions: {
      vi: "Làm dịu da kích ứng, giảm đỏ và củng cố hàng rào bảo vệ tự nhiên cho làn da mỏng nhạy cảm.",
      en: "Gentle calming facial designed to reduce redness, restore hydration, and strengthen delicate skin barriers.",
    },
    priceOptions: [{ id: 258, code: "70min", price: 900000, durationMinutes: 70 }],
  },
  {
    id: 8,
    key: "sunburn-recovery-treatment",
    groupKey: "facial",
    categoryBucket: "face",
    slug: "cham-soc-phuc-hoi-da-chay-nang",
    imageUrl: "/images/danama/danama_herbal_oils.jpg",
    names: {
      vi: "Chăm Sóc Phục Hồi Da Cháy Nắng",
      en: "Sunburn Recovery Treatment",
      ko: "애프터선 페이셜 (햇볕 그을림 진정)",
      zh: "晒后修护面部护理",
      ja: "アフターサンフェイシャル",
      ru: "Восстановление кожи после загара",
    },
    descriptions: {
      vi: "Làm mát, cấp ẩm sâu và làm dịu tức thì làn da sau khi tắm biển Mỹ Khê hoặc hoạt động ngoài trời.",
      en: "Cooling after-sun recovery treatment to calm heat, replenish lost moisture, and repair UV-stressed skin.",
    },
    priceOptions: [{ id: 259, code: "70min", price: 900000, durationMinutes: 70 }],
  },
  {
    id: 9,
    key: "bamboo-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "bamboo-massage",
    imageUrl: "/images/danama/danama_bamboo_massage.jpg",
    names: {
      vi: "Liệu Pháp Tre Nóng",
      en: "Warm Bamboo Therapy",
      ko: "대나무 마사지",
      zh: "热竹疗法",
      ja: "バンブー ディープリラクゼーションセラピー",
      ru: "Терапия тёплым бамбуком",
    },
    descriptions: {
      vi: "Sử dụng ống tre tự nhiên hấp nóng 40–45°C lăn ấn sâu vào từng thớ cơ giúp giảm đau nhức và thải độc.",
      en: "Heated natural bamboo stalks roll and knead deep muscle layers to dissolve knots and boost circulation.",
    },
    priceOptions: [
      { id: 248, code: "90min", price: 850000, durationMinutes: 90 },
      { id: 249, code: "120min", price: 1100000, durationMinutes: 120 },
    ],
  },
  {
    id: 10,
    key: "back-neck-and-shoulder-massage",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "neck-and-shoulder-massage",
    imageUrl: "/images/danama/danama_hot_stone.jpg",
    names: {
      vi: "Trị Liệu Chuyên Sâu Cho Lưng - Cổ - Vai - Gáy - Đầu",
      en: "Intensive Head, Neck, Shoulder & Back Therapy",
      ko: "등·목·목덜미·머리 집중 케어",
      zh: "背部、颈部、肩颈及头部深层护理",
      ja: "背中・首・肩・頭部集中ディープセラピー",
      ru: "Интенсивная терапия для головы, шеи, плеч и спины",
    },
    descriptions: {
      vi: "Tập trung giải phóng áp lực vùng cổ vai gáy, lưng trên và đầu — lý tưởng cho khách đi máy bay và dân văn phòng.",
      en: "Focused deep relief for upper back, neck, shoulders, and scalp — ideal after flights or long desk hours.",
    },
    priceOptions: [
      { id: 264, code: "60min", price: 650000, durationMinutes: 60 },
      { id: 265, code: "90min", price: 850000, durationMinutes: 90 },
    ],
  },
  {
    id: 11,
    key: "massage-body-danama-spa",
    groupKey: "massage",
    categoryBucket: "massage",
    slug: "tri-lieu-toan-than-kieu-danama",
    imageUrl: "/images/danama/danama_hot_stone.jpg",
    names: {
      vi: "Trị Liệu Toàn Thân Kiểu Danama",
      en: "Danama Signature Therapy",
      ko: "다나마 전신 마사지",
      zh: "Danama 综合全身理疗",
      ja: "ダナマ式全身セラピー",
      ru: "Фирменная терапия Данама",
    },
    descriptions: {
      vi: "Liệu trình đặc trưng độc quyền của Danama Spa kết hợp tinh dầu ấm, đá nóng và bấm huyệt chuyên sâu.",
      en: "Danama Spa's signature full-body ritual blending aromatic oil strokes, hot stones, and acupressure.",
    },
    priceOptions: [
      { id: 172, code: "90min", price: 750000, durationMinutes: 90 },
      { id: 173, code: "120min", price: 950000, durationMinutes: 120 },
    ],
  },
  {
    id: 12,
    key: "prenatal-massage",
    groupKey: "massage",
    categoryBucket: "family",
    slug: "massage-cho-ba-bau",
    imageUrl: "/images/danama/danama_rose_towels.jpg",
    names: {
      vi: "Chăm Sóc Mẹ Bầu",
      en: "Pregnant Care Therapy",
      ko: "임산부 마사지",
      zh: "孕妇按摩疗程",
      ja: "マタニティリラクゼーション",
      ru: "Терапия для беременных",
    },
    descriptions: {
      vi: "Kỹ thuật nhẹ nhàng, an toàn cho mẹ bầu từ tháng thứ 4 giúp giảm đau lưng hông và phù nề chân.",
      en: "Safe, nurturing side-lying massage tailored for expectant mothers from the 4th month onward.",
    },
    priceOptions: [
      { id: 260, code: "60min", price: 600000, durationMinutes: 60 },
      { id: 261, code: "90min", price: 800000, durationMinutes: 90 },
    ],
  },
  {
    id: 13,
    key: "massage-for-children",
    groupKey: "massage",
    categoryBucket: "family",
    slug: "massage-cho-tre-em",
    imageUrl: "/images/danama/danama_arch_lounge.jpg",
    names: {
      vi: "Chăm Sóc Nhẹ Nhàng Cho Bé",
      en: "Gentle Care for Kids",
      ko: "키즈 마사지",
      zh: "儿童舒缓护理",
      ja: "キッズリラクゼーションケア",
      ru: "Детский массаж",
    },
    descriptions: {
      vi: "Liệu trình êm dịu với dầu dừa thiên nhiên giúp bé thư giãn, ngủ ngon cùng gia đình tại Đà Nẵng.",
      en: "Soft, comforting massage with pure organic coconut oil so children can relax alongside parents.",
    },
    priceOptions: [
      { id: 271, code: "60min", price: 500000, durationMinutes: 60 },
      { id: 272, code: "90min", price: 650000, durationMinutes: 90 },
    ],
  },
  {
    id: 14,
    key: "goi-dau-duong-sinh",
    groupKey: "hair",
    categoryBucket: "head",
    slug: "goi-dau-duong-sinh",
    imageUrl: "/images/danama/danama_head_spa.jpg",
    names: {
      vi: "Gội Đầu Dưỡng Sinh",
      en: "Head Spa With Basic Facial",
      ko: "허브 머리감기 & 헤드 스파",
      zh: "草本洗发 & 头部SPA",
      ja: "ハーブヘアウォッシュ＆ヘッドスパ",
      ru: "Травяное мытьё головы & хед-спа",
    },
    descriptions: {
      vi: "Gội đầu thảo dược núi Trà My kết hợp massage da đầu, cổ vai gáy và chăm sóc da mặt cơ bản.",
      en: "Tra My herbal hair wash paired with acupressure scalp massage, shoulder release, and basic facial care.",
    },
    priceOptions: [
      { id: 252, code: "60min", price: 550000, durationMinutes: 60 },
      { id: 253, code: "90min", price: 700000, durationMinutes: 90 },
    ],
  },
  {
    id: 15,
    key: "foot massage",
    groupKey: "massage",
    categoryBucket: "foot",
    slug: "foot-massage",
    imageUrl: "/images/danama/danama_rose_towels.jpg",
    names: {
      vi: "Thư Giãn Chân Trên Ghế",
      en: "Foot Therapy on the chair",
      ko: "발 마사지 (릴렉스 체어)",
      zh: "休闲椅足部放松护理",
      ja: "リクライニングチェアでのフットリラクゼーション",
      ru: "Терапия стоп на кресле",
    },
    descriptions: {
      vi: "Ngâm chân thảo dược và xoa bóp ấn huyệt bàn chân êm ái ngay trên ghế thư giãn bọc nhung cao cấp.",
      en: "Herbal foot soak and soothing reflexology performed in a plush reclining relaxation chair.",
    },
    priceOptions: [
      { id: 266, code: "60min", price: 500000, durationMinutes: 60 },
      { id: 267, code: "90min", price: 650000, durationMinutes: 90 },
    ],
  },
  {
    id: 16,
    key: "combo xông hơi và phục hồi cơ thể",
    groupKey: "massage",
    categoryBucket: "combo",
    slug: "combo-xong-hoi-va-phuc-hoi-co-the",
    imageUrl: "/images/danama/danama_hero_couple_suite.jpg",
    names: {
      vi: "Combo xông hơi và phục hồi cơ thể",
      en: "Sauna & Body Recovery Combo",
      ko: "사우나 및 바디 회복 콤보",
      zh: "桑拿与身体恢复套餐",
      ja: "サウナ＆ボディリカバリーコース",
      ru: "Комплекс сауны и восстановления организма",
    },
    descriptions: {
      vi: "Combo xông hơi và phục hồi cơ thể tại Danama Spa kéo dài 120 phút, kết hợp xông hơi khô, xông hơi ướt và massage body 90 phút. Liệu trình giúp làm ấm cơ thể, thư giãn các nhóm cơ căng mỏi và mang đến trải nghiệm nghỉ ngơi thoải mái sau những ngày làm việc hoặc vui chơi tại Đà Nẵng.",
      en: "The 120-minute Sauna & Body Recovery Combo at Danama Spa combines a dry sauna, steam sauna, and a 90-minute body massage to warm the body and release muscle fatigue.",
      ko: "다나마 스파의 120분 사우나 및 바디 회복 콤보는 건식 사우나, 습식 사우나와 90분 바디 마사지를 결합한 프로그램입니다.",
      zh: "Danama Spa 的120分钟桑拿与身体恢复套餐，结合了干蒸桑拿、湿蒸桑拿和90分钟全身按摩。",
      ja: "Danama Spaの120分間のサウナ＆ボディリカバリーコースは、ドライサウナ、スチームサウナ、90分間のボディマッサージを組み合わせたプログラムです。",
      ru: "120-минутный комплекс сочетает сухую сауну, паровую баню и 90-минутный массаж всего тела.",
    },
    priceOptions: [{ id: 281, code: "120min", price: 1000000, durationMinutes: 120 }],
  },
  {
    id: 17,
    key: "combo gội đầu kèm thư giãn toàn thân",
    groupKey: "massage",
    categoryBucket: "combo",
    slug: "combo-goi-dau-kem-thu-gian-toan-than",
    imageUrl: "/images/danama/danama_head_spa.jpg",
    names: {
      vi: "Combo gội đầu kèm thư giãn toàn thân",
      en: "Head Spa & Full Body Relaxation Combo",
      ko: "헤드 스파 및 전신 릴렉싱 콤보",
      zh: "头部护理与全身放松套餐",
      ja: "ヘッドスパ＆全身リラクゼーションコース",
      ru: "Комплекс ухода за волосами и расслабления всего тела",
    },
    descriptions: {
      vi: "Combo gội đầu kèm thư giãn toàn thân tại Danama Spa kết hợp làm sạch tóc, chăm sóc da đầu và massage thư giãn bằng tinh dầu.",
      en: "Combines herbal hair cleansing, nourishing scalp care, and relaxing full-body essential oil massage.",
      ko: "모발 세정, 두피 케어, 아로마 오일을 활용한 릴랙싱 마사지를 결합한 프로그램입니다.",
      zh: "结合了头发清洁、头皮护理以及精油舒缓按摩，让您享受舒适惬意的休息时光。",
      ja: "髪の洗浄、頭皮ケア、アロマオイルを使用したリラックスマッサージを組み合わせたプログラムです。",
      ru: "Сочетает очищение волос, уход за кожей головы и расслабляющий массаж с эфирными маслами.",
    },
    priceOptions: [
      { id: 282, code: "60min", price: 550000, durationMinutes: 60 },
      { id: 284, code: "90min", price: 800000, durationMinutes: 90 },
      { id: 285, code: "120min", price: 1100000, durationMinutes: 120 },
    ],
  },
  {
    id: 18,
    key: "combo chăm sóc cơ thể toàn diện",
    groupKey: "massage",
    categoryBucket: "combo",
    slug: "combo-cham-soc-co-the-toan-dien",
    imageUrl: "/images/danama/danama_booking_sanctuary.jpg",
    names: {
      vi: "Combo chăm sóc cơ thể toàn diện",
      en: "Full Body Care Combo",
      ko: "토탈 바디 케어 콤보",
      zh: "全身护理套餐",
      ja: "全身トータルケアコース",
      ru: "Комплексный уход за всем телом",
    },
    descriptions: {
      vi: "Trải nghiệm 180 phút trọn gói bao gồm xông hơi, tẩy tế bào chết, massage trị liệu chuyên sâu và chăm sóc da mặt.",
      en: "Complete 180-minute sanctuary reset including sauna, body polish, signature full-body massage, and facial care.",
    },
    priceOptions: [{ id: 283, code: "180min", price: 1750000, durationMinutes: 180 }],
  },
];

export function getServicesByLang(lang: LangCode): ServiceItem[] {
  return SERVICE_CATALOG.map((item) => ({
    id: item.id,
    key: item.key,
    groupKey: item.groupKey,
    imageUrl: item.imageUrl,
    detailLink: buildPublicHref(lang, item.slug),
    name: item.names[lang] ?? item.names.en,
    description:
      item.descriptions[lang] ??
      (lang === "vi" ? item.descriptions.vi : item.descriptions.en) ??
      "",
    priceOptions: item.priceOptions,
  }));
}

export function getServiceMenuByLang(lang: LangCode): ServiceMenuEntry[] {
  const seen = new Set<string>();
  return SERVICE_CATALOG.filter((s) => {
    if (seen.has(s.slug)) return false;
    seen.add(s.slug);
    return true;
  })
    .slice(0, 14)
    .map((s) => ({
      title: s.names[lang] ?? s.names.en,
      slug: s.slug,
      href: buildPublicHref(lang, s.slug),
    }));
}

export function getServiceSubmenuNav(lang: LangCode): NavItem[] {
  return getServiceMenuByLang(lang).map((entry) => ({
    label: entry.title,
    href: entry.href,
  }));
}

export function getServiceCategoryBucket(service: Pick<ServiceItem, "groupKey" | "key">): string {
  const combined = `${service.groupKey || ""} ${service.key || ""}`.toLowerCase();
  if (/combo|package/.test(combined)) return "combo";
  if (/foot|chan/.test(combined)) return "foot";
  if (/head|scalp|goi-dau|hair/.test(combined)) return "head";
  if (/face|facial|da-mat|skin|sunburn/.test(combined)) return "face";
  if (/child|baby|pregnan|mother|tre-em|ba-bau|prenatal/.test(combined)) return "family";
  return "massage";
}

export function findServiceBySlug(slug: string, lang: LangCode): ServiceItem | undefined {
  const clean = slug.trim().toLowerCase();
  const aliases: Record<string, string> = {
    "aroma-massage": "massage-aroma",
    "massage-4-tay": "four-hand-massage",
    "4-hands-massage": "four-hand-massage",
    "massage-thai-tai-da-nang": "thai-massage",
    "massage-shiatsu-nhat-ban": "shiatsu-massage",
    "facial-care": "intensive-facial-care",
    "nourishing-shampoo": "goi-dau-duong-sinh",
    "pregnancy-massage": "massage-cho-ba-bau",
    "childrens-massage": "massage-cho-tre-em",
    "neck-shoulder-massage": "neck-and-shoulder-massage",
    "tri-lieu-toan-than-kieu-panda": "tri-lieu-toan-than-kieu-danama",
    "massage-body-panda-spa": "tri-lieu-toan-than-kieu-danama",
  };
  const resolvedSlug = aliases[clean] ?? clean;
  const seed = SERVICE_CATALOG.find(
    (s) => s.slug === resolvedSlug || s.key.toLowerCase() === resolvedSlug
  );
  if (!seed) return undefined;
  return {
    id: seed.id,
    key: seed.key,
    groupKey: seed.groupKey,
    imageUrl: seed.imageUrl,
    detailLink: buildPublicHref(lang, seed.slug),
    name: seed.names[lang] ?? seed.names.en,
    description:
      seed.descriptions[lang] ??
      (lang === "vi" ? seed.descriptions.vi : seed.descriptions.en) ??
      "",
    priceOptions: seed.priceOptions,
  };
}
