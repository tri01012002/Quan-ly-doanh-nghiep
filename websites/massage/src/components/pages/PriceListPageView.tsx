"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon, type IconName } from "@/components/ui/Icon";
import { getServiceCategoryBucket } from "@/data/services";
import { useServices } from "@/lib/live-prices";
import { formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, PriceOption, ServiceItem } from "@/types/spa";

const PRICE_HERO_IMAGE =
  "/images/danama/danama_hero_lobby.jpg";

interface MenuGroupDef {
  id: string;
  bucket: string;
  icon: IconName;
  titleVi: string;
  titleEn: string;
}

const MENU_GROUPS: MenuGroupDef[] = [
  { id: "price-section-massage", bucket: "massage", icon: "leaf", titleVi: "Massage thư giãn & trị liệu", titleEn: "Signature Body Massage" },
  { id: "price-section-foot", bucket: "foot", icon: "drop", titleVi: "Chăm sóc & trị liệu chân", titleEn: "Foot Care & Reflexology" },
  { id: "price-section-head", bucket: "head", icon: "moon", titleVi: "Gội đầu dưỡng sinh thảo mộc", titleEn: "Herbal Head Spa" },
  { id: "price-section-face", bucket: "face", icon: "star", titleVi: "Chăm sóc da mặt Dermalogica", titleEn: "Dermalogica Facial Care" },
  { id: "price-section-family", bucket: "family", icon: "people", titleVi: "Mẹ bầu & Trẻ em", titleEn: "Prenatal & Family Care" },
  { id: "price-section-combo", bucket: "combo", icon: "price", titleVi: "Combo trọn gói tiết kiệm", titleEn: "All-In-One Spa Combos" },
];

export function PriceListPageView({ lang }: { lang: LangCode }) {
  const services = useServices(lang);
  const [selectedOptions, setSelectedOptions] = useState<Record<number, number>>({});
  const [activeJump, setActiveJump] = useState<string>("all");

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
            <p className="kicker kicker-l">DANAMA SPA · MENU 2026</p>
            <h1 className="public-page-h1-accent">
              {viEn(lang, "Chi Tiết Bảng Giá Danama Spa", "Danama Spa Da Nang Price List")}
            </h1>
            <p className="tc-lead">
              {viEn(
                lang,
                "Chọn dịch vụ phù hợp và đặt lịch nhanh chóng — giá niêm yết tại 274 Đường 2 Tháng 9 đã gồm tip.",
                "Pick your preferred duration and book online — all published prices at 274 2 Thang 9 Street include tips."
              )}
            </p>
            <ul
              className="mt-4 flex flex-wrap gap-3 text-sm font-medium text-[color:var(--dn-cocoa-950)]"
              aria-label={viEn(lang, "Điểm nổi bật", "Menu highlights")}
            >
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="leaf" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Thảo dược & tinh dầu thiên nhiên", "Natural herbs & oils")}</span>
              </li>
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="star" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Dermalogica chính hãng", "Authentic Dermalogica")}</span>
              </li>
              <li className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-3.5 py-1.5">
                <Icon name="price" className="text-[color:var(--dn-clay-600)]" />
                <span>{viEn(lang, "Giá đã gồm tip", "Tips included")}</span>
              </li>
            </ul>
          </div>

          <figure className="tc-hero-img overflow-hidden rounded-3xl">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={PRICE_HERO_IMAGE}
              alt={viEn(lang, "Chi Tiết Bảng Giá Danama Spa", "Danama Spa Price Menu")}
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
                    <span>{lang === "vi" ? g.titleVi : g.titleEn}</span>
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
                        {lang === "vi" ? group.titleVi : group.titleEn}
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
    </div>
  );
}
