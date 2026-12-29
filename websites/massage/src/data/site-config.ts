import publicConfigJson from "@/data/generated/public-config.json";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { BranchInfo, LangCode, NavItem, TopBarConfig } from "@/types/spa";

export const SITE_URL = "https://danamaspa.vn";
export const SITE_NAME = "Danama Spa Da Nang";
export const SITE_COMPANY_NAME = "Công ty TNHH Thẩm Mỹ Viện Quốc Tế Danama – Nha khoa Quốc tế Danama";
export const SITE_SLOGAN = "DANAMA - CÙNG PHÁT TRIỂN, CÙNG KIẾN TẠO GIÁ TRỊ.";
export const SITE_ZALO_URL = "https://zalo.me/0935668313";
export const SITE_EMAIL = "thammyviennhakhoaquoctedanama@gmail.com";
export const SITE_PHONE_DISPLAY = "0935 668 313";
export const SITE_PHONE_TEL = "tel:0935668313";
export const SITE_ADDRESS_VI = "274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng";
export const SITE_ADDRESS_EN = "274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang";
export const SITE_MAP_URL =
  "https://maps.google.com/?q=274+Duong+2+Thang+9,+Hoa+Cuong,+Da+Nang";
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
  ko: { desktop: "Booking", mobile: "BOOKING" },
  zh: { desktop: "立即預約", mobile: "BOOKING" },
  ja: { desktop: "今すぐ予約", mobile: "BOOKING" },
  ru: { desktop: "Забронировать", mobile: "BOOKING" },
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
    home: "首頁",
    about: "關於我們",
    services: "服務",
    price: "價目表",
    news: "最新消息",
    contact: "聯絡我們",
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
      branchLabel: viEn(lang, "DANAMA SPA ĐÀ NẴNG", "DANAMA SPA DA NANG"),
      title: lang === "vi" ? "Danama Spa & Massage Đà Nẵng" : "Danama Spa & Massage",
      streetLabel: lang === "vi" ? "Đường 2 Tháng 9" : "2 Thang 9 Street",
      address:
        lang === "vi"
          ? "274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng, Việt Nam"
          : "274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang, Vietnam",
      hours: lang === "vi" ? "7:30 – 19:30 hằng ngày" : "7:30 AM - 7:30 PM daily",
      hotline: SITE_PHONE_DISPLAY,
      telHref: SITE_PHONE_TEL,
      ratingText: lang === "vi" ? "4,9" : "4.9",
      reviewCountText: lang === "vi" ? "Đánh giá Google" : "Google reviews",
      reviewUrl: SITE_MAP_URL,
      mapUrl: SITE_MAP_URL,
      mapEmbedUrl:
        "https://maps.google.com/maps?q=274+Duong+2+Thang+9,+Hoa+Cuong,+Da+Nang&t=&z=16&ie=UTF8&iwloc=&output=embed",
      image: "/images/danama/danama_hero_lobby.jpg",
      note: viEn(
        lang,
        "Phòng riêng đơn, đôi & gia đình 2–5 giường · gửi hành lý & phòng tắm miễn phí",
        "Private single, couple & family suites (2–5 beds) · complimentary luggage storage & showers"
      ),
    },
  ];
}

export interface ContactChannelItem {
  key: "zalo" | "phone" | "whatsapp" | "line" | "messenger" | "wechat" | "kakao";
  label: string;
  subtitle: string;
  href: string;
}

export function getContactChannels(lang: LangCode): ContactChannelItem[] {
  return [
    {
      key: "zalo",
      label: `Zalo ${SITE_PHONE_DISPLAY}`,
      subtitle: SITE_PHONE_DISPLAY,
      href: SITE_ZALO_URL,
    },
    {
      key: "phone",
      label: lang === "vi" ? `Gọi ${SITE_PHONE_DISPLAY}` : `Call ${SITE_PHONE_DISPLAY}`,
      subtitle: SITE_PHONE_DISPLAY,
      href: SITE_PHONE_TEL,
    },
    {
      key: "whatsapp",
      label: "WhatsApp (Demo)",
      subtitle: "Demo Account",
      href: "#demo-whatsapp",
    },
    {
      key: "line",
      label: "Line (Demo)",
      subtitle: "Demo Account",
      href: "#demo-line",
    },
    {
      key: "messenger",
      label: "Messenger (Demo)",
      subtitle: "Demo Account",
      href: "#demo-messenger",
    },
    {
      key: "wechat",
      label: "WeChat (Demo)",
      subtitle: lang === "vi" ? "Tài khoản Demo" : "Demo Account",
      href: buildPublicHref(lang, "contact") + "#qr-codes",
    },
    {
      key: "kakao",
      label: "KakaoTalk (Demo)",
      subtitle: "ID: demo",
      href: "#demo-kakao",
    },
  ];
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
];

export const FOOTER_QR_CARDS = [
  {
    label: "QR Line (Demo)",
    imageUrl: "/images/brand/qr-line.svg",
    href: "#demo-line",
  },
  {
    label: "QR Google Map: 274 Đường 2 Tháng 9",
    imageUrl: "/images/brand/qr-maps.svg",
    href: SITE_MAP_URL,
  },
  {
    label: "QR WeChat (Demo)",
    imageUrl: "/images/brand/qr-wechat.svg",
    href: "#demo-wechat",
  },
];

export const FOOTER_BADGES = {
  bct: "/images/brand/badge-verified.svg",
  dmca: "/images/brand/badge-dmca.svg",
  dmcaHref: "#demo-dmca",
  tripadvisor: "/images/brand/badge-tripadvisor.svg",
};
