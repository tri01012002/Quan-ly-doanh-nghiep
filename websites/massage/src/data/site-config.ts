import publicConfigJson from "@/data/generated/public-config.json";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { BranchInfo, LangCode, NavItem, TopBarConfig } from "@/types/spa";

export const SITE_URL = "https://massage.danama.com.vn";
export const SITE_NAME = "DANAMA Massage & Wellness";
export const SITE_MAP_PLACE_NAME = "DANAMA Massage & Wellness";
export const SITE_MAP_PLUS_CODE = "26WF+43 Hòa Cường, Đà Nẵng";
export const SITE_COMPANY_NAME = "Công ty TNHH Thẩm Mỹ Viện Quốc Tế Danama – Nha khoa Quốc tế Danama";
export const SITE_BUSINESS_ID = "0402349295";
export const SITE_SLOGAN = "DANAMA - CÙNG PHÁT TRIỂN, CÙNG KIẾN TẠO GIÁ TRỊ.";
export const SITE_ZALO_URL = "https://zalo.me/0935668313";
export const SITE_EMAIL = "thammyviennhakhoaquoctedanama@gmail.com";
/** Free car: the management's rule of 31/12/2026, the only place it is written. Translations: phrasebook.json, under the English text. */
export const PICKUP_RULE_VI =
  "Đưa đón miễn phí trong bán kính 5km cho liệu trình từ 90 phút: 1 khách miễn phí 1 chiều, từ 2 khách miễn phí 2 chiều. Vui lòng đặt xe trước ít nhất 1 tiếng.";
export const PICKUP_RULE_EN =
  "Free transfer within 5 km for treatments of 90+ minutes: one way for 1 guest, both ways for 2 or more guests. Please book the car at least 1 hour ahead.";
export const SITE_PHONE_DISPLAY = "0935 668 313";
export const SITE_PHONE_TEL = "tel:0935668313";
export const SITE_ADDRESS_VI = "274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng";
export const SITE_ADDRESS_EN = "274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang";
export const SITE_MAP_URL =
  "https://www.google.com/maps/place/DANAMA+Massage+%26+Wellness/@16.0452797,108.2199092,17z";
export const SITE_MAP_EMBED_URL =
  "https://maps.google.com/maps?q=DANAMA+Massage+%26+Wellness,+274+Duong+2+Thang+9,+Hoa+Cuong,+Da+Nang&ll=16.0452797,108.2199092&z=17&ie=UTF8&iwloc=B&output=embed";
export const SITE_LOGO_URL = "/images/brand/logo-danama.png";
export const SITE_LOGO_LIGHT_URL = "/images/brand/logo-danama-light.png";
export const SITE_FAVICON_URL = "/images/brand/logo-icon.png";

export const PUBLIC_CONFIG_RAW: Record<string, string> = {
  ...(publicConfigJson.data as Record<string, string>),
  site_logo_url: SITE_LOGO_URL,
};

