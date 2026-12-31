"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { Icon } from "@/components/ui/Icon";
import {
  ABOUT_COMMUNITY_IMAGE,
  ABOUT_CORE_VALUES_IMAGE,
  ABOUT_GALLERY_IMAGES,
  ABOUT_HERO_IMAGE,
  getAboutContent,
} from "@/data/about-content";
import { getBranches } from "@/data/site-config";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function AboutPageView({ lang }: { lang: LangCode }) {
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const content = getAboutContent(lang);
  const branches = getBranches(lang);

  return (
    <div className="pd-page tc pd-about-page">
      {/* Dark arch editorial hero */}
      <section className="ab-hero">
        <div className="wrap">
          <nav aria-label={viEn(lang, "Giới thiệu", "About")} className="crumbs">
            <ol>
              <li>
                <Link href={buildPublicHref(lang, "")}>
                  {viEn(lang, "Trang chủ", "Home")}
                </Link>
              </li>
              <li aria-current="page">{viEn(lang, "Giới thiệu", "About")}</li>
            </ol>
          </nav>

          <div className="ab-hero-in">
            <div className="ab-hero-txt rv-up">
              <p className="kicker kicker-l">{content.eyebrow}</p>
              <h1>{content.title}</h1>
              <div className="ab-hero-copy">
                <p>{content.lead}</p>
              </div>
              <div className="mt-6 flex flex-wrap gap-3">
                <BookingTriggerButton className="btn btn-orange">
                  <Icon name="calendar" />
                  <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                </BookingTriggerButton>
                <Link
                  href={buildPublicHref(lang, "price-list")}
                  className="btn btn-ghost"
                >
                  {viEn(lang, "Xem bảng giá", "View Price List")}
                  <Icon name="arrowRight" />
                </Link>
              </div>
              <dl className="ab-stats mt-8">
                {content.stats.map((st, idx) => (
                  <div key={idx}>
                    <dt>{st.value}</dt>
                    <dd>{st.label}</dd>
                  </div>
                ))}
              </dl>
            </div>

            <figure className="ab-hero-img rv-up">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={ABOUT_HERO_IMAGE}
                alt={content.title}
                width={960}
                height={1200}
              />
            </figure>
          </div>
        </div>
      </section>

      <div className="flow">
        {/* Danama Spa location */}
        <section className="sec">
          <div className="wrap">
            <div className="head">
              <p className="kicker">
                {viEn(lang, "Địa chỉ Danama Spa Đà Nẵng", "Danama Spa Location")}
              </p>
              <h2>{viEn(lang, "Không gian yên tĩnh giữa trung tâm Đà Nẵng", "A Quiet Sanctuary in Da Nang")}</h2>
              <p>
                {viEn(
                  lang,
                  "Tọa lạc tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng — mở cửa mỗi ngày từ 7:30 đến 19:30.",
                  "Located at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang — open daily 7:30 AM to 7:30 PM."
                )}
              </p>
            </div>

            <div className="ab-br">
              {branches.map((branch) => (
                <article key={branch.id} className="ab-br-c">
                  <div className="ab-br-img">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={branch.image} alt={branch.title} loading="lazy" />
                  </div>
                  <div className="ab-br-b">
                    <span className="branch-no">{branch.branchLabel}</span>
                    <h3>{branch.title}</h3>
                    {branch.ratingText && (
                      <p className="ab-br-rate">
                        <Icon name="star" />
                        <strong>{branch.ratingText}</strong> · {branch.reviewCountText}
                      </p>
                    )}
                    <p>{branch.address}</p>
                    <p>{branch.hours}</p>
                    <div className="ab-br-cta">
                      <BookingTriggerButton className="btn btn-orange btn-sm">
                        <Icon name="calendar" />
                        <span>{viEn(lang, "Đặt lịch", "Book Now")}</span>
                      </BookingTriggerButton>
                      <a
                        href={branch.mapUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-line btn-sm"
                      >
                        <Icon name="pin" />
                        <span>{viEn(lang, "Chỉ đường", "Directions")}</span>
                      </a>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Ingredients & Traveler Care */}
        <section className="sec sec-alt">
          <div className="wrap">
            <div className="head gm-reveal">
              <p className="kicker">
                {viEn(lang, "Nguyên liệu & Tiêu chuẩn", "Botanicals & Standards")}
              </p>
              <h2>
                {viEn(
                  lang,
                  "Vì sao du khách chọn Danama Spa",
                  "What Sets Danama Spa Apart"
                )}
              </h2>
            </div>

            <ul className="ab-why">
              {content.ingredients.map((item, idx) => (
                <li key={idx}>
                  <span className="ab-why-ic" aria-hidden="true">
                    <Icon name={item.icon} />
                  </span>
                  <h3>{item.title}</h3>
                  <p>{item.body}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Dark commitment vows */}
        <section className="sec sec-dark ab-vow-sec">
          <div className="wrap">
            <div className="head gm-reveal">
              <p className="kicker">{viEn(lang, "Lời cam kết", "Our Promise")}</p>
              <h2>{viEn(lang, "Điều Danama Spa theo đuổi", "What We Stand By")}</h2>
            </div>

            <div className="ab-vow">
              {content.vows.map((vow, idx) => (
                <blockquote key={idx} className="gm-reveal">
                  <p className="ab-vow-k">{vow.title}</p>
                  <p>{vow.body}</p>
                </blockquote>
              ))}
            </div>
          </div>
        </section>

        {/* Core values + image */}
        <section className="sec">
          <div className="wrap">
            <div className="head">
              <p className="kicker">{viEn(lang, "Giá trị cốt lõi", "Core Values")}</p>
              <h2>
                {viEn(
                  lang,
                  "Bốn nguyên tắc trong từng buổi trị liệu",
                  "Four Principles Behind Every Session"
                )}
              </h2>
            </div>

            <div className="ab-core">
              <div className="ab-core-col">
                {content.coreValues.map((val, idx) => (
                  <article key={idx} className="ab-core-v gm-reveal">
                    <h3>{val.title}</h3>
                    <p>{val.body}</p>
                  </article>
                ))}
              </div>
              <figure className="ab-core-img">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={ABOUT_CORE_VALUES_IMAGE}
                  alt={viEn(lang, "Kỹ thuật viên Danama Spa Đà Nẵng", "Danama Spa Da Nang therapy")}
                  loading="lazy"
                />
              </figure>
            </div>
          </div>
        </section>

        {/* Space photo mosaic with interactive lightbox */}
        <section className="sec sec-alt">
          <div className="wrap">
            <div className="head">
              <p className="kicker">{viEn(lang, "Không gian spa", "Sanctuary Gallery")}</p>
              <h2>
                {viEn(lang, "Phòng trị liệu riêng tư & ấm cúng", "Quiet Private Suites & Lounges")}
              </h2>
            </div>

            <div className="mosaic">
              {ABOUT_GALLERY_IMAGES.map((src, idx) => (
                <button
                  key={src}
                  type="button"
                  onClick={() => setLightboxIdx(idx)}
                  className="group relative overflow-hidden rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-linen)] text-left"
                  aria-label={`${viEn(lang, "Xem ảnh không gian", "View sanctuary photo")} ${idx + 1}`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={src}
                    alt={`${viEn(lang, "Không gian Danama Spa Đà Nẵng", "Danama Spa Da Nang interior")} ${idx + 1}`}
                    loading="lazy"
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                  />
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Community & Sustainability */}
        <section className="sec">
          <div className="wrap">
            <div className="ab-cp">
              <article className="ab-cp-c gm-reveal">
                <p className="kicker kicker-l">
                  {viEn(lang, "Cộng đồng & Môi trường", "Community & Eco Care")}
                </p>
                <h2>
                  {viEn(
                    lang,
                    "Trách nhiệm với thiên nhiên Đà Nẵng",
                    "Caring for Da Nang's Coastline"
                  )}
                </h2>
                <ul className="ab-com-list mt-4 space-y-2">
                  {content.communityBullets.map((line, idx) => (
                    <li key={idx}>{line}</li>
                  ))}
                </ul>
              </article>

              <figure className="ab-cp-img overflow-hidden rounded-3xl">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={ABOUT_COMMUNITY_IMAGE}
                  alt={viEn(lang, "Hoạt động cộng đồng Danama Spa", "Danama Spa community")}
                  loading="lazy"
                  className="h-full w-full object-cover"
                />
              </figure>
            </div>
          </div>
        </section>

        {/* Bottom CTA band */}
        <section className="sec tc-band-sec">
          <div className="wrap">
            <div className="tc-band gm-reveal">
              <div>
                <p className="kicker kicker-l">
                  {viEn(lang, "Đặt lịch trước để giữ phòng riêng", "Reserve Your Private Suite")}
                </p>
                <h2>
                  {viEn(
                    lang,
                    "Sẵn sàng thư giãn tại Danama Spa?",
                    "Ready to Unwind at Danama Spa?"
                  )}
                </h2>
                <p>
                  {viEn(
                    lang,
                    "Giữ hành lý miễn phí, phòng tắm riêng và xe đưa đón miễn phí trong 5km cho liệu trình từ 90 phút (1 khách 1 chiều, từ 2 khách 2 chiều).",
                    "Free luggage storage, private showers, and free 5 km transfer for 90+ minute sessions (1 guest one way, 2+ guests both ways)."
                  )}
                </p>
              </div>
              <div className="tc-band-cta">
                <BookingTriggerButton className="btn btn-orange">
                  <Icon name="calendar" />
                  <span>{viEn(lang, "Đặt lịch ngay", "Book Now")}</span>
                </BookingTriggerButton>
                <Link
                  href={buildPublicHref(lang, "contact")}
                  className="btn btn-ghost"
                >
                  {viEn(lang, "Liên hệ tư vấn", "Contact Us")}
                </Link>
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Simple Lightbox */}
      {lightboxIdx !== null && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-[130] flex items-center justify-center bg-black/85 p-4 backdrop-blur-sm"
          onClick={() => setLightboxIdx(null)}
        >
          <div
            className="relative max-h-[90vh] max-w-4xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setLightboxIdx(null)}
              aria-label={viEn(lang, "Đóng", "Close")}
              className="absolute -top-11 right-0 inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/15 text-white hover:bg-white/25"
            >
              <Icon name="close" />
            </button>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={ABOUT_GALLERY_IMAGES[lightboxIdx]}
              alt={`Danama Spa ${lightboxIdx + 1}`}
              className="max-h-[82vh] w-auto rounded-2xl object-contain"
            />
            <div className="mt-3 flex items-center justify-between text-sm text-white/80">
              <button
                type="button"
                onClick={() =>
                  setLightboxIdx(
                    (lightboxIdx - 1 + ABOUT_GALLERY_IMAGES.length) %
                      ABOUT_GALLERY_IMAGES.length
                  )
                }
                className="rounded-full border border-white/25 px-4 py-1.5 hover:bg-white/15"
              >
                ← {viEn(lang, "Trước", "Prev")}
              </button>
              <span>
                {lightboxIdx + 1} / {ABOUT_GALLERY_IMAGES.length}
              </span>
              <button
                type="button"
                onClick={() =>
                  setLightboxIdx((lightboxIdx + 1) % ABOUT_GALLERY_IMAGES.length)
                }
                className="rounded-full border border-white/25 px-4 py-1.5 hover:bg-white/15"
              >
                {viEn(lang, "Tiếp", "Next")} →
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
