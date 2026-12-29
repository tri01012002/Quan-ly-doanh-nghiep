export type LangCode = "vi" | "en" | "ko" | "zh" | "ja" | "ru";

export interface PriceOption {
  id: number;
  code: string;
  price: number;
  durationMinutes: number;
}

export interface ServiceItem {
  id: number;
  key: string;
  groupKey: "massage" | "facial" | "hair" | string;
  imageUrl: string;
  detailLink: string;
  name: string;
  description: string;
  priceOptions: PriceOption[];
}

export interface ServiceMenuEntry {
  title: string;
  slug: string;
  href: string;
}

export interface NavItem {
  label: string;
  href: string;
  children?: NavItem[];
}

export interface TopBarConfig {
  address: string;
  hours: string;
  phonePrimary: string;
  phoneSecondary: string;
}

export interface BranchInfo {
  id: number;
  code: "274";
  branchLabel: string;
  title: string;
  streetLabel: string;
  address: string;
  hours: string;
  hotline: string;
  telHref: string;
  ratingText: string;
  reviewCountText: string;
  reviewUrl: string;
  mapUrl: string;
  mapEmbedUrl: string;
  image: string;
  note?: string;
}

export interface HeroSlide {
  imageUrl: string;
  desktopImageUrl?: string;
  mobileImageUrl?: string;
  kicker?: string;
  heading: string;
  subheading: string;
  primaryCta?: string;
  primaryLink?: string;
  secondaryCta?: string;
  secondaryLink?: string;
}

export interface PostTranslation {
  id: number;
  languageId: number;
  title: string;
  slug: string;
  excerpt: string;
  content: string | null;
  thumbnailUrl: string;
  seoTitle?: string | null;
  seoDescription?: string | null;
}

export interface PostItem {
  id: number;
  status: string;
  publishedAt: string;
  createdAt: string;
  updatedAt: string;
  categorySlug?: string;
  translation: PostTranslation;
}

export interface PostCategory {
  id: number;
  name: string;
  slug: string;
}

export interface CmsPageRecord {
  slug: string;
  altSlugs?: string[];
  kind: "service" | "policy" | "combo";
  serviceId?: number;
  title: Record<"vi" | "en", string>;
  seoDescription: Record<"vi" | "en", string>;
  thumbnailUrl?: string;
  contentHtml: Record<"vi" | "en", string>;
}

export interface BookingServiceRow {
  id: string;
  serviceCategoryKey?: string;
  serviceId?: number;
  serviceKey?: string;
  serviceLabel: string;
  optionId?: number;
  duration?: string;
  guests: number;
}

/** Prices and durations of the CRM's price list, by option id. Options it does not have are not here. */
export type LivePrices = Record<string, { price: number; durationMinutes: number }>;

export interface Availability {
  /** true: these times are free in the CRM. false: half hours the spa is open, to ask for. */
  live: boolean;
  times: string[];
  open: Array<[string, string]>;
}

export interface BookingResult {
  bookingCode: string;
  receivedAt: string;
  /** true: the time is held. false: a request, the front desk calls back. */
  booked: boolean;
}

/** Sent with every form: consent, what tells bots apart, and where the visitor came from. */
export interface FormExtras {
  consent: boolean;
  website?: string;
  elapsedSeconds: number;
  page?: string;
  utmSource?: string;
  utmCampaign?: string;
}

export interface BookingPayload extends FormExtras {
  fullName: string;
  phone: string;
  email?: string;
  branchId?: number;
  whatsappId?: string;
  lineId?: string;
  wechatId?: string;
  note?: string;
  langCode: LangCode;
  scheduledAt: string;
  paymentMethod: "cash";
  items: Array<{
    serviceId: number;
    priceOptionId?: number;
    qty: number;
    guests: number;
    duration?: string;
  }>;
}

export interface ConsultationPayload extends FormExtras {
  fullName: string;
  phone: string;
  contactMethod: "call" | "zalo" | "whatsapp" | "kakao" | "line" | "wechat";
  branch: "274" | "unspecified";
  note?: string;
  langCode: LangCode;
}
