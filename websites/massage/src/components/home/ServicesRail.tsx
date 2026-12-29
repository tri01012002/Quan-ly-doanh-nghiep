"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import { getServiceCategoryBucket } from "@/data/services";
import { formatVnd } from "@/lib/format";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode, ServiceItem } from "@/types/spa";

function ServiceRailCard({ service, lang }: { service: ServiceItem; lang: LangCode }) {
  const sortedOptions = useMemo(
    () =>
      [...service.priceOptions].sort(
        (a, b) => (a.durationMinutes || 9999) - (b.durationMinutes || 9999)
      ),
    [service.priceOptions]
  );

  const [selectedOptId, setSelectedOptId] = useState(sortedOptions[0]?.id);
  const activeOpt =
    sortedOptions.find((o) => o.id === selectedOptId) ?? sortedOptions[0];

  const categoryLabels: Record<string, string> = {
    massage: "Massage",
    foot: viEn(lang, "Chăm sóc chân", "Foot care"),
    head: viEn(lang, "Gội đầu dưỡng sinh", "Scalp care"),
    face: viEn(lang, "Chăm sóc da mặt", "Facial care"),
    family: viEn(lang, "Mẹ & bé", "Family care"),
    combo: "Combo",
  };

  const bucket = getServiceCategoryBucket(service);

  return (
    <article className="card svc-card" data-category={bucket}>
      <Link className="sc-img" href={service.detailLink} tabIndex={-1} aria-hidden="true">
        <img src={service.imageUrl} alt="" loading="lazy" decoding="async" />
        <span className="sc-price">
          <b>
            {activeOpt ? formatVnd(activeOpt.price, lang) : viEn(lang, "Liên hệ", "Contact")}
            {activeOpt && <small>đ</small>}
          </b>
          <i>
            {activeOpt?.durationMinutes
              ? `${activeOpt.durationMinutes} ${viEn(lang, "phút", "min")}`
              : ""}
            {activeOpt ? ` · ${viEn(lang, "đã gồm tip", "tip included")}` : ""}
          </i>
        </span>
      </Link>

      <div className="card-b">
        <p className="sc-cat">{categoryLabels[bucket] ?? "Massage"}</p>
        <h3>
          <Link href={service.detailLink}>{service.name}</Link>
        </h3>
        <p className="card-desc">{service.description}</p>

        <div
          className="sc-durs"
          role="group"
          aria-label={viEn(lang, "Chọn thời lượng", "Choose duration")}
        >
          {sortedOptions.length > 1 ? (
            sortedOptions.slice(0, 3).map((opt) => (
              <button
                key={opt.id}
                type="button"
                className="dur"
                aria-pressed={opt.id === activeOpt?.id}
                onClick={() => setSelectedOptId(opt.id)}
              >
                {opt.durationMinutes
                  ? `${opt.durationMinutes} ${viEn(lang, "phút", "min")}`
                  : opt.code}
              </button>
            ))
          ) : activeOpt ? (
            <span className="dur-one">
              {activeOpt.durationMinutes
                ? `${activeOpt.durationMinutes} ${viEn(lang, "phút", "min")}`
                : activeOpt.code}
            </span>
          ) : null}
        </div>

        <div className="sc-cta">
          <BookingTriggerButton
            className="btn btn-orange sc-book"
            serviceId={service.id}
            optionId={activeOpt?.id}
            serviceName={service.name}
            durationMinutes={activeOpt?.durationMinutes}
          >
            <Icon name="calendar" />
            {viEn(lang, "Đặt lịch", "Book now")}
          </BookingTriggerButton>
          <Link className="sc-more" href={service.detailLink}>
            {viEn(lang, "Chi tiết", "Details")} <Icon name="arrowLong" />
          </Link>
        </div>
      </div>
    </article>
  );
}

