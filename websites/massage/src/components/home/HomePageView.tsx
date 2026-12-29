"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { ConsultationForm } from "@/components/booking/ConsultationForm";
import { BranchCarousel } from "@/components/home/BranchCarousel";
import { FaqAccordion } from "@/components/home/FaqAccordion";
import { GallerySection } from "@/components/home/GallerySection";
import { HeroSlider } from "@/components/home/HeroSlider";
import { ServicesRail } from "@/components/home/ServicesRail";
import { Icon } from "@/components/ui/Icon";
import {
  getHomeTickerItems,
  getPrivileges,
  GUEST_REVIEWS,
  HOME_FAQS_EN,
  HOME_FAQS_VI,
  PRESS_ARTICLES,
} from "@/data/home-content";
import { getPostsByLang } from "@/data/posts";
import { getServiceCategoryBucket } from "@/data/services";
import { useServices } from "@/lib/live-prices";
import { getBranches } from "@/data/site-config";
import { formatDateDisplay, formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function HomePageView({ lang }: { lang: LangCode }) {
  const isVi = lang === "vi";
  const services = useServices(lang);
  const combos = services.filter((s) => getServiceCategoryBucket(s) === "combo");
  const branches = getBranches(lang);
  const ticker = getHomeTickerItems(lang);
  const privileges = getPrivileges(lang);
  const posts = getPostsByLang(lang).slice(0, 4);
  const faqs = isVi ? HOME_FAQS_VI : HOME_FAQS_EN;

  const [comboTab, setComboTab] = useState<"all" | "sauna" | "head" | "full">("all");
  const filteredCombos = combos.filter((c) => {
    if (comboTab === "all") return true;
    const k = c.key.toLowerCase();
    if (comboTab === "sauna") return k.includes("xông hơi");
    if (comboTab === "head") return k.includes("gội đầu");
    return k.includes("toàn diện");
  });

  return (
    <div className="pd-home">
      {/* 1. Hero Slider (Desktop + Mobile) */}
      <HeroSlider lang={lang} />

      {/* 2. Continuous Scrolling USP Marquee Strip */}
      <div
        className="dn-marquee bg-[var(--dn-cocoa-950)] py-3.5 text-[color:var(--dn-ivory)] border-y border-[var(--dn-clay-200)]/15 overflow-hidden"
        role="region"
        aria-label={viEn(lang, "Điểm nổi bật tại Danama Spa", "Danama Spa highlights")}
      >
        <div className="dn-marquee-mask">
          <div className="dn-marquee-track text-xs font-medium tracking-wide sm:text-sm">
            {[0, 1].map((dupIdx) => (
              <div
                key={dupIdx}
                className="dn-marquee-group"
                aria-hidden={dupIdx === 1 ? "true" : undefined}
              >
                {[...ticker, ...ticker].map((item, idx) => (
                  <span key={`${dupIdx}-${idx}-${item.text}`} className="inline-flex shrink-0 items-center gap-2.5">
                    <Icon name={item.icon} className="h-4 w-4 shrink-0 text-[color:var(--dn-clay-200)]" />
                    <span className="whitespace-nowrap">{item.text}</span>
                    <span className="ml-[26px] text-[color:var(--dn-clay-200)]/40" aria-hidden="true">
                      ✦
                    </span>
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 3. Intro / Brand Story (#gioi-thieu) */}
      <section id="gioi-thieu" className="sec sec-intro">
        <div className="wrap">
          <div className="grid items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <div className="overflow-hidden rounded-[26px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-2 shadow-sm">
                <img
                  src="/images/danama/danama_hero_lobby.jpg"
                  alt="Danama Spa Da Nang"
                  className="aspect-[4/3] w-full rounded-[20px] object-cover"
                  loading="lazy"
                />
              </div>
            </div>
            <div className="space-y-5 lg:col-span-7">
              <p className="eyebrow">
                {viEn(lang, "Chào mừng đến với Danama Spa", "Welcome to Danama Spa")}
              </p>
              <h1 className="font-[family-name:var(--f-disp)] text-4xl font-bold leading-tight text-[color:var(--dn-cocoa-950)] sm:text-5xl">
                {viEn(
                  lang,
                  "Không gian spa phong cách Á Đông gần biển Mỹ Khê",
                  "An Asian-inspired spa space near My Khe Beach"
                )}
              </h1>
              <p className="text-base leading-relaxed text-[color:var(--dn-umber)]">
                {viEn(
                  lang,
                  "Tọa lạc tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng. Chúng tôi kết hợp kỹ thuật trị liệu phương Đông cổ truyền, thảo dược núi Trà My, tinh dầu thiên nhiên và mỹ phẩm Dermalogica chính hãng — với bảng giá minh bạch đã bao gồm tip.",
                  "Located at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang. We unite Eastern wellness rituals, Tra My highland botanicals, pure essential oils, and authentic Dermalogica skincare — with transparent tip-inclusive pricing."
                )}
              </p>
              <div className="flex flex-wrap gap-3 pt-1">
                <Link className="btn" href={buildPublicHref(lang, "gioi-thieu")}>
                  {viEn(lang, "Tìm hiểu thêm", "Our story")}
                  <Icon name="arrowLong" />
                </Link>
                <Link className="btn btn-line" href={buildPublicHref(lang, "price-list")}>
                  {viEn(lang, "Bảng giá đầy đủ", "Full price list")}
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 4. Featured Treatments Rail (#dich-vu) */}
      <section id="dich-vu" className="sec sec-alt">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Danh mục dịch vụ", "Treatment menu")}</p>
            <h2>
              {viEn(
                lang,
                "Các liệu trình massage và spa tại Danama Spa",
                "Massage and spa treatments at Danama Spa"
              )}
            </h2>
            <p className="sub">
              {viEn(
                lang,
                "Chọn dịch vụ và thời lượng phù hợp với chuyến ghé thăm của bạn.",
                "Choose a treatment and duration that suit your visit."
              )}
            </p>
          </div>
          <ServicesRail services={services} lang={lang} />
        </div>
      </section>

      {/* 5. Guest Privileges (#khac-biet) */}
      <section id="khac-biet" className="sec">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">
              {viEn(lang, "Trải nghiệm tại Danama Spa", "The Danama Spa experience")}
            </p>
            <h2>{viEn(lang, "Đặc Quyền Dành Cho Bạn", "Thoughtful care in every detail")}</h2>
          </div>
          <div className="grid gap-6 md:grid-cols-3">
            {privileges.map((item) => (
              <article
                key={item.title}
                className="overflow-hidden rounded-[22px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
              >
                <div className="aspect-[16/10] w-full overflow-hidden bg-[var(--dn-linen)]">
                  <img
                    src={item.image}
                    alt={item.title}
                    className="h-full w-full object-cover"
                    loading="lazy"
                  />
                </div>
                <div className="p-5">
                  <div className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-full bg-[var(--dn-linen)] text-[color:var(--dn-clay-700)]">
                    <Icon name={item.icon} />
                  </div>
                  <h3 className="font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-cocoa-950)]">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-[color:var(--dn-umber)]">
                    {item.description}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* 6. Spa Packages / Combos (#combo) */}
      <section id="combo" className="sec sec-alt">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Ưu đãi trọn gói", "Spa packages")}</p>
            <h2>
              {viEn(lang, "Combo spa thư giãn tiết kiệm", "Spa packages for a longer reset")}
            </h2>
            <p className="sub">
              {viEn(
                lang,
                "Chọn thời lượng phù hợp, xem giá đang áp dụng trên website.",
                "Choose a duration and see the current price in our website catalogue."
              )}
            </p>
          </div>

          <div
            className="tabs"
            role="tablist"
            aria-label={viEn(lang, "Lọc combo", "Filter packages")}
          >
            {[
              { id: "all" as const, label: viEn(lang, "Tất cả", "All") },
              { id: "sauna" as const, label: viEn(lang, "Xông hơi", "Sauna") },
              { id: "head" as const, label: viEn(lang, "Gội đầu", "Hair wash") },
              { id: "full" as const, label: viEn(lang, "Trọn gói", "Full package") },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={comboTab === t.id}
                onClick={() => setComboTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="grid gap-6 md:grid-cols-3">
            {filteredCombos.map((combo, idx) => {
              const firstOpt = combo.priceOptions[0];
              return (
                <article
                  key={combo.id}
                  className="flex flex-col overflow-hidden rounded-[24px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] shadow-sm"
                >
                  <div className="relative aspect-[16/10] overflow-hidden">
                    <img
                      src={combo.imageUrl}
                      alt={combo.name}
                      className="h-full w-full object-cover"
                      loading="lazy"
                    />
                    <span className="absolute left-3.5 top-3.5 rounded-full bg-[var(--dn-cocoa-950)]/88 px-3 py-1 text-xs font-semibold text-[color:var(--dn-clay-200)]">
                      Combo 0{idx + 1}
                    </span>
                    {firstOpt && (
                      <span className="absolute bottom-3 right-3 rounded-full bg-[var(--dn-clay-700)] px-3.5 py-1 text-xs font-bold text-[color:var(--dn-ivory)] shadow">
                        {viEn(lang, "Từ", "From")} {formatVnd(firstOpt.price, lang)} đ
                      </span>
                    )}
                  </div>
                  <div className="flex flex-1 flex-col p-5">
                    <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[color:var(--dn-clay-600)]">
                      {firstOpt?.durationMinutes} {viEn(lang, "phút", "min")} ·{" "}
                      {viEn(lang, "đã gồm tip", "tip included")}
                    </p>
                    <h3 className="mt-1.5 font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-cocoa-950)]">
                      <Link href={combo.detailLink} className="hover:text-[color:var(--dn-clay-600)]">
                        {combo.name}
                      </Link>
                    </h3>
                    <p className="mt-2 flex-1 text-sm leading-relaxed text-[color:var(--dn-umber)]">
                      {combo.description}
                    </p>
                    <div className="mt-5 flex items-center justify-between gap-3 border-t border-[var(--dn-linen)] pt-4">
                      <BookingTriggerButton
                        className="btn btn-orange"
                        serviceId={combo.id}
                        optionId={firstOpt?.id}
                        serviceName={combo.name}
                        durationMinutes={firstOpt?.durationMinutes}
                      >
                        <Icon name="calendar" />
                        {viEn(lang, "Đặt combo này", "Book this package")}
                      </BookingTriggerButton>
                      <Link className="sc-more" href={combo.detailLink}>
                        {viEn(lang, "Chi tiết", "Details")} <Icon name="arrowLong" />
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* 7. Branches Carousel (#chi-nhanh) */}
      <section id="chi-nhanh" className="sec sec-alt">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Hệ thống Danama Spa", "Our locations")}</p>
            <h2>
              {viEn(
                lang,
                "Địa chỉ Danama Spa Đà Nẵng",
                "Visit Danama Spa in Da Nang"
              )}
            </h2>
          </div>
          <BranchCarousel branches={branches} lang={lang} />
        </div>
      </section>

      {/* 8. Why Choose Danama Spa Dark Band (#vi-sao) */}
      <section id="vi-sao" className="sec sec-dark">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Dành thời gian cho bản thân", "Make time to unwind")}</p>
            <h2>{viEn(lang, "Vì sao nên chọn Danama Spa", "Why visit Danama Spa")}</h2>
            <p className="sub">
              {viEn(
                lang,
                "Thông tin rõ ràng, nhiều liệu trình và vị trí thuận tiện ngay trung tâm Đà Nẵng.",
                "Clear treatment information, a thoughtful menu, and a convenient Da Nang location."
              )}
            </p>
          </div>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: "pin" as const,
                title: viEn(lang, "Vị trí trung tâm", "Central location"),
                desc: viEn(
                  lang,
                  "Tọa lạc tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng.",
                  "Located at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang."
                ),
              },
              {
                icon: "leaf" as const,
                title: viEn(lang, "Nhiều liệu trình", "A varied treatment menu"),
                desc: viEn(
                  lang,
                  "Chọn dịch vụ và thời lượng phù hợp.",
                  "Choose a treatment and duration that suit your visit."
                ),
              },
              {
                icon: "calendar" as const,
                title: viEn(lang, "Đặt lịch linh hoạt", "Flexible booking"),
                desc: viEn(
                  lang,
                  "Gửi yêu cầu trực tiếp qua biểu mẫu đặt lịch.",
                  "Send a booking request through the online form."
                ),
              },
              {
                icon: "clock" as const,
                title: viEn(lang, "Mở cửa mỗi ngày", "Open daily"),
                desc: "07:30 – 19:30",
              },
            ].map((card) => (
              <div
                key={card.title}
                className="rounded-[22px] border border-[var(--dn-clay-200)]/18 bg-[var(--dn-cocoa-900)]/55 p-6"
              >
                <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-full bg-[var(--dn-clay-200)]/18 text-[color:var(--dn-clay-200)]">
                  <Icon name={card.icon} />
                </div>
                <h3 className="font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-ivory)]">
                  {card.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[color:var(--dn-linen)]/80">{card.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 9. Space Gallery (#khong-gian) */}
      <section id="khong-gian" className="sec">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Không gian Danama Spa", "Inside Danama Spa")}</p>
            <h2>{viEn(lang, "KHOẢNG KHẮC TẠI DANAMA SPA", "Moments Inside Danama Spa")}</h2>
          </div>
          <GallerySection lang={lang} />
        </div>
      </section>

      {/* 10. Guest Reviews (#danh-gia) */}
      <section id="danh-gia" className="sec sec-alt">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Khách hàng nói gì", "Guest feedback")}</p>
            <h2>
              {viEn(
                lang,
                "Đánh giá khách hàng về Danama Spa Đà Nẵng",
                "What guests say about Danama Spa"
              )}
            </h2>
            <p className="sub">
              {viEn(
                lang,
                "Đánh giá sẽ mở trực tiếp trên nền tảng gốc.",
                "Reviews open directly on the original platform."
              )}
            </p>
          </div>

          <div className="grid gap-6 md:grid-cols-3">
            {GUEST_REVIEWS.map((rev) => (
              <article
                key={rev.author}
                className="flex flex-col justify-between rounded-[22px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 shadow-sm"
              >
                <div>
                  <div className="flex items-center gap-3">
                    {rev.avatar ? (
                      <img
                        src={rev.avatar}
                        alt={rev.author}
                        width={44}
                        height={44}
                        className="h-11 w-11 rounded-full object-cover"
                        loading="lazy"
                      />
                    ) : (
                      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--dn-cocoa-950)] text-sm font-bold text-[color:var(--dn-clay-200)]">
                        {rev.author.slice(0, 1)}
                      </div>
                    )}
                    <div>
                      <p className="font-bold text-[color:var(--dn-cocoa-950)]">{rev.author}</p>
                      <p className="text-xs text-[color:var(--dn-muted)]">
                        {rev.platform} · <span className="text-[color:var(--dn-sand)]">★★★★★</span>
                      </p>
                    </div>
                  </div>
                  <p className="mt-4 text-sm leading-relaxed text-[color:var(--dn-umber)]">
                    &ldquo;{rev.text}&rdquo;
                  </p>
                </div>
                <a
                  href={rev.sourceUrl}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="mt-5 inline-flex items-center gap-1.5 text-xs font-semibold text-[color:var(--dn-clay-600)] hover:underline"
                >
                  {viEn(lang, "Đọc nguồn đánh giá", "Read original review")} ↗
                </a>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* 11. Press / Media (#bao-chi) */}
      <section id="bao-chi" className="sec">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">
              {viEn(lang, "Danama Spa trên báo chí", "Danama Spa in the Press")}
            </p>
            <h2>{viEn(lang, "Góc truyền thông", "Media Coverage")}</h2>
          </div>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {PRESS_ARTICLES.map((art) => (
              <Link
                key={art.source}
                href={art.href}
                className="group flex flex-col overflow-hidden rounded-[20px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
              >
                <div className="aspect-[16/10] overflow-hidden bg-[var(--dn-linen)]">
                  <img
                    src={art.image}
                    alt={isVi ? art.titleVi : art.titleEn}
                    className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                    loading="lazy"
                  />
                </div>
                <div className="flex flex-1 flex-col p-4">
                  <span className="text-[11px] font-bold uppercase tracking-[0.14em] text-[color:var(--dn-clay-600)]">
                    {art.source} · {art.date}
                  </span>
                  <h3 className="mt-1.5 flex-1 text-sm font-semibold leading-snug text-[color:var(--dn-cocoa-950)] group-hover:text-[color:var(--dn-clay-600)]">
                    {isVi ? art.titleVi : art.titleEn}
                  </h3>
                  <span className="mt-3 text-xs font-semibold text-[color:var(--dn-umber)]">
                    {isVi ? "Đọc bài viết →" : "Read article →"}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* 12. Latest Wellness News (#tin-tuc) */}
      <section id="tin-tuc" className="sec sec-alt">
        <div className="wrap">
          <div className="sec-head">
            <p className="eyebrow">{viEn(lang, "Cẩm nang Danama Spa", "Wellness guide")}</p>
            <h2>
              {viEn(
                lang,
                "Tin tức & cẩm nang spa Đà Nẵng",
                "Spa and massage tips in Da Nang"
              )}
            </h2>
          </div>

          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {posts.map((post) => (
              <article
                key={post.id}
                className="group flex flex-col overflow-hidden rounded-[22px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] shadow-sm"
              >
                <Link
                  href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}
                  className="aspect-[16/10] overflow-hidden"
                >
                  <img
                    src={post.translation.thumbnailUrl}
                    alt={post.translation.title}
                    className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                    loading="lazy"
                  />
                </Link>
                <div className="flex flex-1 flex-col p-5">
                  <span className="text-xs text-[color:var(--dn-muted)]">
                    {formatDateDisplay(post.publishedAt, lang)}
                  </span>
                  <h3 className="mt-1.5 line-clamp-2 font-[family-name:var(--f-disp)] text-xl font-bold leading-snug text-[color:var(--dn-cocoa-950)]">
                    <Link
                      href={buildPublicHref(lang, `tin-tuc/${post.translation.slug}`)}
                      className="hover:text-[color:var(--dn-clay-600)]"
                    >
                      {post.translation.title}
                    </Link>
                  </h3>
                  <p className="mt-2 line-clamp-3 flex-1 text-xs leading-relaxed text-[color:var(--dn-umber)]">
                    {post.translation.excerpt}
                  </p>
                </div>
              </article>
            ))}
          </div>

          <div className="mt-8 text-center">
            <Link className="btn btn-line" href={buildPublicHref(lang, "tin-tuc")}>
              {viEn(lang, "Xem tất cả bài viết", "All articles")}
              <Icon name="arrowLong" />
            </Link>
          </div>
        </div>
      </section>

      {/* 13. FAQ Accordion (#hoi-dap) */}
      <section id="hoi-dap" className="sec faq-sec">
        <div className="wrap">
          <div className="grid gap-10 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-5">
              <p className="eyebrow">
                {viEn(lang, "Câu hỏi thường gặp", "Frequently asked questions")}
              </p>
              <h2 className="font-[family-name:var(--f-disp)] text-4xl font-bold leading-tight text-[color:var(--dn-cocoa-950)]">
                {viEn(
                  lang,
                  "Tại sao nên chọn Danama Spa & Massage",
                  "Helpful details before your visit"
                )}
              </h2>
              <p className="text-sm leading-relaxed text-[color:var(--dn-umber)]">
                {viEn(
                  lang,
                  "Danama Spa & Massage tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng — giá đã gồm tip, hỗ trợ gửi hành lý, phòng tắm miễn phí và mở cửa từ 7:30 đến 19:30 mỗi ngày.",
                  "Danama Spa & Massage at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang — tips included, private rooms, luggage storage, complimentary showers, and open daily from 7:30 AM to 7:30 PM."
                )}
              </p>
              <div className="flex flex-wrap gap-3 pt-2">
                <a className="btn btn-line" href="tel:0935668313">
                  <Icon name="phone" />
                  {viEn(lang, "Gọi cho chúng tôi", "Call us")}
                </a>
                <BookingTriggerButton className="btn btn-orange">
                  <Icon name="calendar" />
                  {viEn(lang, "Đặt lịch ngay", "Book now")}
                </BookingTriggerButton>
              </div>
            </div>

            <div className="lg:col-span-7">
              <FaqAccordion items={faqs} lang={lang} />
            </div>
          </div>
        </div>
      </section>

      {/* 14. Quick Consultation Contact Section (#lien-he) */}
      <section id="lien-he" className="sec sec-alt">
        <div className="wrap">
          <div className="grid items-start gap-10 lg:grid-cols-12">
            <div className="space-y-5 lg:col-span-5">
              <p className="eyebrow">Danama Spa</p>
              <h2 className="font-[family-name:var(--f-disp)] text-4xl font-bold text-[color:var(--dn-cocoa-950)]">
                {viEn(lang, "Cần tư vấn trước khi ghé?", "Need advice before your visit?")}
              </h2>
              <p className="text-sm leading-relaxed text-[color:var(--dn-umber)]">
                {viEn(
                  lang,
                  "274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng · Mở cửa mỗi ngày 7:30 – 19:30.",
                  "274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang · Open daily 7:30 AM – 7:30 PM."
                )}
              </p>
              <div className="space-y-2 text-sm font-semibold text-[color:var(--dn-cocoa-950)]">
                <p>
                  Hotline:{" "}
                  <a href="tel:0935668313" className="text-[color:var(--dn-clay-600)] hover:underline">
                    0935 668 313
                  </a>
                </p>
              </div>
              <ul className="space-y-2 text-sm text-[color:var(--dn-umber)]">
                <li>✓ {viEn(lang, "Giá đã gồm tip · Thanh toán tại spa", "Prices include tips · Pay at the spa")}</li>
                <li>
                  ✓{" "}
                  {viEn(
                    lang,
                    "Đưa đón miễn phí cho liệu trình từ 90 phút",
                    "Free pickup for treatments from 90 minutes"
                  )}
                </li>
              </ul>
              <BookingTriggerButton className="btn btn-orange">
                <Icon name="calendar" />
                {viEn(lang, "Đặt lịch trực tuyến", "Book online")}
              </BookingTriggerButton>
            </div>

            <div className="lg:col-span-7">
              <ConsultationForm lang={lang} />
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