export const TOPBAR_BY_LANG: Record<LangCode, TopBarConfig> = {
  vi: {
    address: SITE_ADDRESS_VI,
    hours: "7:30 - 19:30",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
  en: {
    address: SITE_ADDRESS_EN,
    hours: "7:30 AM - 7:30 PM",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
  ko: {
    address: SITE_ADDRESS_EN,
    hours: "7:30 AM - 7:30 PM",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
  zh: {
    address: SITE_ADDRESS_EN,
    hours: "7:30 AM - 7:30 PM",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
  ja: {
    address: SITE_ADDRESS_EN,
    hours: "7:30 AM - 7:30 PM",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
  ru: {
    address: SITE_ADDRESS_EN,
    hours: "7:30 AM - 7:30 PM",
    phonePrimary: SITE_PHONE_DISPLAY,
    phoneSecondary: "",
  },
};

export const BOOKING_BUTTON_LABELS: Record<
  LangCode,
  { desktop: string; mobile: string }
> = {
  vi: { desktop: "ĐẶT LỊCH", mobile: "ĐẶT LỊCH" },
  en: { desktop: "Booking", mobile: "BOOKING" },
  ko: { desktop: "예약하기", mobile: "예약" },
  zh: { desktop: "立即预约", mobile: "预约" },
  ja: { desktop: "今すぐ予約", mobile: "予約" },
  ru: { desktop: "Забронировать", mobile: "Запись" },
};

const NAV_LABELS: Record<
  LangCode,
  {
    home: string;
    about: string;
    services: string;
    price: string;
    news: string;
    contact: string;
  }
> = {
  vi: {
    home: "Trang chủ",
    about: "Giới Thiệu",
    services: "Dịch Vụ",
    price: "Bảng Giá",
    news: "Tin Tức",
    contact: "Liên Hệ",
  },
  en: {
    home: "Home",
    about: "About",
    services: "Services",
    price: "Price list",
    news: "News",
    contact: "Contact",
  },
  ko: {
    home: "홈",
    about: "소개",
    services: "서비스",
    price: "가격표",
    news: "소식",
    contact: "연락처",
  },
  zh: {
    home: "首页",
    about: "关于我们",
    services: "服务",
    price: "价目表",
    news: "最新消息",
    contact: "联系我们",
  },
  ja: {
    home: "ホーム",
    about: "私たちについて",
    services: "サービス",
    price: "料金表",
    news: "お知らせ",
    contact: "お問い合わせ",
  },
  ru: {
    home: "Главная",
    about: "О нас",
    services: "Услуги",
    price: "Прайс",
    news: "Новости",
    contact: "Контакты",
  },
};

export function getDesktopNavLinks(lang: LangCode, serviceSubmenu: NavItem[]): NavItem[] {
  const labels = NAV_LABELS[lang] ?? NAV_LABELS.en;
  return [
    { label: labels.home, href: buildPublicHref(lang, "") },
    { label: labels.about, href: buildPublicHref(lang, "gioi-thieu") },
    {
      label: labels.services,
      href: buildPublicHref(lang, "dich-vu"),
      children: serviceSubmenu,
    },
    { label: labels.price, href: buildPublicHref(lang, "price-list") },
    { label: labels.news, href: buildPublicHref(lang, "tin-tuc") },
    { label: labels.contact, href: buildPublicHref(lang, "contact") },
  ];
}

export function getMobileNavLinks(lang: LangCode): NavItem[] {
  const labels = NAV_LABELS[lang] ?? NAV_LABELS.en;
  return [
    { label: labels.about, href: buildPublicHref(lang, "gioi-thieu") },
    { label: labels.news, href: buildPublicHref(lang, "tin-tuc") },
    { label: labels.services, href: buildPublicHref(lang, "dich-vu") },
  ];
}

export function getBranches(lang: LangCode): BranchInfo[] {
  return [
    {
      id: 1,
      code: "274",
      branchLabel: viEn(
        lang,
        "ĐỊA CHỈ DUY NHẤT · ĐÀ NẴNG",
        "OUR DA NANG LOCATION"
      ),
      title: SITE_MAP_PLACE_NAME,
      streetLabel: lang === "vi" ? "274 Đường 2 Tháng 9" : "274 2 Thang 9 Street",
      address:
        lang === "vi"
          ? "274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng, Việt Nam"
          : "274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang 50000, Vietnam",
      hours: viEn(lang, "7:30 – 19:30 hằng ngày", "7:30 AM – 7:30 PM daily"),
      hotline: SITE_PHONE_DISPLAY,
      telHref: SITE_PHONE_TEL,
      ratingText: "",
      reviewCountText: "",
      reviewUrl: SITE_MAP_URL,
      mapUrl: SITE_MAP_URL,
      mapEmbedUrl: SITE_MAP_EMBED_URL,
      image: "/images/danama/real-space-mat-tien.jpg",
      note: viEn(
        lang,
        "Không gian trị liệu riêng tư có rèm che · gửi hành lý & phòng tắm miễn phí",
        "Cozy private treatment rooms · complimentary luggage storage & showers"
      ),
    },
  ];
}

export interface ContactChannelItem {
  key: "zalo" | "phone" | "whatsapp" | "line" | "messenger" | "wechat" | "kakao" | "email";
  label: string;
  subtitle: string;
  href: string;
  /** The account's QR code: only the code, square, on white. */
  qr?: string;
}

/** Accounts still marked "(Demo)" are not shown to visitors: put in the real name and link and they appear. */
const isReal = (item: { label?: string; name?: string }) => !`${item.label ?? ""}${item.name ?? ""}`.includes("(Demo)");

/** The app most visitors of a language already have comes first. */
const FIRST_APP: Partial<Record<LangCode, ContactChannelItem["key"]>> = { ko: "kakao", ja: "line", zh: "wechat" };

export function getContactChannels(lang: LangCode): ContactChannelItem[] {
  const message = viEn(lang, "Nhắn tin", "Message us");
  const phone = SITE_PHONE_DISPLAY.replace(/ /g, "\u00a0"); // the number never breaks over two lines
  const channels: ContactChannelItem[] = [
    {
      key: "zalo",
      label: `Zalo ${phone}`,
      subtitle: message,
      href: SITE_ZALO_URL,
      qr: "/images/brand/qr-zalo.png",
    },
    {
      key: "phone",
      label: `${viEn(lang, "Gọi", "Call")} ${phone}`,
      subtitle: "7:30 – 19:30",
      href: SITE_PHONE_TEL,
    },
    {
      key: "whatsapp",
      label: `WhatsApp ${phone}`,
      subtitle: message,
      href: "https://wa.me/84935668313",
      qr: "/images/brand/qr-whatsapp.png",
    },
    {
      // The link inside the QR code of Danama's own LINE account. A new code means a new link and a new picture.
      key: "line",
      label: "LINE",
      subtitle: message,
      href: "https://line.me/ti/p/HNWmq-bPJk",
      qr: "/images/brand/qr-line.png",
    },
    {
      // WeChat has no link that opens an account: visitors scan the code (ChannelLink), the link opens the scanner.
      key: "wechat",
      label: "WeChat",
      subtitle: "Danama Beauty-Dental-Massage",
      href: "weixin://dl/scan",
      qr: "/images/brand/qr-wechat.png",
    },
    {
      key: "kakao",
      label: "KakaoTalk (Demo)",
      subtitle: message,
      href: "#demo-kakao",
    },
    {
      key: "messenger",
      label: "Messenger (Demo)",
      subtitle: message,
      href: "#demo-messenger",
    },
    {
      key: "email",
      label: "Email",
      subtitle: SITE_EMAIL,
      href: `mailto:${SITE_EMAIL}`,
    },
  ];
  const first = FIRST_APP[lang];
  return channels.filter(isReal).sort((a, b) => Number(b.key === first) - Number(a.key === first));
}

export const SOCIAL_LINKS = [
  {
    name: "Instagram (Demo)",
    href: "#demo-instagram",
    iconUrl: "/images/brand/social-instagram.svg",
  },
  {
    name: "Facebook (Demo)",
    href: "#demo-facebook",
    iconUrl: "/images/brand/social-facebook.svg",
  },
  {
    name: "TikTok (Demo)",
    href: "#demo-tiktok",
    iconUrl: "/images/brand/social-tiktok.svg",
  },
  {
    name: "Pinterest (Demo)",
    href: "#demo-pinterest",
    iconUrl: "/images/brand/social-pinterest.svg",
  },
  {
    name: "YouTube (Demo)",
    href: "#demo-youtube",
    iconUrl: "/images/brand/social-youtube.svg",
  },
  {
    name: "X (Demo)",
    href: "#demo-x",
    iconUrl: "/images/brand/social-x.svg",
  },
].filter(isReal);

export const MAP_QR_CARD = {
  label: "Google Maps",
  imageUrl: "/images/brand/qr-maps.png",
  href: SITE_MAP_URL,
};
