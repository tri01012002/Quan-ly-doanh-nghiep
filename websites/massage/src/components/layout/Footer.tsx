import React from "react";
import Link from "next/link";
import { ChannelLink } from "@/components/ui/ChannelLink";
import {
  MAP_QR_CARD,
  SITE_BUSINESS_ID,
  SITE_EMAIL,
  SITE_COMPANY_NAME,
  SITE_SLOGAN,
  SITE_ZALO_URL,
  SITE_ADDRESS_VI,
  SITE_ADDRESS_EN,
  SITE_LOGO_LIGHT_URL,
  SITE_MAP_URL,
  SITE_PHONE_DISPLAY,
  SITE_PHONE_TEL,
  SOCIAL_LINKS,
  TOPBAR_BY_LANG,
  getContactChannels,
} from "@/data/site-config";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function Footer({ lang }: { lang: LangCode }) {
  const topBar = TOPBAR_BY_LANG[lang] ?? TOPBAR_BY_LANG.en;
  const isVi = lang === "vi";
  const qrChannels = getContactChannels(lang).filter((ch) => ch.qr);

  const policyLinks = [
    {
      label: viEn(lang, "Chính Sách Thanh Toán", "Payment Policy"),
      href: buildPublicHref(lang, isVi ? "chinh-sach-thanh-toan" : "payment-policy"),
    },
    {
      label: viEn(lang, "Chính Sách Hủy Và Đổi Dịch Vụ", "Cancellation & Rescheduling"),
      href: buildPublicHref(
        lang,
        isVi ? "chinh-sach-huy-va-oi-dich-vu" : "cancellation-rescheduling"
      ),
    },
    {
      label: viEn(lang, "Chính Sách Bảo Mật Thông Tin", "Privacy Policy"),
      href: buildPublicHref(
        lang,
        isVi ? "chinh-sach-bao-mat-thong-tin" : "privacy-policy"
      ),
    },
    {
      label: viEn(lang, "Chính Sách Đặt Dịch Vụ & Giao Nhận", "Terms of Service"),
      href: buildPublicHref(
        lang,
        isVi ? "chinh-sach-dat-dich-vu-va-van-chuyen" : "terms-of-service"
      ),
    },
  ];

  return (
    <footer className="relative overflow-hidden border-t border-[var(--dn-clay-200)]/20 bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]">
      <div className="dn-harmony-bar h-[3px] w-full" aria-hidden="true" />
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(215,194,192,0.14),transparent_42%),radial-gradient(circle_at_bottom_right,rgba(151,107,104,0.16),transparent_38%)]" />

      <div className="relative mx-auto max-w-7xl px-6 pb-10 pt-14 lg:px-10">
        <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-12">
          {/* Column 1: Brand & Address */}
          <div className="space-y-5 lg:col-span-4">
            <Link href={buildPublicHref(lang, "")} className="inline-flex items-center gap-3">
              <img
                src={SITE_LOGO_LIGHT_URL}
                alt="Danama Spa"
                width={185}
                height={52}
                className="h-12 w-auto object-contain"
              />
            </Link>
            <p className="text-sm font-semibold text-[color:var(--dn-clay-200)]">{SITE_SLOGAN}</p>
            <p className="text-sm text-[color:var(--dn-linen)]/80">
              {viEn(lang, "Giờ mở cửa:", "Working hours:")} {topBar.hours}
            </p>
            <div className="space-y-3 text-sm text-[color:var(--dn-ivory)]/85">
              <div className="space-y-1">
                <p className="font-semibold text-[color:var(--dn-clay-200)]">{SITE_COMPANY_NAME}</p>
                <p className="text-[color:var(--dn-linen)]/75">
                  {viEn(lang, "Mã số doanh nghiệp:", "Business Reg. No.:")} {SITE_BUSINESS_ID}
                </p>
                <p className="text-[color:var(--dn-linen)]/75">
                  <a href={SITE_MAP_URL} target="_blank" rel="noopener noreferrer" className="transition hover:text-[color:var(--dn-clay-200)]">
                    {isVi ? SITE_ADDRESS_VI : SITE_ADDRESS_EN}
                  </a>
                </p>
              </div>
            </div>
            <div className="space-y-1.5 text-sm text-[color:var(--dn-linen)]/80">
              <p>
                <a href={`mailto:${SITE_EMAIL}`} className="break-all transition hover:text-[color:var(--dn-clay-200)]">
                  {SITE_EMAIL}
                </a>
              </p>
              <p>
                <a href={SITE_PHONE_TEL} className="transition hover:text-[color:var(--dn-clay-200)]">
                  Hotline
                </a>
                {" / "}
                <a
                  href={SITE_ZALO_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="transition hover:text-[color:var(--dn-clay-200)]"
                >
                  Zalo
                </a>
                {": "}
                <a href={SITE_PHONE_TEL} className="font-medium text-[color:var(--dn-ivory)] transition hover:text-[color:var(--dn-clay-200)]">
                  {SITE_PHONE_DISPLAY}
                </a>
              </p>
            </div>
          </div>

          {/* Column 2: Policies & Badges */}
          <div className="space-y-5 lg:col-span-3">
            <h3 className="font-[family-name:var(--f-disp)] text-2xl font-semibold text-[color:var(--dn-ivory)]">
              {viEn(lang, "Thông tin chính sách", "Policies")}
            </h3>
            <ul className="space-y-2.5 text-sm text-[color:var(--dn-linen)]/80">
              {policyLinks.map((item) => (
                <li key={item.href}>
                  <Link href={item.href} className="transition hover:text-[color:var(--dn-clay-200)]">
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          {/* Column 3: Socials & QR Connect */}
          <div className="space-y-5 lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h3 className="font-[family-name:var(--f-disp)] text-2xl font-semibold text-[color:var(--dn-ivory)]">
                {viEn(lang, "Kết nối với chúng tôi", "Connect with Us")}
              </h3>
              <a
                href={SITE_MAP_URL}
                target="_blank"
                rel="noopener noreferrer nofollow"
                className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-clay-200)]/30 bg-[var(--dn-clay-200)]/12 px-3.5 py-1.5 text-xs font-semibold text-[color:var(--dn-ivory)] transition hover:border-[var(--dn-clay-200)] hover:bg-[var(--dn-clay-200)] hover:text-[color:var(--dn-cocoa-950)]"
              >
                {viEn(lang, "Chỉ đường Google Maps", "Find us in Da Nang")} ↗
              </a>
            </div>

            {SOCIAL_LINKS.length > 0 && (
            <div className="flex flex-wrap items-center gap-3">
              {SOCIAL_LINKS.map((s) => {
                const isExternal = s.href.startsWith("http");
                return (
                  <a
                    key={s.name}
                    href={s.href}
                    target={isExternal ? "_blank" : undefined}
                    rel={isExternal ? "noopener noreferrer nofollow" : undefined}
                    aria-label={s.name}
                    title={s.name}
                    className="flex h-10 w-10 items-center justify-center rounded-full border border-[var(--dn-clay-200)]/22 bg-[var(--dn-cocoa-900)]/60 p-2 transition hover:-translate-y-0.5 hover:border-[var(--dn-clay-200)] hover:bg-[var(--dn-cocoa-800)]"
                  >
                    <img src={s.iconUrl} alt={s.name} className="h-5 w-5 object-contain" loading="lazy" />
                  </a>
                );
              })}
            </div>
            )}

            <div className="flex flex-wrap gap-3 pt-1 [&>:not(dialog)]:w-28">
              {qrChannels.map((ch) => (
                <ChannelLink
                  key={ch.key}
                  channel={ch}
                  lang={lang}
                  className="group flex flex-col items-center rounded-2xl border border-[var(--dn-clay-200)]/18 bg-[var(--dn-cocoa-900)]/45 p-2.5 text-center transition hover:border-[var(--dn-clay-200)]/65"
                >
                  <img
                    src={ch.qr}
                    alt=""
                    width={96}
                    height={96}
                    className="aspect-square w-full max-w-[92px] rounded-lg bg-white object-contain"
                    loading="lazy"
                  />
                  <span className="mt-2 line-clamp-2 text-[11px] leading-tight text-[color:var(--dn-linen)]/75 group-hover:text-[color:var(--dn-ivory)]">
                    {ch.label.split(" ")[0]}
                  </span>
                </ChannelLink>
              ))}
              {[MAP_QR_CARD].map((qr) => (
                  <a
                    key={qr.label}
                    href={qr.href}
                    target="_blank"
                    rel="noopener noreferrer nofollow"
                    className="group flex flex-col items-center rounded-2xl border border-[var(--dn-clay-200)]/18 bg-[var(--dn-cocoa-900)]/45 p-2.5 text-center transition hover:border-[var(--dn-clay-200)]/65"
                  >
                    <img
                      src={qr.imageUrl}
                      alt={qr.label}
                      width={96}
                      height={96}
                      className="aspect-square w-full max-w-[92px] rounded-lg bg-[var(--dn-ivory)] object-contain p-1"
                      loading="lazy"
                    />
                    <span className="mt-2 line-clamp-2 text-[11px] leading-tight text-[color:var(--dn-linen)]/75 group-hover:text-[color:var(--dn-ivory)]">
                      {qr.label}
                    </span>
                  </a>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-12 flex flex-col items-center justify-between gap-4 border-t border-[var(--dn-clay-200)]/15 pt-6 text-xs text-[color:var(--dn-linen)]/60 sm:flex-row">
          <p suppressHydrationWarning>© {new Date().getFullYear()} Danama Spa &amp; Massage Da Nang. All rights reserved.</p>
          <div className="flex flex-wrap items-center gap-5">
            <Link
              href={buildPublicHref(lang, isVi ? "chinh-sach-bao-mat-thong-tin" : "privacy-policy")}
              className="transition hover:text-[color:var(--dn-ivory)]"
            >
              {viEn(lang, "Quyền riêng tư", "Privacy")}
            </Link>
            <a href="/sitemap.xml" className="transition hover:text-[color:var(--dn-ivory)]">
              Sitemap
            </a>
            <a href="/robots.txt" className="transition hover:text-[color:var(--dn-ivory)]">
              Robots.txt
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
