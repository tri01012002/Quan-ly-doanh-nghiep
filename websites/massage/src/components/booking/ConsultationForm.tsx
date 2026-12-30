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
  label: string;
}> = [
  { value: "call", label: "Call" },
  { value: "zalo", label: "Zalo" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "kakao", label: "KakaoTalk" },
  { value: "line", label: "Line" },
  { value: "wechat", label: "WeChat" },
];

const BRANCH_OPTIONS: Array<{
  value: ConsultationPayload["branch"];
  copyKey: string;
  vi: string;
}> = [
  { value: "274", copyKey: "274 2 Thang 9 Street", vi: "274 Đường 2 Tháng 9" },
  { value: "unspecified", copyKey: "Not sure yet", vi: "Chưa chọn" },
];

const E164_REGEX = /^\+[1-9]\d{7,14}$/;

export function ConsultationForm({ lang }: { lang: LangCode }) {
  const [status, setStatus] = useState<
    "idle" | "name-error" | "phone-error" | "consent-error" | "sending" | "success" | "error" | "too-many"
  >("idle");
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

    const contactMethod = String(
      formData.get("contactMethod") || "call"
    ) as ConsultationPayload["contactMethod"];
    const branch = String(
      formData.get("branch") || "unspecified"
    ) as ConsultationPayload["branch"];
    const note = String(formData.get("note") || "").trim();

    if (!consent) {
      setStatus("consent-error");
      return;
    }

    setStatus("sending");
    const details = { fullName, phone, contactMethod, branch, note: note || undefined, langCode: lang };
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
      <div className="form form-done home-consultation-done" role="status" aria-live="polite">
        <h3>
          {p(
            "Your request has been received. Danama Spa will be in touch soon.",
            "Danama Spa đã nhận được yêu cầu và sẽ sớm liên hệ với bạn."
          )}
        </h3>
      </div>
    );
  }

  const nameError = status === "name-error";
  const phoneError = status === "phone-error";

  return (
    <form
      className="form home-consultation-form"
      onSubmit={handleSubmit}
      noValidate
      aria-label={p("Leave your contact details", "Để lại thông tin liên hệ")}
    >
      <div className="form-head">
        <h3>{p("Leave your contact details", "Để lại thông tin liên hệ")}</h3>
        <p>{p("Just 20 seconds · No account needed", "Chỉ mất 20 giây · Không cần đăng ký")}</p>
      </div>

      <div className="form-row">
        <label>
          {p("Full name", "Họ tên")} *
          <span className="field">
            <svg className="ico" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="8" r="4" />
              <path d="M4 21a8 8 0 0 1 16 0" />
            </svg>
            <input
              ref={nameRef}
              name="fullName"
              autoComplete="name"
              maxLength={120}
              placeholder={p("Your name", "Tên của bạn")}
              aria-invalid={nameError}
              aria-describedby={nameError ? "home-contact-name-error" : undefined}
              onChange={() => nameError && setStatus("idle")}
              required
            />
          </span>
          {nameError && (
            <span className="home-contact-field-error" id="home-contact-name-error">
              {p("Please enter your name.", "Vui lòng nhập họ tên.")}
            </span>
          )}
        </label>

        <label>
          {p("Phone number", "Số điện thoại")} *
          <span className="phone">
            <select
              name="countryCode"
              aria-label={p("Country code", "Mã quốc gia")}
              defaultValue="+84"
            >
              {COUNTRY_CODES.map(([iso, dial]) => (
                <option key={iso} value={dial}>
                  {iso} {dial}
                </option>
              ))}
            </select>
            <span className="field">
              <svg className="ico" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
              </svg>
              <input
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
              />
            </span>
          </span>
          {phoneError && (
            <span className="home-contact-field-error" id="home-contact-phone-error">
              {p("Please enter a valid phone number.", "Vui lòng nhập số điện thoại hợp lệ.")}
            </span>
          )}
        </label>
      </div>

      <fieldset className="chips">
        <legend>{p("Contact me via", "Liên hệ tôi qua")}</legend>
        {CONTACT_METHODS.map((method, idx) => (
          <label key={method.value} className="chip">
            <input
              type="radio"
              name="contactMethod"
              value={method.value}
              defaultChecked={idx === 0}
            />
            <span>{p(method.label, method.label)}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="chips">
        <legend>{p("Preferred branch", "Cơ sở quan tâm")}</legend>
        {BRANCH_OPTIONS.map((b) => (
          <label key={b.value} className="chip">
            <input
              type="radio"
              name="branch"
              value={b.value}
              defaultChecked={b.value === "unspecified"}
            />
            <span>{p(b.copyKey, b.vi)}</span>
          </label>
        ))}
      </fieldset>

      <label>
        {p("Message", "Lời nhắn")}
        <textarea
          name="note"
          rows={3}
          maxLength={500}
          placeholder={p(
            "Example: 2 guests, interested in a foot massage around 8 PM.",
            "Ví dụ: 2 người, muốn massage chân khoảng 20 giờ tối."
          )}
        />
      </label>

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

      <p className="form-msg" role="alert" aria-live="polite">
        {status === "error" ? text.offline : status === "too-many" ? text.tooMany : ""}
      </p>

      <button
        className="btn btn-block home-contact-submit"
        type="submit"
        disabled={status === "sending"}
        aria-busy={status === "sending"}
      >
        {status === "sending"
          ? p("Sending…", "Đang gửi…")
          : p("Send details", "Gửi thông tin")}
        <svg className="ico" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      </button>

      <p className="form-note">
        {p(
          "Your information will only be used so Danama Spa can contact you about your request.",
          "Thông tin chỉ được dùng để Danama Spa liên hệ tư vấn cho bạn."
        )}{" "}
        <a
          href={lang === "vi" ? "/vi/chinh-sach-bao-mat-thong-tin" : `/${lang === "ko" ? "kr" : lang}/privacy-policy`}
          target="_blank"
          rel="noopener noreferrer"
          style={{ textDecoration: "underline" }}
        >
          {lang === "vi" ? "Chính sách bảo mật" : "Privacy Policy"}
        </a>
      </p>
    </form>
  );
}