export function ServicesRail({
  services,
  lang,
}: {
  services: ServiceItem[];
  lang: LangCode;
}) {
  const [activeTab, setActiveTab] = useState("all");
  const railRef = useRef<HTMLDivElement>(null);
  const trackBarRef = useRef<HTMLDivElement>(null);
  const [scrollState, setScrollState] = useState({
    canScroll: false,
    canPrevious: false,
    canNext: false,
    thumbWidth: 36,
    thumbOffset: 0,
  });

  const tabs = [
    { id: "all", label: viEn(lang, "Tất cả", "All") },
    { id: "massage", label: "Massage" },
    { id: "foot", label: viEn(lang, "Chăm sóc chân", "Foot care") },
    { id: "head", label: viEn(lang, "Gội đầu dưỡng sinh", "Hair wash") },
    { id: "face", label: viEn(lang, "Chăm sóc da mặt", "Facial care") },
    { id: "family", label: viEn(lang, "Mẹ & bé", "Family") },
  ];

  const nonComboServices = useMemo(
    () => services.filter((s) => getServiceCategoryBucket(s) !== "combo"),
    [services]
  );

  const visibleServices = useMemo(() => {
    if (activeTab === "all") return nonComboServices.slice(0, 8);
    return nonComboServices
      .filter((s) => getServiceCategoryBucket(s) === activeTab)
      .slice(0, 8);
  }, [nonComboServices, activeTab]);

  useEffect(() => {
    const rail = railRef.current;
    if (!rail) return;
    let raf = 0;
    const sync = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const maxScroll = Math.max(0, rail.scrollWidth - rail.clientWidth);
        const barW = trackBarRef.current?.clientWidth ?? 120;
        const thumbW = Math.max(
          16,
          barW * Math.min(rail.scrollWidth > 0 ? rail.clientWidth / rail.scrollWidth : 1, 1)
        );
        const offset = maxScroll > 0 ? (rail.scrollLeft / maxScroll) * Math.max(0, barW - thumbW) : 0;
        setScrollState({
          canScroll: maxScroll > 2,
          canPrevious: rail.scrollLeft > 2,
          canNext: rail.scrollLeft < maxScroll - 2,
          thumbWidth: thumbW,
          thumbOffset: offset,
        });
      });
    };

    const ro = new ResizeObserver(sync);
    ro.observe(rail);
    rail.addEventListener("scroll", sync, { passive: true });
    window.addEventListener("resize", sync);
    sync();
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      rail.removeEventListener("scroll", sync);
      window.removeEventListener("resize", sync);
    };
  }, [visibleServices.length, activeTab]);

  const scrollByCard = (dir: number) => {
    const rail = railRef.current;
    const card = rail?.querySelector<HTMLElement>(".card");
    if (!rail || !card) return;
    const gap = Number.parseFloat(getComputedStyle(rail).columnGap) || 20;
    rail.scrollBy({ left: dir * (card.offsetWidth + gap), behavior: "smooth" });
  };

  return (
    <>
      <div
        className="tabs"
        role="tablist"
        aria-label={viEn(lang, "Lọc dịch vụ", "Filter services")}
      >
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => {
              setActiveTab(tab.id);
              railRef.current?.scrollTo({ left: 0, behavior: "smooth" });
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        ref={railRef}
        className="svc-grid rail"
        id="home-services-rail"
        data-list="svc"
        data-tab={activeTab}
        tabIndex={0}
        aria-label={viEn(
          lang,
          "Danh sách dịch vụ — vuốt ngang để xem thêm",
          "Treatments — swipe to see more"
        )}
      >
        {visibleServices.map((svc) => (
          <ServiceRailCard key={svc.id} service={svc} lang={lang} />
        ))}
      </div>

      <div className="rail-foot">
        <div
          className="rail-nav"
          data-railnav="svc"
          style={{ visibility: scrollState.canScroll ? "visible" : "hidden" }}
        >
          <button
            type="button"
            className="arrow"
            aria-label={viEn(lang, "Xem dịch vụ trước", "Previous treatments")}
            disabled={!scrollState.canPrevious}
            onClick={() => scrollByCard(-1)}
          >
            <Icon name="arrowLeft" />
          </button>
          <div className="rail-bar" aria-hidden="true" ref={trackBarRef}>
            <span
              style={{
                width: `${scrollState.thumbWidth}px`,
                transform: `translateX(${scrollState.thumbOffset}px)`,
              }}
            />
          </div>
          <button
            type="button"
            className="arrow"
            aria-label={viEn(lang, "Xem dịch vụ tiếp theo", "Next treatments")}
            disabled={!scrollState.canNext}
            onClick={() => scrollByCard(1)}
          >
            <Icon name="arrowRight" />
          </button>
        </div>

        <Link className="more-link" href={buildPublicHref(lang, "dich-vu")}>
          {viEn(lang, "Tất cả dịch vụ", "All treatments")}
          <Icon name="arrowLong" />
        </Link>
      </div>
    </>
  );
}
