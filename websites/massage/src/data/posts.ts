import type { LangCode, PostCategory, PostItem } from "@/types/spa";

export const POST_CATEGORIES: PostCategory[] = [
  { id: 4, name: "Aroma Massage", slug: "aroma-massage" },
  { id: 8, name: "Bamboo Massage", slug: "bamboo-massage" },
  { id: 15, name: "Body massage", slug: "body-massage" },
  { id: 9, name: "Facial Deep Care", slug: "facial-deep-care" },
  { id: 3, name: "Foot Massage", slug: "foot-massage" },
  { id: 18, name: "Four Hands Massage", slug: "four-hands-massage" },
  { id: 10, name: "Head Spa", slug: "head-spa" },
  { id: 16, name: "Herbal Hair Wash", slug: "herbal-hair-wash" },
  { id: 14, name: "Neck and shoulder massage", slug: "neck-and-shoulder-massage" },
  { id: 5, name: "Shiatsu Massage", slug: "shiatsu-massage" },
  { id: 13, name: "SPA IN DA NANG", slug: "spa-in-da-nang" },
  { id: 7, name: "Thai Massage", slug: "thai-massage" },
];

export interface ReadingTrack {
  icon: "people" | "leaf" | "moon" | "calendar";
  titleVi: string;
  titleEn: string;
  descVi: string;
  descEn: string;
  query: string;
  accent: string;
}

export const READING_TRACKS: ReadingTrack[] = [
  {
    icon: "people",
    titleVi: "Lần đầu đi massage ở Việt Nam",
    titleEn: "First-Time Spa Guide in Vietnam",
    descVi: "Những điều nên biết trước khi đến spa, chuẩn bị gì và chọn lực massage.",
    descEn: "Everything to know before your first Da Nang spa visit — etiquette, pressure, and tips.",
    query: "massage",
    accent: "var(--dn-clay-500)",
  },
  {
    icon: "leaf",
    titleVi: "Chọn đúng liệu trình",
    titleEn: "Choose the Right Treatment",
    descVi: "So sánh massage tinh dầu, tre nóng, Thái, Shiatsu để chọn loại hợp cơ thể bạn.",
    descEn: "Compare Aroma, Warm Bamboo, Thai, and Shiatsu to match your recovery goals.",
    query: "body",
    accent: "var(--dn-cocoa-950)",
  },
  {
    icon: "moon",
    titleVi: "Sau chuyến bay & đi biển",
    titleEn: "After Flights & Beach Days",
    descVi: "Phục hồi da cháy nắng Mỹ Khê, giãn cổ vai gáy và giảm mỏi chân nhanh.",
    descEn: "Soothe My Khe sunburn, release flight stiffness, and recharge tired legs.",
    query: "da",
    accent: "var(--dn-sand)",
  },
  {
    icon: "calendar",
    titleVi: "Đặt lịch & chi phí",
    titleEn: "Booking, Pickup & Pricing",
    descVi: "Giá niêm yết đã gồm tip, quy định xe đưa đón 5km và giữ hành lý miễn phí.",
    descEn: "Transparent tip-inclusive pricing, 5 km free pickup policy, and luggage storage.",
    query: "da-nang",
    accent: "var(--dn-cocoa-800)",
  },
];

interface PostSeed {
  id: number;
  publishedAt: string;
  categorySlug: string;
  thumbnailUrl: string;
  vi: { title: string; slug: string; excerpt: string };
  en: { title: string; slug: string; excerpt: string };
}

