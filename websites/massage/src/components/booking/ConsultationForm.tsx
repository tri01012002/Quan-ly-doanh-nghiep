"use client";

import React, { useEffect, useRef, useState } from "react";
import { ConsentField } from "@/components/booking/ConsentField";
import { BOOKING_TEXTS } from "@/data/booking-texts";
import { ApiError, publicApi } from "@/lib/api-client";
import { formExtras, makeKeeper } from "@/lib/form-extras";
import { phrase } from "@/lib/i18n";
import type { ConsultationPayload, LangCode } from "@/types/spa";

const COUNTRY_CODES: Array<[string, string]> = [
  ["VN", "+84"],
  ["KR", "+82"],
  ["CN", "+86"],
  ["JP", "+81"],
  ["RU", "+7"],
  ["US", "+1"],
  ["AU", "+61"],
  ["UK", "+44"],
  ["SG", "+65"],
  ["TH", "+66"],
];

const CONTACT_METHODS: Array<{
  value: ConsultationPayload["contactMethod"];
  labelEn: string;
  labelVi: string;
}> = [
  { value: "call", labelEn: "Call", labelVi: "Gọi điện" },
  { value: "zalo", labelEn: "Zalo", labelVi: "Zalo" },
  { value: "whatsapp", labelEn: "WhatsApp", labelVi: "WhatsApp" },
  { value: "kakao", labelEn: "KakaoTalk", labelVi: "KakaoTalk" },
  { value: "line", labelEn: "Line", labelVi: "Line" },
  { value: "wechat", labelEn: "WeChat", labelVi: "WeChat" },
];

const E164_REGEX = /^\+[1-9]\d{7,14}$/;

