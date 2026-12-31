"use client";

import React from "react";
import Link from "next/link";
import { BookingTriggerButton } from "@/components/booking/BookingTriggerButton";
import { ConsultationForm } from "@/components/booking/ConsultationForm";
import { ChannelLink } from "@/components/ui/ChannelLink";
import { ChannelBadgeIcon, Icon } from "@/components/ui/Icon";
import {
  MAP_QR_CARD,
  SITE_COMPANY_NAME,
  SITE_SLOGAN,
  getBranches,
  getContactChannels,
} from "@/data/site-config";
import { buildPublicHref, viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export function ContactPageView({ lang }: { lang: LangCode }) {
  const branches = getBranches(lang);
  const channels = getContactChannels(lang);

  return (
    <div className="pd-page tc pd-contact">
      <header className="tc-hero">
        <div className="wrap tc-hero-in tc-hero-full">
          <div className="tc-hero-txt">
            <nav aria-label={viEn(lang, "Liên hệ", "Contact")} className="crumbs">
              <ol>
                <li>
                  <Link href={buildPublicHref(lang, "")}>
                    {viEn(lang, "Trang chủ", "Home")}
                  </Link>
                </li>
                <li aria-current="page">{viEn(lang, "Liên hệ", "Contact")}</li>
              </ol>
            </nav>
            <p className="kicker kicker-l">{SITE_COMPANY_NAME}</p>
            <h1 className="public-page-h1-accent">
              {viEn(lang, "Liên Hệ & Chỉ Đường Danama Spa", "Contact & Visit Danama Spa Da Nang")}
            </h1>
            <p className="tc-lead">{SITE_SLOGAN}</p>
            <p className="tc-lead">
              {viEn(
                lang,
                "Tọa lạc tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng. Liên hệ trực tiếp qua Hotline/Zalo 0935 668 313 hoặc đặt lịch trực tuyến nhanh chóng.",
                "Located at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang. Reach our reception via Hotline/Zalo 0935 668 313 or reserve online."
              )}
            </p>
          </div>
        </div>
      </header>

      <div className="flow">
        {/* Location + Google Maps */}
        <section className="sec">
          <div className="wrap ct-branches">
            {branches.map((branch) => (
              <article key={branch.id} className="ct-br rv-up">
                <div className="ct-map">
                  <iframe
                    src={branch.mapEmbedUrl}
                    title={branch.title}
                    loading="lazy"
                    referrerPolicy="no-referrer-when-downgrade"
                    allowFullScreen
                  />
                </div>
                <div className="ct-br-b">
                  <span className="branch-no inline-block rounded-full bg-[var(--dn-linen)] px-3 py-1 text-xs font-bold tracking-wider text-[color:var(--dn-cocoa-800)]">
                    {branch.branchLabel}
                  </span>
                  <h2 className="mt-2 font-serif text-2xl font-semibold text-[color:var(--dn-cocoa-950)]">
                    {branch.title}
                  </h2>
                  <ul className="mt-3 space-y-2 text-sm text-[color:var(--dn-umber)]">
                    <li className="flex items-start gap-2.5">
                      <Icon name="pin" className="mt-0.5 text-[color:var(--dn-clay-600)]" />
                      <a href={branch.mapUrl} target="_blank" rel="noopener noreferrer" className="hover:text-[color:var(--dn-clay-600)]">
                        {branch.address}
                      </a>
                    </li>
                    <li className="flex items-start gap-2.5">
                      <Icon name="clock" className="mt-0.5 text-[color:var(--dn-clay-600)]" />
                      <span>{branch.hours}</span>
                    </li>
                    <li className="flex items-start gap-2.5">
                      <Icon name="phone" className="mt-0.5 text-[color:var(--dn-clay-600)]" />
                      <a href={branch.telHref} className="font-semibold text-[color:var(--dn-cocoa-950)] hover:text-[color:var(--dn-clay-600)]">
                        {branch.hotline}
                      </a>
                    </li>
                    <li className="flex items-start gap-2.5">
                      <Icon name="pin" className="mt-0.5 text-[color:var(--dn-clay-600)]" />
                      <span>
                        <strong className="text-[color:var(--dn-cocoa-950)]">
                          DANAMA Massage &amp; Wellness
                        </strong>{" "}
                        · 26WF+43 Hòa Cường, Đà Nẵng
                      </span>
                    </li>
                  </ul>

                  <div className="branch-cta mt-5 flex flex-wrap gap-2.5 pt-4 border-t border-[var(--dn-stone)]">
                    <BookingTriggerButton className="btn btn-orange btn-sm">
                      <Icon name="calendar" />
                      <span>{viEn(lang, "Đặt lịch ngay", "Book Appointment")}</span>
                    </BookingTriggerButton>
                    <a
                      href={branch.mapUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-line btn-sm"
                    >
                      <Icon name="pin" />
                      <span>{viEn(lang, "Mở Google Maps", "Open Google Maps")}</span>
                    </a>
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* Direct Messaging Channels */}
        <section className="sec sec-alt">
          <div className="wrap">
            <div className="head">
              <p className="kicker">
                {viEn(lang, "Kênh hỗ trợ trực tiếp · 7:30 – 19:30", "Direct Reception · 7:30 – 19:30")}
              </p>
              <h2>{viEn(lang, "Nhắn tin trực tiếp cho lễ tân", "Message Our Front Desk")}</h2>
              <p>
                {viEn(lang, "Chọn ứng dụng bạn đang dùng.", "Pick the app you already use.")}
              </p>
            </div>

            <div className="ct-ch grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {channels.map((ch) => (
                  <ChannelLink
                    key={ch.key}
                    channel={ch}
                    lang={lang}
                    className="ct-ch-i text-left flex items-center gap-4 rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-4 transition hover:-translate-y-0.5 hover:border-[var(--dn-clay-600)] hover:shadow-md"
                  >
                    <ChannelBadgeIcon channel={ch.key} size={46} />
                    <div className="min-w-0">
                      <div className="font-semibold text-[color:var(--dn-cocoa-950)]">{ch.label}</div>
                      <div className="truncate text-sm text-[color:var(--dn-umber)]">{ch.subtitle}</div>
                    </div>
                  </ChannelLink>
              ))}
            </div>

            {/* QR Codes Anchor */}
            <div id="qr-codes" className="mt-10 scroll-mt-32">
              <h3 className="mb-4 text-center font-serif text-2xl font-semibold text-[color:var(--dn-cocoa-950)]">
                {viEn(lang, "Quét mã QR kết nối nhanh", "Scan QR Codes to Connect")}
              </h3>
              <div className="flex flex-wrap justify-center gap-4 [&>:not(dialog)]:w-[calc(50%-8px)] sm:[&>:not(dialog)]:w-44">
                {channels.filter((ch) => ch.qr).map((ch) => (
                  <ChannelLink
                    key={ch.key}
                    channel={ch}
                    lang={lang}
                    className="flex flex-col items-center rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-3 text-center transition hover:border-[var(--dn-clay-600)] sm:p-5"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={ch.qr}
                      alt=""
                      loading="lazy"
                      className="aspect-square w-full max-w-40 rounded-xl border border-[var(--dn-stone)] object-contain bg-white p-1.5"
                    />
                    <span className="mt-3 text-sm font-semibold text-[color:var(--dn-cocoa-950)]">{ch.label.split(" ")[0]}</span>
                  </ChannelLink>
                ))}
                {[MAP_QR_CARD].map((qr) => (
                    <a
                      key={qr.label}
                      href={qr.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex flex-col items-center rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-3 text-center transition hover:border-[var(--dn-clay-600)] sm:p-5"
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={qr.imageUrl}
                        alt={qr.label}
                        loading="lazy"
                        className="aspect-square w-full max-w-40 rounded-xl border border-[var(--dn-stone)] object-contain bg-white p-1.5"
                      />
                      <span className="mt-3 text-sm font-semibold text-[color:var(--dn-cocoa-950)]">
                        {qr.label}
                      </span>
                    </a>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Consultation Form */}
        <section className="sec">
          <div className="wrap">
            <div className="ct-message">
              <aside className="ct-message-visual">
                <div className="ct-message-copy">
                  <p className="kicker kicker-l">
                    {viEn(lang, "Yêu cầu gọi lại", "Callback & Inquiry")}
                  </p>
                  <h2>
                    {viEn(
                      lang,
                      "Gửi yêu cầu tư vấn hoặc đặt đoàn",
                      "Send an Inquiry or Group Request"
                    )}
                  </h2>
                  <p>
                    {viEn(
                      lang,
                      "Đặt phòng riêng cho cặp đôi, nhóm bạn hoặc cần tư vấn chọn gói tại 274 Đường 2 Tháng 9 — lễ tân DANAMA Massage & Wellness sẽ liên hệ ngay.",
                      "Booking for couples, groups, or need help picking a treatment at 274 2 Thang 9 Street? Leave your details and our reception will reach right out."
                    )}
                  </p>
                </div>
                <figure className="ct-message-photo overflow-hidden rounded-2xl">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/images/danama/danama_arch_lounge.jpg"
                    alt="DANAMA Massage & Wellness Reception"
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