const POST_SEEDS: PostSeed[] = [
  {
    id: 323,
    publishedAt: "2026-11-20T14:53:10.566Z",
    categorySlug: "facial-deep-care",
    thumbnailUrl: "/images/danama/danama_facial_care.jpg",
    vi: {
      title: "TOP 10 spa chăm sóc da mặt Đà Nẵng thư giãn, uy tín nhất",
      slug: "spa-cham-soc-da-mat-da-nang",
      excerpt:
        "Khám phá Top 10 spa chăm sóc da mặt Đà Nẵng dành cho du khách, liệu trình làm sạch, cấp ẩm, chăm sóc da chuyên sâu và không gian thư giãn cùng Danama Spa.",
    },
    en: {
      title: "TOP 10 Facial Skin Care Spa Da Nang – Trusted & Relaxing",
      slug: "facial-skin-care-spa-da-nang",
      excerpt:
        "Discover the top 10 facial skin care spa Da Nang options for tourists. Enjoy deep cleansing, hydration, advanced facial treatments, and relaxation with Danama Spa.",
    },
  },
  {
    id: 322,
    publishedAt: "2026-11-20T14:42:43.658Z",
    categorySlug: "spa-in-da-nang",
    thumbnailUrl: "/images/danama/danama_hero_lobby.jpg",
    vi: {
      title: "Trải nghiệm massage thư giãn tại 274 Đường 2 Tháng 9, Đà Nẵng",
      slug: "massage-duong-2-thang-9-da-nang",
      excerpt:
        "Khám phá không gian massage trị liệu yên tĩnh tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng — phòng riêng tư, liệu trình đa dạng và giá niêm yết minh bạch cùng Danama Spa.",
    },
    en: {
      title: "Relaxing Massage & Spa Sanctuary at 274 2 Thang 9 Street, Da Nang",
      slug: "massage-duong-2-thang-9-da-nang",
      excerpt:
        "Discover a serene massage sanctuary at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang — private suites, tailored body therapies, and transparent tip-inclusive pricing at Danama Spa.",
    },
  },
  {
    id: 321,
    publishedAt: "2026-11-20T12:42:42.265Z",
    categorySlug: "spa-in-da-nang",
    thumbnailUrl: "/images/danama/danama_arch_lounge.jpg",
    vi: {
      title: "TOP 10 địa chỉ massage nữ Đà Nẵng thư giãn, riêng tư, giá tốt",
      slug: "massage-nu-da-nang",
      excerpt:
        "Khám phá địa chỉ massage nữ Đà Nẵng dành cho du khách tại 274 Đường 2 Tháng 9, Phường Hòa Cường — không gian riêng tư, dịch vụ thư giãn và giá minh bạch cùng Danama Spa.",
    },
    en: {
      title: "Top 10 Best Massage Spas for Women in Da Nang – Private & Affordable",
      slug: "women-massage-da-nang",
      excerpt:
        "Discover private, relaxing massage care for women in Da Nang at 274 2 Thang 9 Street, Hoa Cuong Ward — tailored treatments and transparent prices at Danama Spa.",
    },
  },
  {
    id: 320,
    publishedAt: "2026-11-16T13:50:18.286Z",
    categorySlug: "body-massage",
    thumbnailUrl: "/images/danama/danama_aroma_massage.jpg",
    vi: {
      title: "Massage toàn thân có tác dụng gì? 6 lợi ích đối với cơ thể và tinh thần",
      slug: "massage-toan-than-co-tac-dung-gi",
      excerpt:
        "Tìm hiểu massage toàn thân có tác dụng gì, 6 lợi ích đối với cơ thể, các vùng được chăm sóc, quy trình thực hiện và dịch vụ tại Danama Spa.",
    },
    en: {
      title: "Benefits of Full Body Massage: 6 Physical and Mental Benefits",
      slug: "benefits-of-full-body-massage",
      excerpt:
        "Discover the benefits of full body massage, including 6 key advantages, areas treated, massage procedures, and services at Danama Spa.",
    },
  },
  {
    id: 319,
    publishedAt: "2026-11-16T13:10:05.737Z",
    categorySlug: "aroma-massage",
    thumbnailUrl: "/images/danama/danama_herbal_oils.jpg",
    vi: {
      title: "Massage thư giãn là gì? Cách chăm sóc cơ thể sau ngày dài mệt mỏi",
      slug: "massage-thu-gian-la-gi",
      excerpt:
        "Tìm hiểu massage thư giãn là gì, những lợi ích đối với cơ thể, các phương pháp phổ biến và cách lựa chọn liệu trình phù hợp tại Danama Spa Đà Nẵng.",
    },
    en: {
      title: "What Is Relaxation Massage? How to Relax After a Long Day",
      slug: "what-is-relaxation-massage",
      excerpt:
        "Discover what is relaxation massage, its benefits, popular techniques, and how to choose the right treatment at Danama Spa Da Nang.",
    },
  },
  {
    id: 318,
    publishedAt: "2026-11-15T16:37:22.490Z",
    categorySlug: "body-massage",
    thumbnailUrl: "/images/danama/danama_couple_arches.jpg",
    vi: {
      title: "Massage trị liệu là gì? Phương pháp, tác dụng và đối tượng phù hợp",
      slug: "massage-tri-lieu-la-gi",
      excerpt:
        "Tìm hiểu massage trị liệu là gì, các phương pháp phổ biến, tác dụng đối với cơ thể, đối tượng phù hợp và những lưu ý khi trải nghiệm tại Danama Spa.",
    },
    en: {
      title: "What Is Therapeutic Massage? Methods, Benefits & Who It's For",
      slug: "what-is-therapeutic-massage",
      excerpt:
        "Discover what is therapeutic massage, common techniques, potential benefits, who it's suitable for, and important tips before visiting Danama Spa.",
    },
  },
  {
    id: 317,
    publishedAt: "2026-11-15T16:16:36.046Z",
    categorySlug: "body-massage",
    thumbnailUrl: "/images/danama/danama_hot_stone.jpg",
    vi: {
      title: "Massage đá nóng là gì? Tác dụng và quy trình thực hiện",
      slug: "massage-da-nong-la-gi",
      excerpt:
        "Tìm hiểu massage đá nóng là gì, tác dụng thư giãn, cách thực hiện, quy trình và giá các liệu trình kết hợp đá nóng tại Danama Spa Đà Nẵng.",
    },
    en: {
      title: "What Is Hot Stone Massage? Benefits and Procedure",
      slug: "what-is-hot-stone-massage",
      excerpt:
        "Discover what hot stone massage is, its relaxation benefits, how it works, the treatment process, and pricing at Danama Spa Da Nang.",
    },
  },
  {
    id: 316,
    publishedAt: "2026-11-15T12:23:10.897Z",
    categorySlug: "shiatsu-massage",
    thumbnailUrl: "/images/danama/danama_botanical_window.jpg",
    vi: {
      title: "Massage Shiatsu là gì? Khám phá nghệ thuật massage Nhật Bản",
      slug: "massage-shiatsu-la-gi",
      excerpt:
        "Massage Shiatsu là gì? Tìm hiểu nguồn gốc, nguyên lý, kỹ thuật ấn huyệt, lợi ích thư giãn và sự khác biệt của massage Shiatsu cùng Danama Spa Đà Nẵng.",
    },
    en: {
      title: "What Is Shiatsu Massage? Explore the Art of Japanese Massage",
      slug: "what-is-shiatsu-massage",
      excerpt:
        "What is Shiatsu massage? Discover its origins, principles, acupressure techniques, relaxation benefits, and unique features with Danama Spa Da Nang.",
    },
  },
  {
    id: 315,
    publishedAt: "2026-11-14T09:35:25.738Z",
    categorySlug: "foot-massage",
    thumbnailUrl: "/images/danama/danama_hero_foot_soak.jpg",
    vi: {
      title: "Massage chân là gì? Quy trình thực hiện và lợi ích đối với cơ thể",
      slug: "massage-chan-la-gi",
      excerpt:
        "Massage chân là gì? Khám phá lợi ích, kỹ thuật xoa bóp, quy trình thực hiện và những lưu ý khi trải nghiệm massage chân tại Danama Spa Đà Nẵng.",
    },
    en: {
      title: "What Is Foot Massage? Techniques, Benefits & Procedure",
      slug: "what-is-foot-massage",
      excerpt:
        "What is foot massage? Discover common techniques, treatment steps, relaxation benefits, and important safety tips at Danama Spa Da Nang.",
    },
  },
  {
    id: 309,
    publishedAt: "2026-10-31T07:26:15.697Z",
    categorySlug: "bamboo-massage",
    thumbnailUrl: "/images/danama/danama_bamboo_massage.jpg",
    vi: {
      title: "TOP 15 Địa Chỉ Massage Tre Đà Nẵng Thư Giãn, Giá Tốt",
      slug: "massage-tre-da-nang",
      excerpt:
        "Khám phá 15 địa chỉ massage tre Đà Nẵng giúp thư giãn, thả lỏng cơ thể. Tham khảo dịch vụ và chọn nơi chăm sóc phù hợp cùng Danama Spa.",
    },
    en: {
      title: "TOP 15 Bamboo Massage Da Nang Spas for Relaxation & Value",
      slug: "bamboo-massage-da-nang",
      excerpt:
        "Discover 15 bamboo massage Da Nang spas to relax and unwind. Explore services and find the right place for your wellness break with Danama Spa.",
    },
  },
  {
    id: 302,
    publishedAt: "2026-10-17T08:12:54.543Z",
    categorySlug: "thai-massage",
    thumbnailUrl: "/images/danama/danama_thai_shiatsu.jpg",
    vi: {
      title: "TOP 11+ Địa Chỉ Massage Thái Đà Nẵng Thư Giãn, Chất Lượng",
      slug: "massage-thai-da-nang",
      excerpt:
        "Khám phá TOP 11+ địa chỉ massage Thái Đà Nẵng thư giãn, chất lượng với liệu trình chuyên nghiệp, không gian thoải mái và dịch vụ đáng trải nghiệm.",
    },
    en: {
      title: "TOP 11+ Best Thai Massage Da Nang Places for Relaxation and Quality",
      slug: "thai-massage-da-nang",
      excerpt:
        "Discover the TOP 11+ places for Thai massage Da Nang, featuring professional treatments, relaxing spaces, and quality services.",
    },
  },
  {
    id: 299,
    publishedAt: "2026-09-28T03:39:43.008Z",
    categorySlug: "head-spa",
    thumbnailUrl: "/images/danama/danama_head_spa.jpg",
    vi: {
      title: "Gội đầu dưỡng sinh có tác dụng gì? Giải đáp đầy đủ",
      slug: "goi-dau-duong-sinh-tac-dung",
      excerpt:
        "Gội đầu dưỡng sinh có tác dụng gì? Khám phá lợi ích đối với tóc, da đầu, thư giãn tinh thần, giảm căng thẳng và hỗ trợ giấc ngủ.",
    },
    en: {
      title: "What Are the Benefits of Herbal Head Spa? Full Explanation",
      slug: "what-are-the-benefits-of-herbal-head-spa",
      excerpt:
        "What are the benefits of herbal head spa? Discover its effects on hair, scalp health, mental relaxation, stress relief, and sleep improvement.",
    },
  },
  {
    id: 298,
    publishedAt: "2026-09-28T03:02:22.144Z",
    categorySlug: "facial-deep-care",
    thumbnailUrl: "/images/danama/danama_floral_desk.jpg",
    vi: {
      title: "Massage Sau Khi Đi Biển Tại Đà Nẵng - Mẹo Chăm Sóc Da Cháy Nắng",
      slug: "massage-sau-khi-di-bien-da-nang",
      excerpt:
        "Massage thư giãn sau khi đi biển tại Đà Nẵng giúp giảm mỏi chân và làm dịu làn da nhạy cảm. Ghé ngay Danama Spa tại 274 Đường 2 Tháng 9 để phục hồi nhẹ nhàng.",
    },
    en: {
      title: "Massage After a Beach Day in Da Nang - Sunburn Care Tips",
      slug: "massage-after-beach-da-nang",
      excerpt:
        "Massage after a beach day in Da Nang helps relieve tired legs and soothe sensitive skin. Visit Danama Spa at 274 2 Thang 9 Street for gentle recovery.",
    },
  },
  {
    id: 301,
    publishedAt: "2026-10-13T14:34:33.366Z",
    categorySlug: "spa-in-da-nang",
    thumbnailUrl: "/images/danama/danama_booking_sanctuary.jpg",
    vi: {
      title: "Địa Chỉ Massage Đà Nẵng Thư Giãn, Chất Lượng Tại Đường 2 Tháng 9",
      slug: "massage-da-nang",
      excerpt:
        "Khám phá địa chỉ massage Đà Nẵng uy tín, giá tốt tại 274 Đường 2 Tháng 9, Phường Hòa Cường — không gian riêng tư và dịch vụ minh bạch cùng Danama Spa.",
    },
    en: {
      title: "Best Massage Da Nang Spa at 2 Thang 9 Street: Trusted & Transparent",
      slug: "massage-da-nang",
      excerpt:
        "Looking for a trusted massage spa in Da Nang? Visit Danama Spa at 274 2 Thang 9 Street, Hoa Cuong Ward for relaxing treatments and transparent prices.",
    },
  },
];