export function ConsultationForm({ lang }: { lang: LangCode }) {
  const [status, setStatus] = useState<
    "idle" | "name-error" | "phone-error" | "consent-error" | "sending" | "success" | "error" | "too-many"
  >("idle");
  const [contactMethod, setContactMethod] =
    useState<ConsultationPayload["contactMethod"]>("call");
  const nameRef = useRef<HTMLInputElement>(null);
  const phoneRef = useRef<HTMLInputElement>(null);
  const honeypotRef = useRef<HTMLInputElement>(null);
  const [consent, setConsent] = useState(false);
  const [keeper] = useState(() => makeKeeper("tuvan"));
  const openedAt = useRef(0);
  useEffect(() => {
    openedAt.current = Date.now();
  }, []);
  const text = BOOKING_TEXTS[lang];

  const p = (en: string, vi?: string) => phrase(lang, en, vi);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (status === "sending") return;

    const formData = new FormData(e.currentTarget);
    const fullName = String(formData.get("fullName") || "").trim();
    if (!fullName) {
      setStatus("name-error");
      nameRef.current?.focus();
      return;
    }

    const countryCode = String(formData.get("countryCode") || "+84");
    const national = String(formData.get("phone") || "")
      .replace(/\D/g, "")
      .replace(/^0+/, "");
    const phone = `${countryCode}${national}`;
    if (!E164_REGEX.test(phone)) {
      setStatus("phone-error");
      phoneRef.current?.focus();
      return;
    }

    const note = String(formData.get("note") || "").trim();

    if (!consent) {
      setStatus("consent-error");
      return;
    }

    setStatus("sending");
    const details = { fullName, phone, contactMethod, branch: "274" as const, note: note || undefined, langCode: lang };
    try {
      await publicApi.createConsultation(
        { ...details, ...formExtras(openedAt.current, consent, honeypotRef.current?.value ?? "") },
        keeper.keyFor(details)
      );
      setStatus("success");
    } catch (problem) {
      const known = problem instanceof ApiError ? problem : null;
      if (known?.fields.phone) {
        setStatus("phone-error");
        phoneRef.current?.focus();
      } else {
        setStatus(known?.code === "too_many_forms" ? "too-many" : "error");
      }
    }
  };

  if (status === "success") {
    return (
      <div
        className="flex min-h-[360px] flex-col items-center justify-center rounded-[22px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-8 text-center shadow-sm"
        role="status"
        aria-live="polite"
      >
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]">
          <svg
            viewBox="0 0 24 24"
            className="h-7 w-7"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <h3 className="font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-cocoa-950)] sm:text-3xl">
          {p(
            "Your request has been received. Danama Spa will be in touch soon.",
            "Danama Spa đã nhận được yêu cầu và sẽ sớm liên hệ với bạn."
          )}
        </h3>
        <p className="mt-2 text-sm text-[color:var(--dn-umber)]">
          {lang === "vi"
            ? "DANAMA Massage & Wellness · 274 Đường 2 Tháng 9, Đà Nẵng · Hotline 0935 668 313"
            : "DANAMA Massage & Wellness · 274 2 Thang 9 Street, Da Nang · Hotline 0935 668 313"}
        </p>
        <button
          type="button"
          onClick={() => setStatus("idle")}
          className="mt-6 inline-flex items-center justify-center rounded-full border border-[var(--dn-cocoa-950)] px-5 py-2.5 text-xs font-semibold text-[color:var(--dn-cocoa-950)] transition hover:bg-[var(--dn-linen)]"
        >
          {lang === "vi" ? "Gửi thêm yêu cầu khác" : "Send another request"}
        </button>
      </div>
    );
  }

  const nameError = status === "name-error";
  const phoneError = status === "phone-error";

  return (
    <form
      className="home-consultation-form flex h-full flex-col justify-between gap-5 rounded-[22px] border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-6 shadow-sm sm:p-8"
      onSubmit={handleSubmit}
      noValidate
      aria-label={p("Leave your contact details", "Để lại thông tin liên hệ")}
    >
      <div className="space-y-5">
        <div className="border-b border-[var(--dn-stone)] pb-4">
          <h3 className="font-[family-name:var(--f-disp)] text-2xl font-bold leading-tight text-[color:var(--dn-cocoa-950)] sm:text-3xl">
            {p("Leave your contact details", "Để lại thông tin liên hệ")}
          </h3>
          <p className="mt-1 text-xs font-medium text-[color:var(--dn-muted)] sm:text-sm">
            {p(
              "Just 20 seconds · No account needed · 274 2 Thang 9 Street (7:30 – 19:30)",
              "Chỉ mất 20 giây · Không cần đăng ký · 274 Đường 2 Tháng 9 (7:30 – 19:30)"
            )}
          </p>
        </div>

        {/* Name & Phone */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="consult-full-name"
              className="text-xs font-semibold uppercase tracking-[0.08em] text-[color:var(--dn-cocoa-950)]"
            >
              {p("Full name", "Họ tên")} <span className="text-red-600">*</span>
            </label>
            <div className="relative flex items-center">
              <svg
                className="pointer-events-none absolute left-3.5 h-4 w-4 text-[color:var(--dn-muted)]"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <circle cx="12" cy="8" r="4" />
                <path d="M4 21a8 8 0 0 1 16 0" />
              </svg>
              <input
                id="consult-full-name"
                ref={nameRef}
                name="fullName"
                type="text"
                autoComplete="name"
                maxLength={120}
                placeholder={p("Your name", "Tên của bạn")}
                aria-invalid={nameError}
                aria-describedby={nameError ? "home-contact-name-error" : undefined}
                onChange={() => nameError && setStatus("idle")}
                required
                className={`h-11 w-full rounded-xl border bg-white pl-10 pr-3.5 text-sm text-[color:var(--dn-cocoa-950)] outline-none transition placeholder:text-[color:var(--dn-muted)]/70 focus:border-[var(--dn-cocoa-950)] ${
                  nameError ? "border-red-500" : "border-[var(--dn-stone)]"
                }`}
              />
            </div>
            {nameError && (
              <span className="text-xs font-medium text-red-600" id="home-contact-name-error">
                {p("Please enter your name.", "Vui lòng nhập họ tên.")}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="consult-phone"
              className="text-xs font-semibold uppercase tracking-[0.08em] text-[color:var(--dn-cocoa-950)]"
            >
              {p("Phone number", "Số điện thoại")} <span className="text-red-600">*</span>
            </label>
            <div className="flex items-stretch gap-2">
              <select
                name="countryCode"
                aria-label={p("Country code", "Mã quốc gia")}
                defaultValue="+84"
                className="h-11 shrink-0 rounded-xl border border-[var(--dn-stone)] bg-white px-2.5 text-xs font-semibold text-[color:var(--dn-cocoa-950)] outline-none transition focus:border-[var(--dn-cocoa-950)]"
              >
                {COUNTRY_CODES.map(([iso, dial]) => (
                  <option key={iso} value={dial}>
                    {iso} {dial}
                  </option>
                ))}
              </select>
              <div className="relative flex min-w-0 flex-1 items-center">
                <svg
                  className="pointer-events-none absolute left-3 h-4 w-4 text-[color:var(--dn-muted)]"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
                </svg>
                <input
                  id="consult-phone"
                  ref={phoneRef}
                  name="phone"
                  type="tel"
                  autoComplete="tel-national"
                  inputMode="tel"
                  maxLength={20}
                  placeholder={p("Phone number", "Số điện thoại")}
                  aria-invalid={phoneError}
                  aria-describedby={phoneError ? "home-contact-phone-error" : undefined}
                  onChange={() => phoneError && setStatus("idle")}
                  required
                  className={`h-11 w-full min-w-0 rounded-xl border bg-white pl-9 pr-3 text-sm text-[color:var(--dn-cocoa-950)] outline-none transition placeholder:text-[color:var(--dn-muted)]/70 focus:border-[var(--dn-cocoa-950)] ${
                    phoneError ? "border-red-500" : "border-[var(--dn-stone)]"
                  }`}
                />
              </div>
            </div>
            {phoneError && (
              <span className="text-xs font-medium text-red-600" id="home-contact-phone-error">
                {p("Please enter a valid phone number.", "Vui lòng nhập số điện thoại hợp lệ.")}
              </span>
            )}
          </div>
        </div>

        {/* Preferred contact method pill buttons */}
        <fieldset className="m-0 border-0 p-0">
          <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.08em] text-[color:var(--dn-cocoa-950)]">
            {p("Contact me via", "Liên hệ tôi qua")}
          </legend>
          <div className="flex flex-wrap gap-2">
            {CONTACT_METHODS.map((method) => {
              const active = contactMethod === method.value;
              return (
                <button
                  key={method.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setContactMethod(method.value)}
                  className={`cursor-pointer rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                    active
                      ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)] shadow-sm"
                      : "border-[var(--dn-stone)] bg-white text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)] hover:bg-[var(--dn-linen)]"
                  }`}
                >
                  {lang === "vi" ? method.labelVi : p(method.labelEn, method.labelVi)}
                </button>
              );
            })}
          </div>
        </fieldset>

        {/* Note */}
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="consult-note"
            className="text-xs font-semibold uppercase tracking-[0.08em] text-[color:var(--dn-cocoa-950)]"
          >
            {p("Message", "Lời nhắn")}
          </label>
          <textarea
            id="consult-note"
            name="note"
            rows={3}
            maxLength={500}
            placeholder={p(
              "Example: 2 guests, interested in a foot massage around 5:00 PM.",
              "Ví dụ: 2 người, muốn thư giãn chân hoặc massage body khoảng 17:00."
            )}
            className="w-full resize-y rounded-xl border border-[var(--dn-stone)] bg-white px-3.5 py-2.5 text-sm leading-relaxed text-[color:var(--dn-cocoa-950)] outline-none transition placeholder:text-[color:var(--dn-muted)]/70 focus:border-[var(--dn-cocoa-950)]"
          />
        </div>
      </div>

      <div className="space-y-3 pt-1">
        <ConsentField
          lang={lang}
          checked={consent}
          invalid={status === "consent-error"}
          honeypotRef={honeypotRef}
          onChange={(value) => {
            setConsent(value);
            if (status === "consent-error") setStatus("idle");
          }}
        />

        {(status === "error" || status === "too-many") && (
          <p className="text-xs font-semibold text-red-600" role="alert" aria-live="polite">
            {status === "too-many" ? text.tooMany : text.offline}
          </p>
        )}

        <button
          className="flex h-12 w-full cursor-pointer items-center justify-center gap-2 rounded-full bg-[var(--dn-cocoa-950)] px-6 text-sm font-semibold text-[color:var(--dn-ivory)] shadow-sm transition hover:bg-[var(--dn-cocoa-900)] disabled:cursor-not-allowed disabled:opacity-60"
          type="submit"
          disabled={status === "sending"}
          aria-busy={status === "sending"}
        >
          <span>
            {status === "sending"
              ? p("Sending…", "Đang gửi…")
              : p("Send details", "Gửi thông tin")}
          </span>
          <svg
            className="h-4 w-4"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M5 12h14M13 6l6 6-6 6" />
          </svg>
        </button>
      </div>
    </form>
  );
}
