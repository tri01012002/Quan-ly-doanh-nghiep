"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { getCategoryLabel, getServiceCategoryBucket } from "@/data/services";
import { formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import { useLivePrices, withPrices } from "@/lib/live-prices";
import type { CmsPageRecord, LangCode, PriceOption, ServiceItem } from "@/types/spa";

interface ServiceDetailProps {
  mode: "service";
  lang: LangCode;
  service: ServiceItem;
  allServices: ServiceItem[];
  detailHtml: string;
}

interface PolicyDetailProps {
  mode: "policy";
  lang: LangCode;
  policy: CmsPageRecord;
}

export function SlugPageView(props: ServiceDetailProps | PolicyDetailProps) {
  if (props.mode === "policy") {
    const { lang, policy } = props;
    const isVi = lang === "vi";
    const title = isVi ? policy.title.vi : policy.title.en;
    const html = isVi ? policy.contentHtml.vi : policy.contentHtml.en;

    return (
      <div className="pd-page tc">
        <header className="tc-hero tc-hero-s">
          <div className="wrap">
            <nav aria-label={title} className="crumbs">
              <ol>
                <li>
                  <Link href={buildPublicHref(lang, "")}>
                    {viEn(lang, "Trang chủ", "Home")}
                  </Link>
                </li>
                <li aria-current="page">{title}</li>
              </ol>
            </nav>
            <p className="kicker kicker-l">DANAMA SPA · POLICY</p>
            <h1>{title}</h1>
          </div>
        </header>

        <div className="flow">
          <section className="sec">
            <div className="wrap max-w-4xl">
              <article className="rounded-3xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 sm:p-10 shadow-sm">
                <div
                  className="pd-prose"
                  dangerouslySetInnerHTML={{ __html: html }}
                />
              </article>
            </div>
          </section>
        </div>
      </div>
    );
  }

  return <ServiceDetailInner {...props} />;
}

function ServiceDetailInner({
  lang,
  service: printed,
  allServices: printedServices,
  detailHtml,
}: ServiceDetailProps) {
  const prices = useLivePrices();
  const service = withPrices(printed, prices);
  const allServices = printedServices.map((s) => withPrices(s, prices));
  const defaultOption: PriceOption | undefined =
    service.priceOptions.find((o) => o.durationMinutes === 90) ??
    service.priceOptions[0];

  const [selectedOptionId, setSelectedOptionId] = useState<number | undefined>(
    defaultOption?.id
  );

  const selectedOption =
    service.priceOptions.find((o) => o.id === selectedOptionId) ?? defaultOption;

  const related = allServices
    .filter((s) => s.id !== service.id)
    .slice(0, 3);

  return (
    <div className="pd-page tc pd-service-detail">
      {/* Compact Hero + horizontal category quick nav */}
      <section className="tc-hero tc-hero-s">
        <div className="wrap">
          <nav aria-label={service.name} className="crumbs">
            <ol>
              <li>
                <Link href={buildPublicHref(lang, "")}>
                  {viEn(lang, "Trang chủ", "Home")}
                </Link>
              </li>
              <li>
                <Link href={buildPublicHref(lang, "dich-vu")}>
                  {viEn(lang, "Dịch vụ", "Services")}
                </Link>
              </li>
              <li aria-current="page">{service.name}</li>
            </ol>
          </nav>

          <nav className="catnav" aria-label={viEn(lang, "Chuyển nhanh dịch vụ", "Quick treatment switcher")}>
            <span className="catnav-h">
              <Icon name="leaf" />
              <span>{viEn(lang, "Dịch vụ", "Menu")}</span>
            </span>
            <div className="catnav-in">
              {allServices.slice(0, 12).map((item) => {
                const isCurrent = item.id === service.id;
                return (
                  <Link
                    key={item.id}
                    href={item.detailLink}
                    aria-current={isCurrent ? "page" : undefined}
                    className={`shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                      isCurrent
                        ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                        : "border-[var(--dn-stone)] bg-[var(--dn-paper)] text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)]"
                    }`}
                  >
                    {item.name}
                  </Link>
                );
              })}
            </div>
          </nav>
        </div>
      </section>

      <div className="flow">
        {/* Top 2-col Gallery + Duration/Price Selector */}
        <section className="sec dt-top">
          <div className="wrap dt-grid">
            <div className="gl-main-wrap rv-up">
              <div className="dt-gallery">
                <figure className="gl-main">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={service.imageUrl}
                    alt={service.name}
                    className="h-full w-full object-cover"
                  />
                </figure>
              </div>
            </div>

            <div className="dt-info rv-up">
              <p className="dt-lbl uppercase tracking-[0.14em] text-xs font-bold text-[color:var(--dn-clay-600)]">
                {getCategoryLabel(getServiceCategoryBucket(service), lang)}
              </p>
              <h1>{service.name}</h1>
              {service.description && (
                <p className="dt-lead">{service.description}</p>
              )}

              <div className="dt-price-picker">
                <p className="dt-lbl">
                  {viEn(lang, "Chọn thời lượng", "Choose Duration")}
                </p>
                <div
                  className="dt-opts"
                  role="radiogroup"
                  aria-label={viEn(lang, "Chọn thời lượng", "Choose Duration")}
                >
                  {service.priceOptions.map((opt) => {
                    const isSelected = selectedOption?.id === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        role="radio"
                        aria-checked={isSelected}
                        onClick={() => setSelectedOptionId(opt.id)}
                        className={`dt-opt ${isSelected ? "is-selected" : ""}`}
                      >
                        <span>
                          <b>
                            {opt.durationMinutes} {viEn(lang, "phút", "mins")}
                          </b>
                          <em>{formatVnd(opt.price, lang)}&nbsp;₫</em>
                        </span>
                      </button>
                    );
                  })}
                </div>

                <BookingTriggerButton
                  className="btn btn-orange dt-book"
                  serviceId={service.id}
                  optionId={selectedOption?.id}
                  serviceName={service.name}
                  durationMinutes={selectedOption?.durationMinutes}
                >
                  <Icon name="calendar" />
                  <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                </BookingTriggerButton>
              </div>

              <ul className="mt-5 grid gap-2 text-sm text-[color:var(--dn-umber)] sm:grid-cols-2">
                <li className="flex items-center gap-2">
                  <Icon name="price" className="text-[color:var(--dn-clay-600)]" />
                  <span>{viEn(lang, "Giá đã bao gồm tiền tip", "Tips already included")}</span>
                </li>
                <li className="flex items-center gap-2">
                  <Icon name="shuttle" className="text-[color:var(--dn-clay-600)]" />
                  <span>{viEn(lang, "Đưa đón miễn phí 5km (90'+)", "Free 5 km pickup (90'+)")}</span>
                </li>
                <li className="flex items-center gap-2">
                  <Icon name="luggage" className="text-[color:var(--dn-clay-600)]" />
                  <span>{viEn(lang, "Giữ hành lý & phòng tắm miễn phí", "Free luggage & showers")}</span>
                </li>
                <li className="flex items-center gap-2">
                  <Icon name="clock" className="text-[color:var(--dn-clay-600)]" />
                  <span>{viEn(lang, "Mở cửa 7:30 – 19:30 hằng ngày", "Open 7:30 AM – 7:30 PM")}</span>
                </li>
              </ul>

              <div className="dt-quick mt-5">
                <Link href={buildPublicHref(lang, "dich-vu")}>
                  {viEn(lang, "Tất cả dịch vụ", "All Services")}
                </Link>
                <Link href={buildPublicHref(lang, "contact")}>
                  {viEn(lang, "Liên hệ để được tư vấn", "Ask Reception")}
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Detailed CMS treatment guide */}
        <section className="sec sec-alt dt-what dt-what--cms">
          <div className="wrap max-w-4xl">
            <div className="head">
              <p className="kicker">{viEn(lang, "Chi tiết liệu trình", "Treatment Guide")}</p>
              <h2>{service.name}</h2>
            </div>
            <div className="dt-what-txt cms-content rounded-3xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 sm:p-10">
              <div
                className="pd-prose"
                dangerouslySetInnerHTML={{ __html: detailHtml }}
              />
            </div>
          </div>
        </section>

        {/* Related treatments */}
        {related.length > 0 && (
          <section className="sec">
            <div className="wrap">
              <div className="head">
                <p className="kicker">{viEn(lang, "Gợi ý khác", "You May Also Like")}</p>
                <h2>{viEn(lang, "Các liệu trình được yêu thích", "Popular Treatments")}</h2>
              </div>
              <div className="sv-grid">
                {related.map((item) => {
                  const first = item.priceOptions[0];
                  return (
                    <article key={item.id} className="card svc-card">
                      <Link href={item.detailLink} className="card-img block aspect-[4/3] overflow-hidden bg-[var(--dn-linen)]">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={item.imageUrl}
                          alt={item.name}
                          loading="lazy"
                          className="h-full w-full object-cover"
                        />
                      </Link>
                      <div className="card-b flex flex-1 flex-col p-5">
                        <h3>
                          <Link href={item.detailLink}>{item.name}</Link>
                        </h3>
                        {first && (
                          <p className="mt-1 text-sm font-semibold text-[color:var(--dn-clay-600)]">
                            {viEn(lang, "Từ", "From")} {formatVnd(first.price, lang)}₫ ·{" "}
                            {first.durationMinutes}&apos;
                          </p>
                        )}
                        <div className="mt-4 flex items-center justify-between gap-2 pt-3 border-t border-[var(--dn-stone)]">
                          <BookingTriggerButton
                            className="btn btn-orange btn-sm"
                            serviceId={item.id}
                            optionId={first?.id}
                            serviceName={item.name}
                            durationMinutes={first?.durationMinutes}
                          >
                            {viEn(lang, "Đặt lịch", "Book")}
                          </BookingTriggerButton>
                          <Link
                            href={item.detailLink}
                            className="text-sm font-semibold text-[color:var(--dn-cocoa-800)] hover:text-[color:var(--dn-clay-600)]"
                          >
                            {viEn(lang, "Chi tiết", "Details")} →
                          </Link>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          </section>
        )}

        {/* Bottom CTA band */}
        <section className="sec tc-band-sec">
          <div className="wrap">
            <div className="tc-band">
              <div>
                <p className="kicker kicker-l">DANAMA SPA · DA NANG</p>
                <h2>{service.name}</h2>
                <p>
                  {viEn(
                    lang,
                    "Giữ phòng riêng tại 274 Đường 2 Tháng 9, Đà Nẵng — thanh toán trực tiếp tại quầy.",
                    "Reserve your private room at 274 2 Thang 9 Street, Da Nang — pay directly at the spa."
                  )}
                </p>
              </div>
              <div className="tc-band-cta">
                <BookingTriggerButton
                  className="btn btn-orange"
                  serviceId={service.id}
                  optionId={selectedOption?.id}
                  serviceName={service.name}
                  durationMinutes={selectedOption?.durationMinutes}
                >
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
