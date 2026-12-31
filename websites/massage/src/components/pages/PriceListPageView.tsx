"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon, type IconName } from "@/components/ui/Icon";
import { getServiceCategoryBucket } from "@/data/services";
import { useServices } from "@/lib/live-prices";
import { formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, PriceOption, ServiceItem } from "@/types/spa";

const PRICE_HERO_IMAGE = "/images/danama/danama_hero_lobby.jpg";
const OFFICIAL_MENU_SHEET = "/images/danama/danama-menu-chinh-thuc-hd.jpg";

interface MenuGroupDef {
  id: string;
  bucket: string;
  icon: IconName;
  titleVi: string;
  titleEn: string;
}

const MENU_GROUPS: MenuGroupDef[] = [
  { id: "price-section-duong-sinh", bucket: "duong-sinh", icon: "leaf", titleVi: "I. Nhóm Dưỡng Sinh Chuyên Sâu", titleEn: "I. Deep Wellness Therapy" },
  { id: "price-section-body", bucket: "body", icon: "star", titleVi: "II. Nhóm Massage Thư Giãn Body", titleEn: "II. Body & Thai Relaxation Massage" },
  { id: "price-section-water", bucket: "water", icon: "drop", titleVi: "III. Nhóm Massage Thư Giãn Bằng Nước", titleEn: "III. Water & Head Spa Therapy" },
  { id: "price-section-vip", bucket: "vip", icon: "price", titleVi: "IV. Nhóm Danama VIP Massage", titleEn: "IV. Danama VIP Massage Packages" },
];