function buildArticleContent(post: PostSeed, isVi: boolean): string {
  const tr = isVi ? post.vi : post.en;
  if (isVi) {
    return `
      <p><em>${tr.excerpt}</em></p>
      <figure><img src="${post.thumbnailUrl}" alt="${tr.title}" /><figcaption>${tr.title} — Danama Spa Đà Nẵng</figcaption></figure>
      <h2>1. Vì sao nên chọn trải nghiệm spa chuẩn tại Đà Nẵng?</h2>
      <p>Sau những giờ di chuyển, dạo bờ sông Hàn hay khám phá Bà Nà Hills và phố cổ Hội An, cơ thể thường tích tụ mệt mỏi ở vùng cổ vai gáy, lưng dưới và bàn chân. Một liệu trình trị liệu bài bản kéo dài 60–120 phút giúp thả lỏng sâu từng nhóm cơ, cải thiện tuần hoàn máu và mang lại giấc ngủ trọn vẹn.</p>
      <h2>2. Quy trình chăm sóc chuẩn 5 bước tại Danama Spa</h2>
      <ul>
        <li><strong>Bước 1 – Đón tiếp & tư vấn thể trạng:</strong> Thưởng thức trà thảo mộc ấm, chọn lực massage (nhẹ, vừa, mạnh) và vùng cần tập trung hoặc cần tránh.</li>
        <li><strong>Bước 2 – Ngâm chân thảo mộc ấm:</strong> Làm ấm lòng bàn chân với gừng, sả và thảo dược tự nhiên núi Trà My.</li>
        <li><strong>Bước 3 – Trị liệu chuyên sâu:</strong> Kỹ thuật viên giàu kinh nghiệm kết hợp tinh dầu chưng cất tự nhiên, đá bazan nóng hoặc ống tre hấp 40–45°C tùy liệu trình.</li>
        <li><strong>Bước 4 – Thư giãn cổ vai gáy & kéo giãn:</strong> Giải tỏa căng cứng vùng đầu, cổ và các khớp xương.</li>
        <li><strong>Bước 5 – Nghỉ ngơi & thưởng thức đồ uống nhẹ:</strong> Thưởng thức trà gừng ấm cùng bánh nhẹ trong không gian yên tĩnh.</li>
      </ul>
      <h2>3. Thông tin địa chỉ Danama Spa Đà Nẵng</h2>
      <p>Tại <strong>274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng</strong>, Danama Spa áp dụng bảng giá minh bạch đã bao gồm tiền tip, mở cửa hằng ngày từ <strong>7:30 đến 19:30</strong>, hỗ trợ giữ hành lý, phòng tắm miễn phí và đưa đón trong bán kính 5km cho liệu trình từ 90 phút.</p>
    `;
  }

  return `
    <p><em>${tr.excerpt}</em></p>
    <figure><img src="${post.thumbnailUrl}" alt="${tr.title}" /><figcaption>${tr.title} — Danama Spa Da Nang</figcaption></figure>
    <h2>1. Why Wellness Recovery Matters During Your Da Nang Trip</h2>
    <p>After flights, strolling along the Han Riverfront, or exploring Marble Mountains and Hoi An, tension naturally gathers in your neck, shoulders, lower back, and legs. A 60-to-120-minute guided therapy session releases deep muscle knots, restores circulation, and helps you sleep soundly.</p>
    <h2>2. Danama Spa's 5-Step Sanctuary Ritual</h2>
    <ul>
      <li><strong>Step 1 – Welcome Tea & Consultation:</strong> Share your preferred pressure (gentle, medium, or firm) and focus areas with your therapist.</li>
      <li><strong>Step 2 – Warm Herbal Foot Soak:</strong> Unwind with a fragrant Tra My highland herbal foot bath.</li>
      <li><strong>Step 3 – Focused Therapy:</strong> Tailored strokes using steam-distilled essential oils, volcanic hot stones, heated bamboo, or Dermalogica skincare.</li>
      <li><strong>Step 4 – Gentle Stretching & Crown Release:</strong> Eases shoulder stiffness and clears mental fatigue.</li>
      <li><strong>Step 5 – Post-Session Refreshment:</strong> Enjoy warm herbal tea and light snacks in our quiet lounge.</li>
    </ul>
    <h2>3. Visiting Danama Spa in Da Nang</h2>
    <p>Located at <strong>274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang</strong>, Danama Spa offers one transparent price menu with tips already included. We are open daily from <strong>7:30 AM to 7:30 PM</strong>, with complimentary showers, luggage storage, and free 5 km pickup for 90+ minute treatments.</p>
  `;
}

