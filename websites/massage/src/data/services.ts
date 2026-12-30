import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, NavItem, PriceOption, ServiceItem, ServiceMenuEntry } from "@/types/spa";

export type ServiceCategoryBucket = "duong-sinh" | "body" | "water" | "vip";

export interface ServiceSeed {
  id: number;
  key: string;
  groupKey: ServiceCategoryBucket;
  categoryBucket: ServiceCategoryBucket;
  slug: string;
  imageUrl: string;
  names: Record<LangCode, string>;
  descriptions: Partial<Record<LangCode, string>>;
  priceOptions: PriceOption[];
}

export const SERVICE_CATALOG: ServiceSeed[] = [
  // I. NHÓM DƯỠNG SINH CHUYÊN SÂU
  {
    id: 101,
    key: "massage-dau",
    groupKey: "duong-sinh",
    categoryBucket: "duong-sinh",
    slug: "massage-dau",
    imageUrl: "/images/danama/danama_head_care.jpg",
    names: {
      vi: "Massage Đầu",
      en: "Deep Head & Scalp Wellness",
      ko: "두피·헤드 딥 웰니스 마사지",
      zh: "深度头部养生按摩",
      ja: "ディープヘッド養生マッサージ",
      ru: "Оздоровительный массаж головы",
    },
    descriptions: {
      vi: "Day ấn huyệt đạo vùng đầu, thái dương và gáy kết hợp thảo mộc ấm giúp thả lỏng thần kinh và cải thiện giấc ngủ.",
      en: "Acupressure across the scalp, temples, and nape with warm herbal aromas to calm mental fatigue and support deeper rest.",
    },
    priceOptions: [{ id: 1011, code: "90min", price: 600000, durationMinutes: 90 }],
  },
  {
    id: 102,
    key: "massage-vai",
    groupKey: "duong-sinh",
    categoryBucket: "duong-sinh",
    slug: "massage-vai",
    imageUrl: "/images/danama/danama_aroma_massage.jpg",
    names: {
      vi: "Massage Vai",
      en: "Deep Neck & Shoulder Wellness",
      ko: "목·어깨 집중 웰니스 마사지",
      zh: "肩颈深度养生按摩",
      ja: "首・肩ディープ養生マッサージ",
      ru: "Оздоровительный массаж плеч и шеи",
    },
    descriptions: {
      vi: "Chuyên sâu giải phóng căng cứng vùng cổ, vai, gáy và lưng trên với tinh dầu thảo mộc ấm — lý tưởng cho người làm việc văn phòng và sau chuyến bay.",
      en: "Focused deep-pressure release along the neck, shoulders, and upper back with warm herbal oils for desk and travel tension.",
    },
    priceOptions: [{ id: 1021, code: "90min", price: 600000, durationMinutes: 90 }],
  },
  {
    id: 103,
    key: "massage-lung-than",
    groupKey: "duong-sinh",
    categoryBucket: "duong-sinh",
    slug: "massage-lung-than",
    imageUrl: "/images/danama/danama_hot_stone.jpg",
    names: {
      vi: "Massage Lưng (Thận)",
      en: "Back & Lower Spine Wellness",
      ko: "등·허리 신장 경락 웰니스 마사지",
      zh: "背部腰肾深度养生按摩",
      ja: "背中・腰の養生マッサージ",
      ru: "Оздоровительный массаж спины и поясницы",
    },
    descriptions: {
      vi: "Liệu trình dưỡng sinh chuyên sâu dọc sống lưng và vùng thắt lưng kết hợp nhiệt ấm thảo dược giúp giãn cơ sâu và phục hồi thể lực.",
      en: "Warming Eastern meridian care along the spine and lower back to ease stiffness and restore deep physical comfort.",
    },
    priceOptions: [{ id: 1031, code: "90min", price: 600000, durationMinutes: 90 }],
  },
  {
    id: 104,
    key: "massage-bung-ty-vi",
    groupKey: "duong-sinh",
    categoryBucket: "duong-sinh",
    slug: "massage-bung-ty-vi",
    imageUrl: "/images/danama/danama_duong_sinh_bung.jpg",
    names: {
      vi: "Massage Bụng (Tỳ Vị)",
      en: "Abdominal Meridian Wellness",
      ko: "복부 비위 웰니스 마사지",
      zh: "腹部脾胃养生按摩",
      ja: "腹部・脾胃の養生マッサージ",
      ru: "Оздоровительный массаж живота",
    },
    descriptions: {
      vi: "Kỹ thuật dưỡng sinh vùng bụng nhẹ nhàng kết hợp đèn hồng ngoại ấm và tinh dầu thiên nhiên giúp thư giãn vùng bụng và hỗ trợ lưu thông.",
      en: "Gentle Eastern abdominal wellness combined with warm infrared light and herbal oil for soothing inner comfort and balance.",
    },
    priceOptions: [{ id: 1041, code: "90min", price: 600000, durationMinutes: 90 }],
  },
  {
    id: 105,
    key: "massage-gan-duong-sinh",
    groupKey: "duong-sinh",
    categoryBucket: "duong-sinh",
    slug: "massage-gan-duong-sinh",
    imageUrl: "/images/danama/danama_duong_sinh_gan.jpg",
    names: {
      vi: "Massage Gan (Dưỡng Sinh)",
      en: "Eastern Herbal Wellness Care",
      ko: "동양 허브 간 경락 웰니스 마사지",
      zh: "东方草本养肝舒缓按摩",
      ja: "東洋ハーブ養生ボディケア",
      ru: "Восточный травяной оздоровительный массаж",
    },
    descriptions: {
      vi: "Liệu trình dưỡng sinh phương Đông kết hợp thảo mộc tươi (sả, gừng, tinh dầu thiên nhiên) và day ấn kinh lạc giúp cơ thể thư thái, nhẹ nhõm từ gốc.",
      en: "Restorative Eastern meridian ritual pairing fresh lemongrass, ginger, and pure botanical oils to help your body unwind from within.",
    },
    priceOptions: [{ id: 1051, code: "90min", price: 600000, durationMinutes: 90 }],
  },

  // II. NHÓM MASSAGE THƯ GIÃN BODY
  {
    id: 201,
    key: "massage-body",
    groupKey: "body",
    categoryBucket: "body",
    slug: "massage-body",
    imageUrl: "/images/danama/danama_bamboo_massage.jpg",
    names: {
      vi: "Massage Body",
      en: "Relaxing Full Body Massage",
      ko: "릴랙싱 전신 바디 마사지",
      zh: "全身舒缓按摩",
      ja: "リラクゼーション全身ボディマッサージ",
      ru: "Расслабляющий массаж всего тела",
    },
    descriptions: {
      vi: "Massage thư giãn toàn thân với tinh dầu thiên nhiên tại phòng riêng ấm cúng — chọn linh hoạt gói Body 1 (60 phút), Body 2 (90 phút) hoặc Body 3 (120 phút).",
      en: "Soothing full-body aromatic massage in Danama's warm private rooms — available in Body 1 (60 min), Body 2 (90 min), or Body 3 (120 min).",
    },
    priceOptions: [
      { id: 2011, code: "Body 1 · 60'", price: 600000, durationMinutes: 60 },
      { id: 2012, code: "Body 2 · 90'", price: 700000, durationMinutes: 90 },
      { id: 2013, code: "Body 3 · 120'", price: 800000, durationMinutes: 120 },
    ],
  },
  {
    id: 202,
    key: "massage-thai",
    groupKey: "body",
    categoryBucket: "body",
    slug: "massage-thai",
    imageUrl: "/images/danama/danama_thai_shiatsu.jpg",
    names: {
      vi: "Massage Thái",
      en: "Traditional Thai Massage",
      ko: "전통 타이 마사지",
      zh: "传统泰式按摩",
      ja: "伝統タイ古式マッサージ",
      ru: "Традиционный тайский массаж",
    },
    descriptions: {
      vi: "Kỹ thuật bấm huyệt kết hợp kéo giãn cơ khớp kiểu Thái không dùng dầu giúp tăng độ dẻo dai — chọn Thái 1 (60 phút), Thái 2 (90 phút) hoặc Thái 3 (120 phút).",
      en: "Authentic oil-free Thai acupressure and assisted stretching to open stiff joints and boost flexibility — Thai 1 (60 min), Thai 2 (90 min), or Thai 3 (120 min).",
    },
    priceOptions: [
      { id: 2021, code: "Thái 1 · 60'", price: 750000, durationMinutes: 60 },
      { id: 2022, code: "Thái 2 · 90'", price: 900000, durationMinutes: 90 },
      { id: 2023, code: "Thái 3 · 120'", price: 1050000, durationMinutes: 120 },
    ],
  },

  // III. NHÓM MASSAGE THƯ GIÃN BẰNG NƯỚC
  {
    id: 301,
    key: "goi-dau-duong-sinh",
    groupKey: "water",
    categoryBucket: "water",
    slug: "goi-dau-duong-sinh",
    imageUrl: "/images/danama/danama_head_spa.jpg",
    names: {
      vi: "Gội Đầu Dưỡng Sinh Thư Giãn",
      en: "Herbal Head Spa & Relaxation",
      ko: "허브 헤드스파 & 릴랙싱 샴푸",
      zh: "草本养生舒缓洗头",
      ja: "ハーバルヘッドスパ＆リラクゼーション",
      ru: "Травяной хед-спа и расслабляющее мытьё головы",
    },
    descriptions: {
      vi: "Gội đầu thảo mộc tự nhiên nấu từ sả, bồ kết, vỏ bưởi kết hợp massage da đầu, cổ vai gáy — chọn Gói 1 (45 phút), Gói 2 (70 phút) hoặc Gói 3 (120 phút).",
      en: "Nourishing botanical hair wash with lemongrass and warm water therapy paired with scalp, neck, and shoulder massage — 45, 70, or 120 minutes.",
    },
    priceOptions: [
      { id: 3011, code: "Gội đầu 1 · 45'", price: 190000, durationMinutes: 45 },
      { id: 3012, code: "Gội đầu 2 · 70'", price: 290000, durationMinutes: 70 },
      { id: 3013, code: "Gội đầu 3 · 120'", price: 390000, durationMinutes: 120 },
    ],
  },
  {
    id: 302,
    key: "thu-gian-chan",
    groupKey: "water",
    categoryBucket: "water",
    slug: "thu-gian-chan",
    imageUrl: "/images/danama/danama_foot_soak.jpg",
    names: {
      vi: "Thư Giãn Chân",
      en: "Herbal Foot Soak & Reflexology",
      ko: "허브 족욕 & 발 반사 마사지",
      zh: "草本泡脚与足部放松",
      ja: "ハーブ足湯＆フットリフレクソロジー",
      ru: "Травяная ванночка и массаж стоп",
    },
    descriptions: {
      vi: "Ngâm chân nước ấm thảo dược gừng sả kết hợp bấm huyệt lòng bàn chân và bắp chân giúp giảm tê mỏi nhanh — chọn Gói 1 (45 phút) hoặc Gói 2 (60 phút).",
      en: "Warm ginger-lemongrass herbal foot soak followed by soothing foot and calf reflexology — Foot 1 (45 min) or Foot 2 (60 min).",
    },
    priceOptions: [
      { id: 3021, code: "Chân 1 · 45'", price: 250000, durationMinutes: 45 },
      { id: 3022, code: "Chân 2 · 60'", price: 350000, durationMinutes: 60 },
    ],
  },

  // IV. NHÓM DANAMA VIP MASSAGE
  {
    id: 401,
    key: "danama-vip-massage",
    groupKey: "vip",
    categoryBucket: "vip",
    slug: "danama-vip-massage",
    imageUrl: "/images/danama/danama_vip_massage.jpg",
    names: {
      vi: "Gói Danama VIP Massage",
      en: "Danama VIP Massage Package",
      ko: "다나마 VIP 마사지 패키지",
      zh: "Danama VIP 尊享按摩套餐",
      ja: "ダナマ VIP マッサージパッケージ",
      ru: "Пакет Danama VIP Массаж",
    },
    descriptions: {
      vi: "Liệu trình 120 phút tiêu chuẩn VIP kết hợp ngâm chân thảo mộc, massage body chuyên sâu và thư giãn cổ vai gáy trong không gian yên tĩnh.",
      en: "Signature 120-minute VIP session combining herbal foot soak, full-body deep relaxation massage, and neck-shoulder relief.",
    },
    priceOptions: [{ id: 4011, code: "VIP · 120'", price: 800000, durationMinutes: 120 }],
  },
  {
    id: 402,
    key: "danama-intermediate",
    groupKey: "vip",
    categoryBucket: "vip",
    slug: "danama-intermediate",
    imageUrl: "/images/danama/danama_facial_care.jpg",
    names: {
      vi: "Gói Danama Intermediate",
      en: "Danama Intermediate Package",
      ko: "다나마 인터미디어트 스페셜 패키지",
      zh: "Danama 进阶臻享套餐",
      ja: "ダナマ インターミディエイト・パッケージ",
      ru: "Пакет Danama Intermediate",
    },
    descriptions: {
      vi: "Gói nâng cao 120 phút kết hợp dưỡng sinh chuyên sâu thảo mộc tươi (gừng, sả, tinh dầu thiên nhiên) và chăm sóc toàn thân phục hồi năng lượng.",
      en: "Elevated 120-minute wellness package combining specialized herbal meridian care, fresh ginger-lemongrass oils, and full-body restoration.",
    },
    priceOptions: [{ id: 4021, code: "Intermediate · 120'", price: 1300000, durationMinutes: 120 }],
  },
  {
    id: 403,
    key: "danama-premium",
    groupKey: "vip",
    categoryBucket: "vip",
    slug: "danama-premium",
    imageUrl: "/images/danama/danama_vip_premium.jpg",
    names: {
      vi: "Gói Danama Premium",
      en: "Danama Premium Package",
      ko: "다나마 프리미엄 풀케어 패키지",
      zh: "Danama 尊贵全能套餐",
      ja: "ダナマ プレミアム・パッケージ",
      ru: "Пакет Danama Premium",
    },
    descriptions: {
      vi: "Trải nghiệm trọn gói 150 phút cao cấp nhất tại phòng VIP view Đường 2 Tháng 9 — kết hợp dưỡng sinh chuyên sâu, massage toàn thân, gội đầu thảo mộc và tráng miệng nhẹ.",
      en: "Our 150-minute complete wellness ritual in a private VIP suite overlooking 2 Thang 9 Street — deep body therapy, herbal head spa, and warm refreshments.",
    },
    priceOptions: [{ id: 4031, code: "Premium · 150'", price: 1500000, durationMinutes: 150 }],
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
  return SERVICE_CATALOG.map((s) => ({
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

export function getServiceCategoryBucket(
  service: Pick<ServiceItem, "groupKey" | "key">
): ServiceCategoryBucket {
  const g = (service.groupKey || "").toLowerCase();
  if (g === "duong-sinh" || g === "body" || g === "water" || g === "vip") {
    return g;
  }
  const combined = `${g} ${service.key || ""}`.toLowerCase();
  if (/vip|intermediate|premium|combo/.test(combined)) return "vip";
  if (/goi-dau|chan|foot|water|head/.test(combined)) return "water";
  if (/body|thai/.test(combined)) return "body";
  return "duong-sinh";
}

export function getCategoryLabel(bucket: string, lang: LangCode): string {
  switch (bucket) {
    case "duong-sinh":
      return viEn(lang, "Dưỡng sinh chuyên sâu", "Deep Wellness");
    case "body":
      return viEn(lang, "Massage thư giãn Body", "Body & Thai Massage");
    case "water":
      return viEn(lang, "Thư giãn bằng nước", "Head Spa & Foot");
    case "vip":
      return viEn(lang, "Danama VIP Massage", "Danama VIP Packages");
    default:
      return viEn(lang, "Dịch vụ Danama Spa", "Danama Spa");
  }
}

export function findServiceBySlug(slug: string, lang: LangCode): ServiceItem | undefined {
  const clean = slug.trim().toLowerCase();
  const aliases: Record<string, string> = {
    // Backward-compatible legacy URL aliases
    "massage-aroma": "massage-body",
    "aroma-massage": "massage-body",
    "bamboo-massage": "massage-lung-than",
    "hot-stone-massage": "massage-lung-than",
    "thai-massage": "massage-thai",
    "massage-thai-tai-da-nang": "massage-thai",
    "shiatsu-massage": "massage-body",
    "massage-shiatsu-nhat-ban": "massage-body",
    "foot-massage": "thu-gian-chan",
    "neck-and-shoulder-massage": "massage-vai",
    "neck-shoulder-massage": "massage-vai",
    "nourishing-shampoo": "goi-dau-duong-sinh",
    "intensive-facial-care": "massage-dau",
    "facial-care": "massage-dau",
    "cham-soc-da-mat-nhay-cam": "massage-dau",
    "cham-soc-phuc-hoi-da-chay-nang": "massage-dau",
    "four-hand-massage": "danama-intermediate",
    "massage-4-tay": "danama-intermediate",
    "4-hands-massage": "danama-intermediate",
    "tri-lieu-toan-than-kieu-danama": "danama-vip-massage",
    "combo-cham-soc-co-the-toan-dien": "danama-premium",
    "combo-goi-dau-kem-thu-gian-toan-than": "danama-vip-massage",
    "combo-xong-hoi-va-thu-gian-toan-than": "danama-intermediate",
    "massage-cho-ba-bau": "massage-body",
    "pregnancy-massage": "massage-body",
    "massage-cho-tre-em": "massage-body",
    "childrens-massage": "massage-body",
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
