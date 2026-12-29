"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { ConsultationForm } from "@/components/booking/ConsultationForm";
import { Icon } from "@/components/ui/Icon";
import { getServiceCategoryBucket } from "@/data/services";
import { useServices } from "@/lib/live-prices";
import { formatDurationShort, formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, PriceOption, ServiceItem } from "@/types/spa";

type CategoryFilter = "all" | "massage" | "foot" | "head" | "face" | "family" | "combo";

export function ServicesPageView({ lang }: { lang: LangCode }) {
  const services = useServices(lang);
  const [activeCategory, setActiveCategory] = useState<CategoryFilter>("all");
  const [selectedOptions, setSelectedOptions] = useState<Record<number, number>>({});

  const filterChips = useMemo(() => {
    const counts: Record<string, number> = { all: services.length };
    for (const s of services) {
      const b = getServiceCategoryBucket(s);
      counts[b] = (counts[b] || 0) + 1;
    }
    const chips: Array<{ key: CategoryFilter; label: string; count: number }> = [
      { key: "all", label: viEn(lang, "Tất cả", "All"), count: counts.all || 0 },
      { key: "massage", label: viEn(lang, "Massage toàn thân", "Body Massage"), count: counts.massage || 0 },
      { key: "foot", label: viEn(lang, "Trị liệu chân", "Foot Care"), count: counts.foot || 0 },
      { key: "head", label: viEn(lang, "Gội đầu dưỡng sinh", "Head Spa"), count: counts.head || 0 },
      { key: "face", label: viEn(lang, "Chăm sóc da mặt", "Facial Care"), count: counts.face || 0 },
      { key: "family", label: viEn(lang, "Mẹ bầu & Gia đình", "Family Care"), count: counts.family || 0 },
      { key: "combo", label: viEn(lang, "Combo trọn gói", "Combos"), count: counts.combo || 0 },
    ];
    return chips.filter((c) => c.key === "all" || c.count > 0);
  }, [services, lang]);

  const filteredServices = useMemo(() => {
    if (activeCategory === "all") return services;
    return services.filter((s) => getServiceCategoryBucket(s) === activeCategory);
  }, [services, activeCategory]);

  const getSelectedOption = (svc: ServiceItem): PriceOption | undefined => {
    const opts = svc.priceOptions;
    if (!opts.length) return undefined;
    const savedId = selectedOptions[svc.id];
    if (savedId) {
      const found = opts.find((o) => o.id === savedId);
      if (found) return found;
    }
    return opts.find((o) => o.durationMinutes === 90) ?? opts[0];
  };

  const quickNeeds = [
    {
      icon: "leaf" as const,
      title: viEn(lang, "Đau mỏi cổ vai gáy", "Neck & Back Tension"),
      desc: viEn(
        lang,
        "Chọn Liệu Pháp Tre Nóng, Massage Đá Nóng hoặc Cổ Vai Gáy 60–90 phút.",
        "Try Warm Bamboo, Hot Stone, or Neck & Shoulder Therapy (60–90 mins)."
      ),
      href: buildPublicHref(lang, "bamboo-massage"),
      price: "600.000₫+",
    },
    {
      icon: "drop" as const,
      title: viEn(lang, "Thư giãn nhẹ nhàng", "Gentle Relaxation"),
      desc: viEn(
        lang,
        "Tinh dầu thiên nhiên chưng cất kết hợp dầu olive Ý — dễ ngủ và êm dịu.",
        "Steam-distilled essential oils and Italian olive oil for calm, restful sleep."
      ),
      href: buildPublicHref(lang, "massage-aroma"),
      price: "550.000₫+",
    },
    {
      icon: "star" as const,
      title: viEn(lang, "Đi biển & phục hồi da", "After-Beach Skin Care"),
      desc: viEn(
        lang,
        "Chăm sóc da mặt Dermalogica hoặc phục hồi da cháy nắng Mỹ Khê.",
        "Authentic Dermalogica facials and sunburn recovery treatments."
      ),
      href: buildPublicHref(lang, "cham-soc-phuc-hoi-da-chay-nang"),
      price: "850.000₫+",
    },
    {
      icon: "people" as const,
      title: viEn(lang, "Cặp đôi & Gia đình", "Couples & Families"),
      desc: viEn(
        lang,
        "Phòng riêng 2–5 giường, có liệu trình riêng cho mẹ bầu và trẻ em.",
        "Private suites for 2–5 guests, plus gentle prenatal and kids massages."
      ),
      href: buildPublicHref(lang, "combo-cham-soc-co-the-toan-dien"),
      price: "550.000₫+",
    },
  ];

  return (
    <div className="pd-page tc pd-services-page">
      <header className="tc-hero">
        <div className="wrap tc-hero-in tc-hero-full">
          <div className="tc-hero-txt">
            <nav aria-label={viEn(lang, "Dịch vụ", "Services")} className="crumbs">
              <ol>
                <li>
                  <Link href={buildPublicHref(lang, "")}>
                    {viEn(lang, "Trang chủ", "Home")}
                  </Link>
                </li>
                <li aria-current="page">{viEn(lang, "Dịch vụ", "Services")}</li>
              </ol>
            </nav>
            <p className="kicker kicker-l">DANAMA SPA · DA NANG</p>
            <h1 className="public-page-h1-accent">
              {viEn(lang, "Dịch Vụ Massage & Spa Đà Nẵng", "Da Nang Massage & Spa Services")}
            </h1>
            <p className="tc-lead">
              {viEn(
                lang,
                "18 liệu trình trị liệu chuyên sâu: massage tinh dầu, tre nóng, Thái, Shiatsu, gội đầu dưỡng sinh và chăm sóc da mặt Dermalogica — giá niêm yết đã gồm tip.",
                "18 signature therapies including Aroma, Warm Bamboo, Thai, Shiatsu, Herbal Head Spa, and Dermalogica facials — transparent prices with tips included."
              )}
            </p>
          </div>
        </div>
      </header>

      <div className="flow">
        {/* Filterable services grid */}
        <section className="sec pd-services-list">
          <div className="wrap">
            <div className="chips-f" role="group" aria-label={viEn(lang, "Lọc theo nhóm dịch vụ", "Filter by category")}>
              {filterChips.map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  aria-pressed={activeCategory === chip.key}
                  onClick={() => setActiveCategory(chip.key)}
                >
                  <span>{chip.label}</span>
                  <span className="opacity-70">({chip.count})</span>
                </button>
              ))}
            </div>

            <div className="sv-grid">
              {filteredServices.map((svc) => {
                const chosen = getSelectedOption(svc);
                return (
                  <article key={svc.id} id={svc.key} className="card svc-card">
                    <Link href={svc.detailLink} className="card-img block aspect-[4/3] overflow-hidden bg-[var(--dn-linen)]">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={svc.imageUrl}
                        alt={svc.name}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-300"
                      />
                    </Link>

                    <div className="card-b flex flex-1 flex-col p-5">
                      <span className="sc-cat text-xs font-semibold uppercase tracking-[0.14em] text-[color:var(--dn-clay-600)]">
                        {getServiceCategoryBucket(svc)}
                      </span>
                      <h3 className="mt-1">
                        <Link href={svc.detailLink}>{svc.name}</Link>
                      </h3>
                      {svc.description && (
                        <p className="card-desc mb-4 line-clamp-2 text-sm text-[color:var(--dn-umber)]">
                          {svc.description}
                        </p>
                      )}

                      {svc.priceOptions.length > 0 && (
                        <div className="sc-durs mt-auto">
                          <div className="durs flex flex-wrap gap-2">
                            {svc.priceOptions.map((opt) => {
                              const isSelected = chosen?.id === opt.id;
                              return (
                                <button
                                  key={opt.id}
                                  type="button"
                                  aria-pressed={isSelected}
                                  onClick={() =>
                                    setSelectedOptions((prev) => ({
                                      ...prev,
                                      [svc.id]: opt.id,
                                    }))
                                  }
                                  className={`dur rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                                    isSelected
                                      ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                                      : "border-[var(--dn-stone)] bg-[var(--dn-paper)] text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)]"
                                  }`}
                                >
                                  {formatDurationShort(opt.durationMinutes, opt.code)} ·{" "}
                                  {formatVnd(opt.price, lang)}₫
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      <div className="sc-cta mt-4 flex items-center justify-between gap-2 pt-3 border-t border-[var(--dn-stone)]">
                        <BookingTriggerButton
                          className="btn btn-orange btn-sm sc-book"
                          serviceId={svc.id}
                          optionId={chosen?.id}
                          serviceName={svc.name}
                          durationMinutes={chosen?.durationMinutes}
                        >
                          <Icon name="calendar" />
                          <span>{viEn(lang, "Đặt lịch", "Book")}</span>
                        </BookingTriggerButton>
                        <Link
                          href={svc.detailLink}
                          className="sc-more inline-flex items-center gap-1 text-sm font-semibold text-[color:var(--dn-cocoa-800)] hover:text-[color:var(--dn-clay-600)]"
                        >
                          <span>{viEn(lang, "Chi tiết", "Details")}</span>
                          <Icon name="arrowRight" />
                        </Link>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Choose by need */}
        <section className="sec sec-alt pd-services-help">
          <div className="wrap">
            <header className="head rv-up">
              <p className="kicker">
                {viEn(lang, "Gợi ý chọn liệu trình", "Need Help Choosing?")}
              </p>
              <h2>
                {viEn(lang, "Bạn đang muốn cải thiện điều gì?", "Pick by How You Feel")}
              </h2>
            </header>

            <div className="sv-help">
              {quickNeeds.map((item, idx) => (
                <Link
                  key={idx}
                  href={item.href}
                  className="sv-help-i flex flex-col rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5 transition hover:-translate-y-1 hover:border-[var(--dn-clay-600)]"
                >
                  <span className="sv-help-ic mb-3 inline-flex h-10 w-10 items-center justify-center rounded-full bg-[var(--dn-linen)] text-[color:var(--dn-cocoa-950)]">
                    <Icon name={item.icon} />
                  </span>
                  <div className="sv-help-copy flex-1">
                    <h3 className="text-xl font-semibold text-[color:var(--dn-cocoa-950)]">{item.title}</h3>
                    <p className="mt-1.5 text-sm text-[color:var(--dn-umber)]">{item.desc}</p>
                  </div>
                  <span className="sv-help-price mt-3 text-sm font-bold text-[color:var(--dn-clay-600)]">
                    {viEn(lang, "Từ", "From")} {item.price} →
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* Quick consultation form */}
        <section className="sec">
          <div className="wrap">
            <div className="ct-message">
              <aside className="ct-message-visual">
                <div className="ct-message-copy">
                  <p className="kicker kicker-l">
                    {viEn(lang, "Tư vấn miễn phí", "Free Consultation")}
                  </p>
                  <h2>
                    {viEn(
                      lang,
                      "Chưa chắc chọn gói nào? Lễ tân tư vấn trong 15 phút",
                      "Not Sure Which Therapy Fits? Ask Our Desk"
                    )}
                  </h2>
                  <p>
                    {viEn(
                      lang,
                      "Để lại số điện thoại hoặc WhatsApp/Zalo/KakaoTalk, đội ngũ Danama Spa sẽ gợi ý liệu trình và giữ phòng theo giờ bạn chọn.",
                      "Leave your phone or preferred messenger and our front desk will recommend the ideal treatment and reserve your suite."
                    )}
                  </p>
                </div>
                <figure className="ct-message-photo mt-4 overflow-hidden rounded-2xl">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/images/pdspa-home/dat-lich-960.webp"
                    alt="Danama Spa Consultation"
                    loading="lazy"
                    className="h-full w-full object-cover"
                  />
                </figure>
              </aside>
              <div className="ct-message-form">
                <ConsultationForm lang={lang} />
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