export function getPostsByLang(lang: LangCode): PostItem[] {
  const isVi = lang === "vi";
  return POST_SEEDS.map((seed) => {
    const tr = isVi ? seed.vi : seed.en;
    return {
      id: seed.id,
      status: "PUBLISHED",
      publishedAt: seed.publishedAt,
      createdAt: seed.publishedAt,
      updatedAt: seed.publishedAt,
      categorySlug: seed.categorySlug,
      translation: {
        id: seed.id * 10 + (isVi ? 1 : 2),
        languageId: isVi ? 1 : 2,
        title: tr.title,
        slug: tr.slug,
        excerpt: tr.excerpt,
        content: buildArticleContent(seed, isVi),
        thumbnailUrl: seed.thumbnailUrl,
        seoTitle: tr.title,
        seoDescription: tr.excerpt,
      },
    };
  });
}

export function findPostBySlug(slug: string, lang: LangCode): PostItem | undefined {
  const clean = slug.trim().toLowerCase();
  const isVi = lang === "vi";
  const matched = POST_SEEDS.find(
    (s) => s.vi.slug === clean || s.en.slug === clean
  );
  if (!matched) return undefined;
  const tr = isVi ? matched.vi : matched.en;
  return {
    id: matched.id,
    status: "PUBLISHED",
    publishedAt: matched.publishedAt,
    createdAt: matched.publishedAt,
    updatedAt: matched.publishedAt,
    categorySlug: matched.categorySlug,
    translation: {
      id: matched.id * 10 + (isVi ? 1 : 2),
      languageId: isVi ? 1 : 2,
      title: tr.title,
      slug: tr.slug,
      excerpt: tr.excerpt,
      content: buildArticleContent(matched, isVi),
      thumbnailUrl: matched.thumbnailUrl,
      seoTitle: tr.title,
      seoDescription: tr.excerpt,
    },
  };
}