export function PriceListPageView({ lang }: { lang: LangCode }) {
  const services = useServices(lang);
  const [selectedOptions, setSelectedOptions] = useState<Record<number, number>>({});
  const [activeJump, setActiveJump] = useState<string>("all");
  const [zoomOpen, setZoomOpen] = useState(false);

  useEffect(() => {
    if (!zoomOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setZoomOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [zoomOpen]);

  const grouped = useMemo(() => {
    return MENU_GROUPS.map((grp) => ({
      ...grp,
      items: services.filter((s) => getServiceCategoryBucket(s) === grp.bucket),
    })).filter((g) => g.items.length > 0);
  }, [services]);

  const visibleGroups = useMemo(() => {
    if (activeJump === "all") return grouped;
    return grouped.filter((g) => g.bucket === activeJump);
  }, [grouped, activeJump]);

  const getOption = (svc: ServiceItem): PriceOption | undefined => {
    const opts = svc.priceOptions;
    if (!opts.length) return undefined;
    const saved = selectedOptions[svc.id];
    if (saved) {
      const m = opts.find((o) => o.id === saved);
      if (m) return m;
    }
    return opts.find((o) => o.durationMinutes === 90) ?? opts[0];
  };

  return (
    <div className="pd-page tc price-list-page">
      {/* 2-col Price Hero */}
      <section className="tc-hero tc-hero-wide tc-price-hero">
        <div className="wrap tc-hero-in">
          <div className="tc-hero-txt">
            <nav aria-label={viEn(lang, "Bảng giá", "Price list")} className="crumbs">
              <ol>
                <li>
                  <Link href={buildPublicHref(lang, "")}>
                    {viEn(lang, "Trang chủ", "Home")}
                  </Link>
                </li>
                <li aria-current="page">{viEn(lang, "Bảng giá", "Price list")}</li>
              </ol>
            </nav>
            <p className="kicker kicker-l">{lang === "vi" ? "DANAMA SPA · 274 ĐƯỜNG 2/9" : "DANAMA SPA · 274 2 THANG 9 ST"}</p>
            <h1 className="public-page-h1-accent">
              {viEn(lang, "Bảng Giá Dịch Vụ Danama Spa", "Danama Spa Official Price List")}
            </h1>
            <p className="tc-lead">
              {viEn(
                lang,
                "“Chậm lại một nhịp – Để cơ thể được vỗ về từ gốc” — 4 nhóm dịch vụ chính thức tại 274 Đường 2 Tháng 9, giá niêm yết từ 190.000đ đã gồm tip.",
                "4 official wellness tiers at 274 2 Thang 9 Street, starting from 190,000 VND with tips included."
              )}
            </p>
            <ul
              className="mt-4 flex flex-wrap gap-3 text-sm font-medium text-[color:var(--dn-cocoa-950)]"
              aria-label={viEn(lang, "Điểm nổi bật", "Menu highlights")}
            >
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="leaf" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Vững trong chuyên môn", "Skilled therapists")}</span>
              </li>
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="star" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Mềm trong chăm sóc", "Gentle care")}</span>
              </li>
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="price" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Giá đã gồm tip", "Tips included")}</span>
              </li>
            </ul>
          </div>

          <figure className="tc-hero-img">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={PRICE_HERO_IMAGE}
              alt={viEn(lang, "Không gian đón tiếp tại Danama Spa Đà Nẵng", "Danama Spa Da Nang Welcome Lounge")}
              className="h-full w-full object-cover"
            />
          </figure>
        </div>
      </section>

      <div className="flow">
        {/* Sticky category bar + grouped menu cards */}
        <section className="sec mn-sec">
          <div className="wrap">
            <div className="mn-bar">
              <div className="chips-f" role="group" aria-label={viEn(lang, "Nhóm dịch vụ", "Menu sections")}>
                <button
                  type="button"
                  aria-pressed={activeJump === "all"}
                  onClick={() => setActiveJump("all")}
                >
                  {viEn(lang, "Tất cả bảng giá", "All Treatments")} ({services.length})
                </button>
                {grouped.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    aria-pressed={activeJump === g.bucket}
                    onClick={() => setActiveJump(g.bucket)}
                  >
                    <Icon name={g.icon} />
                    <span>{viEn(lang, g.titleVi, g.titleEn)}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="mn-groups">
              {visibleGroups.map((group) => (
                <section
                  key={group.id}
                  id={group.id}
                  data-cat={group.bucket}
                  className="mn-group scroll-mt-32 md:scroll-mt-40 mn-wide"
                >
                  <div className="mn-gh">
                    <span className="mn-gi" aria-hidden="true">
                      <Icon name={group.icon} />
                    </span>
                    <div>
                      <h2 className="font-serif">
                        {viEn(lang, group.titleVi, group.titleEn)}
                      </h2>
                      <p>
                        {group.items.length}{" "}
                        {viEn(lang, "liệu trình", "treatments")}
                      </p>
                    </div>
                    <Link
                      className="mn-gn"
                      href={buildPublicHref(lang, "dich-vu")}
                    >
                      {viEn(lang, "Xem dịch vụ", "All services")}
                      <Icon name="arrowRight" />
                    </Link>
                  </div>

                  <div className="mn-grid">
                    {group.items.map((svc, idx) => {
                      const chosen = getOption(svc);
                      return (
                        <article key={svc.id} className="mn-item">
                          <figure className="mn-img">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img
                              src={svc.imageUrl}
                              alt={svc.name}
                              loading="lazy"
                              className="h-full w-full object-cover"
                            />
                          </figure>

                          <div className="mn-b">
                            <div className="mn-t">
                              <span className="mn-no" aria-hidden="true">
                                {idx + 1}
                              </span>
                              <h3>
                                <Link href={svc.detailLink}>{svc.name}</Link>
                              </h3>
                            </div>
                            {svc.description && (
                              <p className="mn-desc">{svc.description}</p>
                            )}

                            <div className="mn-row">
                              <div
                                className="mn-price"
                                role="radiogroup"
                                aria-label={`${svc.name}: ${viEn(lang, "Chọn thời lượng", "Choose duration")}`}
                              >
                                {svc.priceOptions.map((opt) => {
                                  const isChecked = chosen?.id === opt.id;
                                  return (
                                    <button
                                      key={opt.id}
                                      type="button"
                                      className="mn-opt"
                                      role="radio"
                                      aria-checked={isChecked}
                                      onClick={() =>
                                        setSelectedOptions((prev) => ({
                                          ...prev,
                                          [svc.id]: opt.id,
                                        }))
                                      }
                                    >
                                      <span>
                                        {opt.durationMinutes}{" "}
                                        {viEn(lang, "phút", "min")}
                                      </span>
                                      <b>
                                        {formatVnd(opt.price, lang)}
                                        <small>đ</small>
                                      </b>
                                      <i aria-hidden="true" />
                                    </button>
                                  );
                                })}
                              </div>

                              <div className="mn-cta">
                                <BookingTriggerButton
                                  className="btn btn-orange btn-sm mn-book"
                                  serviceId={svc.id}
                                  optionId={chosen?.id}
                                  serviceName={svc.name}
                                  durationMinutes={chosen?.durationMinutes}
                                >
                                  <Icon name="calendar" />
                                  <span>{viEn(lang, "Đặt ngay", "Book")}</span>
                                </BookingTriggerButton>
                                <div className="mn-links">
                                  <Link href={svc.detailLink} className="mn-more">
                                    {viEn(lang, "Chi tiết liệu trình", "View details")} →
                                  </Link>
                                </div>
                              </div>
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </div>
        </section>

        {/* Official printed menu overview card (2K sharp sheet + full-screen zoom) */}
        <section id="bang-gia-ban-in" className="sec pt-0">
          <div className="wrap">
            <div className="grid items-center gap-8 rounded-[28px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 shadow-sm sm:p-10 lg:grid-cols-12 lg:gap-12">
              <div className="space-y-4 lg:col-span-6">
                <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[color:var(--dn-clay-700)]">
                  {viEn(
                    lang,
                    "BẢN IN CHÍNH THỨC TẠI QUẦY · 274 ĐƯỜNG 2/9",
                    "OFFICIAL IN-SPA PRINTED MENU · 274 2 THANG 9 ST"
                  )}
                </p>
                <h2 className="font-[family-name:var(--f-disp)] text-3xl font-bold leading-tight text-[color:var(--dn-cocoa-950)] sm:text-4xl">
                  {viEn(lang, "Bảng Giá Dịch Vụ Danama Massage", "Danama Massage Official Menu")}
                </h2>
                <p className="text-base italic leading-relaxed text-[color:var(--dn-clay-700)]">
                  {viEn(
                    lang,
                    "“Chậm lại một nhịp – Để cơ thể được vỗ về từ gốc” · Vững trong chuyên môn · Mềm trong chăm sóc",
                    "“Slow down a beat — Deep restoration from within” · Skilled hands · Gentle care"
                  )}
                </p>

                <ul className="space-y-3 pt-1 text-sm leading-relaxed text-[color:var(--dn-cocoa-950)] sm:text-[15px]">
                  <li>
                    <strong>
                      {viEn(lang, "I. Nhóm Dưỡng Sinh Chuyên Sâu:", "I. Deep Wellness Therapy:")}
                    </strong>{" "}
                    {viEn(
                      lang,
                      "Đầu · Vai · Lưng (thận) · Bụng (tỳ vị) · Gan (dưỡng sinh) — 90 phút · 600k",
                      "Head · Shoulder · Back (Kidney) · Abdomen · Eastern Herbal — 90 min · 600k"
                    )}
                  </li>
                  <li>
                    <strong>
                      {viEn(lang, "II. Nhóm Massage Thư Giãn Body:", "II. Body & Thai Relaxation:")}
                    </strong>{" "}
                    {viEn(
                      lang,
                      "Body 1/2/3 (600k / 700k / 800k) · Thái 1/2/3 (750k / 900k / 1.050k)",
                      "Body 1/2/3 (600k / 700k / 800k) · Thai 1/2/3 (750k / 900k / 1,050k)"
                    )}
                  </li>
                  <li>
                    <strong>
                      {viEn(lang, "III. Nhóm Massage Thư Giãn Bằng Nước:", "III. Water & Head Spa:")}
                    </strong>{" "}
                    {viEn(
                      lang,
                      "Gội đầu dưỡng sinh 1/2/3 (190k / 290k / 390k) · Thư giãn chân 1/2 (250k / 350k)",
                      "Herbal Head Spa 1/2/3 (190k / 290k / 390k) · Foot Relaxation 1/2 (250k / 350k)"
                    )}
                  </li>
                  <li>
                    <strong>
                      {viEn(lang, "IV. Nhóm Danama VIP Massage:", "IV. Danama VIP Packages:")}
                    </strong>{" "}
                    {viEn(
                      lang,
                      "VIP 120' (800k) · Intermediate 120' (1.300k) · Premium 150' (1.500k)",
                      "VIP 120' (800k) · Intermediate 120' (1,300k) · Premium 150' (1,500k)"
                    )}
                  </li>
                </ul>

                <div className="flex flex-wrap items-center gap-3 pt-3">
                  <button
                    type="button"
                    onClick={() => setZoomOpen(true)}
                    className="inline-flex items-center justify-center gap-2 rounded-full border border-[var(--dn-cocoa-950)] bg-transparent px-6 py-3 text-sm font-semibold text-[color:var(--dn-cocoa-950)] transition hover:bg-[var(--dn-linen)]"
                  >
                    <span>{viEn(lang, "Phóng to bảng giá gốc", "Zoom Full Menu")}</span>
                  </button>
                  <BookingTriggerButton className="inline-flex items-center justify-center gap-2 rounded-full bg-[var(--dn-cocoa-950)] px-6 py-3 text-sm font-semibold text-[color:var(--dn-ivory)] transition hover:bg-[var(--dn-cocoa-800)]">
                    <Icon name="calendar" />
                    <span>{viEn(lang, "Đặt lịch Massage ngay", "Book Massage Now")}</span>
                  </BookingTriggerButton>
                </div>
              </div>

              <div className="lg:col-span-6">
                <button
                  type="button"
                  onClick={() => setZoomOpen(true)}
                  className="group relative block w-full overflow-hidden rounded-2xl border border-[var(--dn-stone)] bg-[#cfc2cb] shadow-md transition hover:shadow-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--dn-cocoa-950)]"
                  aria-label={viEn(lang, "Phóng to bảng giá gốc Danama Spa", "Zoom full Danama Spa official menu")}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={OFFICIAL_MENU_SHEET}
                    alt={viEn(lang, "Bảng Giá Dịch Vụ Chính Thức Danama Spa — 274 Đường 2/9 Đà Nẵng", "Danama Spa Official Printed Price Menu — 274 2 Thang 9 Street Da Nang")}
                    loading="lazy"
                    className="h-auto w-full object-contain transition duration-300 group-hover:scale-[1.01]"
                  />
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Important notes */}
        <section className="sec sec-alt price-list-notes">
          <div className="wrap">
            <div className="head head-l">
              <p className="kicker kicker-l">
                {viEn(lang, "Lưu ý minh bạch", "Important Notes")}
              </p>
              <h2>{viEn(lang, "Thông tin cần biết trước khi đến", "Good to Know Before You Arrive")}</h2>
            </div>

            <div className="tc-notes grid gap-4 md:grid-cols-3">
              <div className="rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5">
                <h3 className="text-xl font-semibold text-[color:var(--dn-cocoa-950)]">
                  {viEn(lang, "Đã bao gồm tip", "Tips Always Included")}
                </h3>
                <p className="mt-2 text-sm text-[color:var(--dn-umber)]">
                  {viEn(
                    lang,
                    "Mọi mức giá niêm yết trên website và tại quầy đều là giá trọn gói — không bắt buộc tip thêm, không phụ thu ẩn.",
                    "Every published menu price is all-inclusive with tips covered — zero mandatory extras or hidden surcharges."
                  )}
                </p>
              </div>
              <div className="rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5">
                <h3 className="text-xl font-semibold text-[color:var(--dn-cocoa-950)]">
                  {viEn(lang, "Đưa đón miễn phí 5km", "Free 5 km Pickup")}
                </h3>
                <p className="mt-2 text-sm text-[color:var(--dn-umber)]">
                  {viEn(
                    lang,
                    "Hỗ trợ xe đưa đón miễn phí 2 chiều trong bán kính 5km cho liệu trình từ 90 phút trở lên (từ 2 khách).",
                    "Complimentary pickup/drop-off within 5 km for treatments of 90+ minutes (groups of 2 or more)."
                  )}
                </p>
              </div>
              <div className="rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5">
                <h3 className="text-xl font-semibold text-[color:var(--dn-cocoa-950)]">
                  {viEn(lang, "Giữ hành lý & phòng tắm", "Luggage & Showers")}
                </h3>
                <p className="mt-2 text-sm text-[color:var(--dn-umber)]">
                  {viEn(
                    lang,
                    "Khách mới đáp chuyến bay hoặc chờ check-in khách sạn có thể gửi hành lý và sử dụng phòng tắm miễn phí.",
                    "Arriving early or before a late flight? Enjoy complimentary luggage storage and private shower rooms."
                  )}
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Bottom CTA band */}
        <section className="sec tc-band-sec">
          <div className="wrap">
            <div className="tc-band">
              <div>
                <p className="kicker kicker-l">DANAMA SPA · 7:30 – 19:30</p>
                <h2>
                  {viEn(
                    lang,
                    "Đặt lịch ngay để nhận khung giờ đẹp nhất",
                    "Book Now to Lock In Your Preferred Time"
                  )}
                </h2>
                <p>
                  {viEn(
                    lang,
                    "Thanh toán trực tiếp tại spa bằng tiền mặt hoặc thẻ. Không cần đặt cọc.",
                    "Pay directly at reception in cash or by card. No upfront deposit required."
                  )}
                </p>
              </div>
              <div className="tc-band-cta">
                <BookingTriggerButton className="btn btn-orange">
                  <Icon name="calendar" />
                  <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                </BookingTriggerButton>
              </div>
            </div>
          </div>
        </section>
      </div>

      {zoomOpen && (
        <div
          className="fixed inset-0 z-[120] flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label={viEn(lang, "Bảng giá gốc Danama Spa", "Danama Spa Official Price Menu")}
          onClick={() => setZoomOpen(false)}
        >
          <div
            className="relative flex max-h-[94vh] max-w-4xl flex-col items-center gap-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex w-full items-center justify-between gap-3">
              <a
                href={OFFICIAL_MENU_SHEET}
                target="_blank"
                rel="noopener noreferrer"
                className="rounded-full bg-white/15 px-4 py-1.5 text-xs font-semibold text-white backdrop-blur transition hover:bg-white/25"
              >
                {viEn(lang, "Mở ảnh gốc 2K ↗", "Open 2K Image ↗")}
              </a>
              <button
                type="button"
                onClick={() => setZoomOpen(false)}
                className="rounded-full bg-white/95 px-4 py-1.5 text-xs font-semibold text-[#17281e] shadow transition hover:bg-white"
              >
                {viEn(lang, "Đóng ✕", "Close ✕")}
              </button>
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={OFFICIAL_MENU_SHEET}
              alt={viEn(lang, "Bảng Giá Dịch Vụ Chính Thức Danama Spa", "Danama Spa Official Price Menu")}
              className="max-h-[85vh] w-auto rounded-2xl object-contain shadow-2xl"
            />
          </div>
        </div>
      )}
    </div>
  );
}
