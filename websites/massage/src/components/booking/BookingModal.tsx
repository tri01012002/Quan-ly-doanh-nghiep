"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ConsentField } from "@/components/booking/ConsentField";
import { BOOKING_TEXTS } from "@/data/booking-texts";
import { getBranches } from "@/data/site-config";
import { getServiceCategoryBucket } from "@/data/services";
import { trackEvent } from "@/lib/analytics";
import { ApiError, publicApi } from "@/lib/api-client";
import {
  formatDurationShort,
  formatVnd,
  getScheduleDateRange,
  groupTimes,
  isValidEmail,
  isValidName,
  isValidPhone,
  MAX_BOOKING_SERVICES,
  MAX_GUESTS_PER_ITEM,
  MAX_TOTAL_GUESTS,
} from "@/lib/format";
import { formExtras, makeKeeper } from "@/lib/form-extras";
import { LANG_LOCALE_TAG, t } from "@/lib/i18n";
import { useServices } from "@/lib/live-prices";
import type { Availability, BookingServiceRow, LangCode, ServiceItem } from "@/types/spa";

const DRAFT_KEY = "public_booking_draft_v2";
const showDay = (day: string) => day.split("-").reverse().join("/");

interface BookingModalProps {
  lang: LangCode;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  requestedServiceId?: number | null;
  requestedOptionId?: number | null;
}

type StepKey = "treatments" | "schedule" | "details";

export function BookingModal({
  lang,
  open,
  onOpenChange,
  requestedServiceId,
  requestedOptionId,
}: BookingModalProps) {
  const text = BOOKING_TEXTS[lang];
  const services = useServices(lang);
  const branches = useMemo(() => getBranches(lang), [lang]);
  const dateRange = useMemo(() => getScheduleDateRange(), []);

  const [rows, setRows] = useState<BookingServiceRow[]>([]);
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [expandedServiceId, setExpandedServiceId] = useState<number | null>(null);
  const selectedBranchId = branches[0]?.id ?? null;
  const [scheduleDate, setScheduleDate] = useState<string>("");
  const [scheduleTime, setScheduleTime] = useState<string>("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [showExtraApps, setShowExtraApps] = useState(false);
  const [whatsappId, setWhatsappId] = useState("");
  const [lineId, setLineId] = useState("");
  const [wechatId, setWechatId] = useState("");
  const [notes, setNotes] = useState("");
  const [activeStepOverride, setActiveStepOverride] = useState<StepKey | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [bookingError, setBookingError] = useState("");
  const [submitStage, setSubmitStage] = useState<"idle" | "processing" | "success">("idle");
  const [submitProgress, setSubmitProgress] = useState(0);
  const [bookingCode, setBookingCode] = useState("");
  const [outcome, setOutcome] = useState<{ booked: boolean; when: string } | null>(null);
  const [consent, setConsent] = useState(false);
  const [availability, setAvailability] = useState<Availability | "loading" | "failed" | null>(null);
  const [timesRound, setTimesRound] = useState(0);
  const honeypotRef = useRef<HTMLInputElement>(null);
  const openedAt = useRef(0);
  const [keeper] = useState(() => makeKeeper("massage"));
  const timeGroups = useMemo(
    () => groupTimes(availability && typeof availability === "object" ? availability.times : []),
    [availability]
  );

  // Restore saved draft once
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(DRAFT_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (Date.now() - (parsed.updatedAt ?? 0) > 86_400_000) {
        window.localStorage.removeItem(DRAFT_KEY);
        return;
      }
      if (Array.isArray(parsed.bookingServices) && parsed.bookingServices.length) {
        setRows(parsed.bookingServices.slice(0, MAX_BOOKING_SERVICES));
      }
      if (typeof parsed.scheduleDate === "string" && parsed.scheduleDate >= getScheduleDateRange().min) {
        setScheduleDate(parsed.scheduleDate);
        if (typeof parsed.scheduleTime === "string") setScheduleTime(parsed.scheduleTime);
      }
    } catch {
      // ignore invalid storage
    }
  }, []);

  // Persist draft
  useEffect(() => {
    try {
      window.localStorage.setItem(
        DRAFT_KEY,
        JSON.stringify({
          updatedAt: Date.now(),
          branchId: selectedBranchId ?? undefined,
          bookingServices: rows,
          scheduleDate,
          scheduleTime,
        })
      );
    } catch {
      // ignore quota errors
    }
  }, [rows, selectedBranchId, scheduleDate, scheduleTime]);

  // Apply preselected service/option whenever opened from a service card
  useEffect(() => {
    if (!open) {
      setSubmitStage("idle");
      setSubmitProgress(0);
      setBookingError("");
      setFieldErrors({});
      setOutcome(null);
      return;
    }
    if (!openedAt.current) openedAt.current = Date.now();
    if (requestedServiceId) {
      const target = services.find((s) => s.id === requestedServiceId);
      if (target) {
        const option =
          target.priceOptions.find((o) => o.id === requestedOptionId) ??
          target.priceOptions[0];
        if (option) {
          setRows((prev) => {
            if (prev.some((r) => r.serviceId === target.id && r.optionId === option.id)) {
              return prev;
            }
            return [
              {
                id: `svc-${target.id}-${option.id}`,
                serviceCategoryKey: getServiceCategoryBucket(target),
                serviceId: target.id,
                serviceKey: target.key,
                serviceLabel: target.name,
                optionId: option.id,
                duration: `${option.durationMinutes} min`,
                guests: 1,
              },
              ...prev.slice(0, MAX_BOOKING_SERVICES - 1),
            ];
          });
          setExpandedServiceId(target.id);
        }
      }
    }
  }, [open, requestedServiceId, requestedOptionId, services]);

  // Escape to close
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onOpenChange(false);
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onOpenChange]);

  const categories = useMemo(
    () => [
      { id: "all", label: t(lang, "bookingPopup.allCategories") },
      { id: "massage", label: "Massage" },
      { id: "foot", label: lang === "vi" ? "Chăm sóc chân" : "Foot Care" },
      { id: "head", label: lang === "vi" ? "Gội đầu" : "Head Spa" },
      { id: "face", label: lang === "vi" ? "Da mặt" : "Facial" },
      { id: "family", label: lang === "vi" ? "Mẹ & bé" : "Family" },
      { id: "combo", label: "Combo" },
    ],
    [lang]
  );

  const filteredServices = useMemo(() => {
    if (selectedCategory === "all") return services;
    return services.filter((s) => getServiceCategoryBucket(s) === selectedCategory);
  }, [services, selectedCategory]);

  const upcomingDays = useMemo(() => {
    const [y, m, d] = dateRange.min.split("-").map(Number);
    const locale = LANG_LOCALE_TAG[lang] ?? "en-US";
    return Array.from({ length: 14 }, (_, idx) => {
      const dt = new Date(Date.UTC(y, m - 1, d + idx));
      return {
        value: dt.toISOString().slice(0, 10),
        weekday: new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" }).format(dt),
        dayNumber: new Intl.DateTimeFormat(locale, { day: "2-digit", timeZone: "UTC" }).format(dt),
      };
    });
  }, [dateRange.min, lang]);

  const totalAmount = useMemo(() => {
    return rows.reduce((sum, row) => {
      const svc = services.find((s) => s.id === row.serviceId);
      const opt = svc?.priceOptions.find((o) => o.id === row.optionId);
      return sum + (opt?.price ?? 0) * Math.max(1, row.guests || 1);
    }, 0);
  }, [rows, services]);

  const totalGuests = useMemo(
    () => rows.reduce((sum, r) => sum + Math.max(1, r.guests || 1), 0),
    [rows]
  );

  // The times of the chosen day: free ones from the CRM, or the opening hours to ask for
  const optionIds = rows.map((r) => r.optionId).filter(Boolean).join(",");
  useEffect(() => {
    if (!open || !scheduleDate || !optionIds || totalGuests > MAX_TOTAL_GUESTS) {
      setAvailability(null);
      return;
    }
    const ctrl = new AbortController();
    setAvailability("loading");
    publicApi
      .getAvailability(optionIds.split(",").map(Number), totalGuests, scheduleDate, ctrl.signal)
      .then((res) => {
        setAvailability(res.data);
        setScheduleTime((time) => (res.data.times.includes(time) ? time : ""));
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setAvailability("failed");
      });
    return () => ctrl.abort();
  }, [open, optionIds, totalGuests, scheduleDate, timesRound]);

  const selectedBranch = branches.find((b) => b.id === selectedBranchId) ?? null;

  const hasTreatments = rows.length > 0;
  const hasSchedule = Boolean(scheduleDate && scheduleTime && selectedBranchId);
  const hasDetails = Boolean(fullName.trim() && phone.trim());
  const defaultStep: StepKey = hasTreatments
    ? hasSchedule
      ? "details"
      : "schedule"
    : "treatments";
  const currentStep = activeStepOverride ?? defaultStep;

  const blockingReason = !hasTreatments
    ? t(lang, "bookingPopup.summary.needService")
    : !hasSchedule
    ? t(lang, "bookingPopup.summary.needSchedule")
    : !hasDetails
    ? t(lang, "bookingPopup.summary.needDetails")
    : "";

  const clearContactError = (field: string) => {
    setFieldErrors((previous) => {
      const next = { ...previous };
      delete next[field];
      return next;
    });
    setBookingError("");
  };

  const pickOption = (svc: ServiceItem, optionId: number) => {
    const opt = svc.priceOptions.find((o) => o.id === optionId) ?? svc.priceOptions[0];
    if (!opt) return;
    setRows((prev) => {
      const existing = prev.find((r) => r.serviceId === svc.id && r.optionId === opt.id);
      if (existing) {
        return prev.filter((r) => r.id !== existing.id);
      }
      if (prev.length >= MAX_BOOKING_SERVICES) return prev;
      return [
        ...prev,
        {
          id: `svc-${svc.id}-${opt.id}`,
          serviceCategoryKey: getServiceCategoryBucket(svc),
          serviceId: svc.id,
          serviceKey: svc.key,
          serviceLabel: svc.name,
          optionId: opt.id,
          duration: `${opt.durationMinutes} min`,
          guests: 1,
        },
      ];
    });
  };

  const updateGuests = (rowId: string, delta: number) => {
    setRows((prev) =>
      prev
        .map((r) => {
          if (r.id !== rowId) return r;
          const next = r.guests + delta;
          if (next < 1) return null;
          return { ...r, guests: Math.min(MAX_GUESTS_PER_ITEM, next) };
        })
        .filter((r): r is BookingServiceRow => r !== null)
    );
  };

  const removeRow = (rowId: string) => {
    setRows((prev) => prev.filter((r) => r.id !== rowId));
  };

  const handleSubmit = async () => {
    if (submitStage === "processing") return;
    const errors: Record<string, string> = {};
    if (!selectedBranchId) errors.branch = t(lang, "bookingPopup.errors.branch");
    if (!rows.length) errors.services = t(lang, "bookingPopup.errors.services");
    if (totalGuests > MAX_TOTAL_GUESTS) errors.services = t(lang, "bookingPopup.errors.tooManyGuests");
    if (!scheduleDate) errors.scheduleDate = t(lang, "bookingPopup.errors.scheduleDate");
    if (!scheduleTime) errors.scheduleTime = t(lang, "bookingPopup.errors.scheduleTime");
    if (!isValidName(fullName)) errors.fullName = t(lang, "bookingPopup.errors.invalidName");
    if (!isValidPhone(phone)) errors.phone = t(lang, "bookingPopup.errors.invalidPhone");
    if (email.trim() && !isValidEmail(email)) {
      errors.email = t(lang, "bookingPopup.errors.invalidEmail");
    }
    if (!consent) errors.consent = text.consentNeeded;

    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      setBookingError(t(lang, "bookingPopup.errors.required"));
      if (errors.services) setActiveStepOverride("treatments");
      else if (errors.branch || errors.scheduleDate || errors.scheduleTime)
        setActiveStepOverride("schedule");
      else setActiveStepOverride("details");
      return;
    }

    setBookingError("");
    setSubmitStage("processing");
    setSubmitProgress(25);

    const progressTimer = window.setInterval(() => {
      setSubmitProgress((p) => (p >= 90 ? 90 : Math.min(90, p + 12)));
    }, 180);

    try {
      const details = {
        fullName: fullName.trim(),
        phone: phone.trim(),
        email: email.trim().toLowerCase() || undefined,
        branchId: selectedBranchId ?? undefined,
        whatsappId: whatsappId.trim() || undefined,
        lineId: lineId.trim() || undefined,
        wechatId: wechatId.trim() || undefined,
        note: notes.trim() || undefined,
        langCode: lang,
        scheduledAt: `${scheduleDate}T${scheduleTime}:00+07:00`,
        paymentMethod: "cash" as const,
        items: rows.map((r) => ({
          serviceId: r.serviceId!,
          priceOptionId: r.optionId,
          qty: 1,
          guests: r.guests,
          duration: r.duration,
        })),
      };
      const res = await publicApi.createBooking(
        { ...details, ...formExtras(openedAt.current, consent, honeypotRef.current?.value ?? "") },
        keeper.keyFor(details)
      );
      keeper.forget();
      setOutcome({
        booked: res.data.booked,
        when: `${scheduleTime} · ${showDay(scheduleDate)}`,
      });

      trackEvent("booking_success", {
        booking_item_count: rows.length,
        language: lang,
      });

      window.clearInterval(progressTimer);
      setBookingCode(res.data.bookingCode);
      setSubmitProgress(100);
      setSubmitStage("success");
      setRows([]);
      setScheduleDate("");
      setScheduleTime("");
      setNotes("");
      try {
        window.localStorage.removeItem(DRAFT_KEY);
      } catch {
        // ignore
      }
    } catch (problem) {
      window.clearInterval(progressTimer);
      setSubmitStage("idle");
      setSubmitProgress(0);
      const code = problem instanceof ApiError ? problem.code : "offline";
      if (code === "slot_taken" || code === "bad_time") {
        setScheduleTime("");
        setTimesRound((n) => n + 1);
        setFieldErrors({ scheduleTime: text.timeGone });
        setActiveStepOverride("schedule");
        setBookingError(text.timeGone);
      } else if (problem instanceof ApiError && code === "form_invalid" && (problem.fields.phone || problem.fields.email)) {
        const wrong: Record<string, string> = {};
        if (problem.fields.phone) wrong.phone = t(lang, "bookingPopup.errors.invalidPhone");
        if (problem.fields.email) wrong.email = t(lang, "bookingPopup.errors.invalidEmail");
        setFieldErrors(wrong);
        setActiveStepOverride("details");
        setBookingError(wrong.phone ?? wrong.email);
      } else {
        setBookingError(code === "too_many_forms" ? text.tooMany : text.offline);
      }
    }
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[180] flex items-center justify-center bg-black/65 backdrop-blur-sm sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label={t(lang, "bookingPopup.title")}
      onClick={(e) => {
        if (e.target === e.currentTarget) onOpenChange(false);
      }}
    >
      <div className="pd-booking-modal flex h-[100dvh] max-h-[100dvh] w-screen flex-col overflow-hidden bg-[var(--dn-ivory)] sm:h-[88vh] sm:max-h-[88vh] sm:w-[96vw] sm:max-w-[1160px] sm:rounded-[22px] sm:border sm:border-[var(--dn-stone)] sm:shadow-[0_30px_84px_rgba(27, 61, 46,0.28)]">
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[var(--dn-stone)] bg-[var(--dn-paper)] px-4 py-3 sm:px-6 sm:py-4">
          <div className="flex min-w-0 items-center gap-3">
            <img
              src="/images/brand/logo-danama.png"
              alt="Danama"
              width={110}
              height={38}
              className="hidden h-8 w-auto shrink-0 object-contain sm:block"
            />
            <span className="hidden h-5 w-px bg-[var(--dn-stone)] sm:block" aria-hidden="true" />
            <h2 className="truncate font-[family-name:var(--f-disp)] text-[24px] font-bold text-[color:var(--dn-cocoa-950)] sm:text-[28px]">
              {t(lang, "bookingPopup.title")}
            </h2>
          </div>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            aria-label={t(lang, "bookingPopup.success.close")}
            className="inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-full border border-[var(--dn-stone)] bg-[var(--dn-paper)] text-[color:var(--dn-cocoa-800)] transition hover:bg-[var(--dn-linen)]"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Body */}
        {submitStage === "processing" || submitStage === "success" ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6 py-12 text-center">
            <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-[linear-gradient(135deg,var(--dn-clay-500),var(--dn-clay-700))] text-[color:var(--dn-ivory)] font-bold shadow-lg">
              {submitStage === "success" ? (
                <svg viewBox="0 0 24 24" className="h-8 w-8" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M5 13l4 4L19 7" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" className="h-7 w-7 animate-spin" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="12" cy="12" r="9" opacity="0.25" />
                  <path d="M12 3a9 9 0 0 1 9 9" />
                </svg>
              )}
            </div>
            <h3 className="font-[family-name:var(--f-disp)] text-3xl font-bold text-[color:var(--dn-cocoa-950)]">
              {submitStage === "success"
                ? outcome?.booked ? text.bookedTitle : text.requestTitle
                : t(lang, "bookingPopup.processing.title")}
            </h3>
            <p className="mt-2 max-w-md text-sm text-[color:var(--dn-umber)]">
              {submitStage === "success"
                ? outcome?.booked ? text.bookedText : text.requestText
                : t(lang, "bookingPopup.processing.description")}
            </p>
            {submitStage === "success" && bookingCode && (
              <div className="mt-5 rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] px-6 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-[color:var(--dn-muted)]">{text.code}</p>
                <p className="mt-1 font-mono text-xl font-bold text-[color:var(--dn-clay-600)]">{bookingCode}</p>
                {outcome && <p className="mt-1 text-sm font-semibold text-[color:var(--dn-cocoa-950)]">{outcome.when}</p>}
              </div>
            )}
            {submitStage === "processing" ? (
              <div className="mt-6 w-full max-w-xs">
                <div className="h-2 overflow-hidden rounded-full bg-[var(--dn-stone)]">
                  <div
                    className="h-full bg-[linear-gradient(90deg,var(--dn-cocoa-950),var(--dn-cocoa-500),var(--dn-clay-300))] transition-all duration-200"
                    style={{ width: `${submitProgress}%` }}
                  />
                </div>
                <p className="mt-2 text-xs font-semibold text-[color:var(--dn-clay-700)]">
                  {Math.round(submitProgress)}%
                </p>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => onOpenChange(false)}
                className="mt-7 cursor-pointer rounded-full bg-[linear-gradient(135deg,var(--dn-clay-500),var(--dn-clay-700))] px-8 py-3 text-sm font-semibold text-[color:var(--dn-ivory)] font-bold shadow-md transition hover:brightness-105"
              >
                {t(lang, "bookingPopup.success.close")}
              </button>
            )}
          </div>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              {/* Left 3-Step Flow */}
              <div className="min-w-0 space-y-4 lg:col-span-8">
                {/* Step 1: Treatments */}
                <StepAccordion
                  index={1}
                  title={t(lang, "bookingPopup.steps.treatments")}
                  summary={rows.map((r) => r.serviceLabel).join(" · ")}
                  editLabel={t(lang, "bookingPopup.steps.edit")}
                  isOpen={currentStep === "treatments"}
                  isDone={hasTreatments}
                  isLocked={false}
                  onToggle={() => setActiveStepOverride("treatments")}
                >
                  {rows.length > 0 && (
                    <div className="mb-4">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[color:var(--dn-muted)]">
                        {t(lang, "bookingPopup.spaPackage")}
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {rows.map((row) => {
                          const svc = services.find((s) => s.id === row.serviceId);
                          const opt = svc?.priceOptions.find((o) => o.id === row.optionId);
                          return (
                            <span
                              key={row.id}
                              className="inline-flex items-center gap-2 rounded-full border border-[var(--dn-clay-300)] bg-[var(--dn-linen)] px-3 py-1.5 text-xs font-semibold text-[color:var(--dn-cocoa-800)]"
                            >
                              <span>
                                {row.serviceLabel}
                                {opt ? ` · ${formatDurationShort(opt.durationMinutes, opt.code)}` : ""}
                                {row.guests > 1 ? ` ×${row.guests}` : ""}
                              </span>
                              <button
                                type="button"
                                onClick={() => removeRow(row.id)}
                                className="cursor-pointer rounded-full p-0.5 hover:bg-black/10"
                                aria-label={t(lang, "bookingPopup.removeService")}
                              >
                                ×
                              </button>
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Category filter */}
                  <div className="mb-4 flex flex-wrap gap-2">
                    {categories.map((cat) => (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setSelectedCategory(cat.id)}
                        aria-pressed={selectedCategory === cat.id}
                        className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
                          selectedCategory === cat.id
                            ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-white"
                            : "border-[var(--dn-stone)] bg-white text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-600)]"
                        }`}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>

                  {/* Services accordion list */}
                  <div className="space-y-2.5">
                    {filteredServices.map((svc) => {
                      const isExpanded = expandedServiceId === svc.id;
                      const minPrice = Math.min(...svc.priceOptions.map((o) => o.price));
                      const durationsLabel = svc.priceOptions
                        .map((o) => formatDurationShort(o.durationMinutes, o.code))
                        .join(" – ");
                      const pickedCount = rows.filter((r) => r.serviceId === svc.id).length;

                      return (
                        <div
                          key={svc.id}
                          className="overflow-hidden rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)]"
                        >
                          <button
                            type="button"
                            onClick={() => setExpandedServiceId(isExpanded ? null : svc.id)}
                            aria-expanded={isExpanded}
                            className="flex w-full cursor-pointer items-center gap-3 p-3 text-left transition hover:bg-[var(--dn-linen)]"
                          >
                            <img
                              src={svc.imageUrl}
                              alt=""
                              width={56}
                              height={56}
                              className="h-14 w-14 shrink-0 rounded-xl object-cover"
                              loading="lazy"
                            />
                            <div className="min-w-0 flex-1">
                              <p className="truncate text-sm font-semibold text-[color:var(--dn-cocoa-950)]">
                                {svc.name}
                              </p>
                              <p className="mt-0.5 text-xs text-[color:var(--dn-umber)]">
                                {durationsLabel} ·{" "}
                                <strong className="text-[color:var(--dn-clay-600)]">
                                  {formatVnd(minPrice, lang)} đ
                                </strong>
                              </p>
                            </div>
                            <div className="flex items-center gap-2">
                              {pickedCount > 0 && (
                                <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-[var(--dn-clay-600)] px-1.5 text-xs font-bold text-white">
                                  {pickedCount}
                                </span>
                              )}
                              <span
                                className={`text-[color:var(--dn-umber)] transition-transform ${
                                  isExpanded ? "rotate-180" : ""
                                }`}
                              >
                                ▾
                              </span>
                            </div>
                          </button>

                          {isExpanded && (
                            <div className="space-y-2 border-t border-[var(--dn-linen)] bg-[var(--dn-ivory)] p-3">
                              {svc.priceOptions.map((opt) => {
                                const picked = rows.find(
                                  (r) => r.serviceId === svc.id && r.optionId === opt.id
                                );
                                return (
                                  <div
                                    key={opt.id}
                                    onClick={() => pickOption(svc, opt.id)}
                                    role="button"
                                    tabIndex={0}
                                    onKeyDown={(e) => {
                                      if (e.key === "Enter" || e.key === " ") {
                                        e.preventDefault();
                                        pickOption(svc, opt.id);
                                      }
                                    }}
                                    className={`flex cursor-pointer items-center justify-between rounded-xl border px-3.5 py-2.5 transition ${
                                      picked
                                        ? "border-[var(--dn-clay-600)] bg-[var(--dn-linen)]"
                                        : "border-[var(--dn-stone)] bg-white hover:border-[var(--dn-clay-500)]"
                                    }`}
                                  >
                                    <div className="flex items-center gap-3">
                                      <span
                                        className={`flex h-5 w-5 items-center justify-center rounded-full border text-xs ${
                                          picked
                                            ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                                            : "border-[var(--dn-taupe)]"
                                        }`}
                                      >
                                        {picked ? "✓" : ""}
                                      </span>
                                      <span className="text-sm font-semibold text-[color:var(--dn-cocoa-950)]">
                                        {formatDurationShort(opt.durationMinutes, opt.code)}
                                      </span>
                                      <span className="text-sm font-bold text-[color:var(--dn-clay-600)]">
                                        {formatVnd(opt.price, lang)} đ
                                      </span>
                                    </div>

                                    {picked ? (
                                      <div
                                        className="flex items-center gap-2"
                                        onClick={(e) => e.stopPropagation()}
                                      >
                                        <button
                                          type="button"
                                          onClick={() => updateGuests(picked.id, -1)}
                                          className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border border-[var(--dn-stone)] bg-white text-sm font-bold text-[color:var(--dn-cocoa-950)]"
                                        >
                                          −
                                        </button>
                                        <output className="min-w-5 text-center text-sm font-semibold text-[color:var(--dn-cocoa-950)]">
                                          {picked.guests}
                                        </output>
                                        <button
                                          type="button"
                                          disabled={picked.guests >= MAX_GUESTS_PER_ITEM}
                                          onClick={() => updateGuests(picked.id, 1)}
                                          className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full bg-[var(--dn-clay-600)] text-sm font-bold text-white disabled:opacity-40"
                                        >
                                          +
                                        </button>
                                      </div>
                                    ) : (
                                      <span className="text-lg font-semibold text-[color:var(--dn-clay-600)]">+</span>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {fieldErrors.services && (
                    <p className="mt-2 text-xs font-semibold text-red-600">
                      {fieldErrors.services}
                    </p>
                  )}

                  {hasTreatments && (
                    <div className="mt-4 flex justify-end">
                      <button
                        type="button"
                        onClick={() => setActiveStepOverride("schedule")}
                        className="cursor-pointer rounded-full bg-[var(--dn-cocoa-950)] px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-[var(--dn-cocoa-950)]"
                      >
                        {t(lang, "bookingPopup.steps.schedule")} →
                      </button>
                    </div>
                  )}
                </StepAccordion>

                {/* Step 2: Branch, Date, Time */}
                <StepAccordion
                  index={2}
                  title={t(lang, "bookingPopup.steps.schedule")}
                  summary={[selectedBranch?.title, showDay(scheduleDate), scheduleTime]
                    .filter(Boolean)
                    .join(" · ")}
                  editLabel={t(lang, "bookingPopup.steps.edit")}
                  isOpen={currentStep === "schedule"}
                  isDone={hasSchedule}
                  isLocked={!hasTreatments}
                  onToggle={() => setActiveStepOverride("schedule")}
                >
                  <div className="space-y-5">
                    {selectedBranch && (
                      <div className="rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-linen)] p-3">
                        <p className="text-sm font-bold text-[color:var(--dn-cocoa-950)]">{selectedBranch.title}</p>
                        <p className="mt-1 text-xs text-[color:var(--dn-umber)]">{selectedBranch.address}</p>
                      </div>
                    )}

                    {/* Date */}
                    <div>
                      <p className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[color:var(--dn-muted)]">
                        {t(lang, "bookingPopup.schedule.dateLabel")}
                      </p>
                      <div className="flex gap-2 overflow-x-auto pb-2">
                        {upcomingDays.map((day) => (
                          <button
                            key={day.value}
                            type="button"
                            onClick={() => setScheduleDate(day.value)}
                            aria-pressed={scheduleDate === day.value}
                            className={`flex min-w-[62px] shrink-0 cursor-pointer flex-col items-center rounded-2xl border px-3 py-2 transition ${
                              scheduleDate === day.value
                                ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                                : "border-[var(--dn-stone)] bg-white text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-500)]"
                            }`}
                          >
                            <small className="text-[11px] opacity-80">{day.weekday}</small>
                            <strong className="text-base font-bold">{day.dayNumber}</strong>
                          </button>
                        ))}
                      </div>
                      <label className="mt-2 inline-flex items-center gap-2 text-xs font-medium text-[color:var(--dn-umber)]">
                        <span>{t(lang, "bookingPopup.schedule.otherDay")}</span>
                        <input
                          type="date"
                          data-testid="booking-input-date"
                          min={dateRange.min}
                          max={dateRange.max}
                          value={scheduleDate}
                          onChange={(e) => setScheduleDate(e.target.value)}
                          className="rounded-lg border border-[var(--dn-stone)] bg-white px-2.5 py-1 text-xs text-[color:var(--dn-cocoa-950)]"
                        />
                      </label>
                      {fieldErrors.scheduleDate && (
                        <p className="mt-1 text-xs font-semibold text-red-600">
                          {fieldErrors.scheduleDate}
                        </p>
                      )}
                    </div>

                    {/* Time Slots */}
                    <div>
                      <div className="mb-2 flex items-baseline justify-between gap-2">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[color:var(--dn-muted)]">
                          {t(lang, "bookingPopup.schedule.timeLabel")}
                        </p>
                        {availability && typeof availability === "object" && (
                          <small className="text-xs text-[color:var(--dn-muted)]">
                            {availability.open.map(([from, to]) => `${from} – ${to}`).join(", ")}
                          </small>
                        )}
                      </div>
                      {scheduleDate && (
                        <p role="status" className="mb-2.5 text-xs text-[color:var(--dn-umber)]">
                          {availability === "loading"
                            ? text.loadingTimes
                            : availability === "failed"
                            ? text.offline
                            : availability
                            ? availability.times.length
                              ? availability.live ? text.liveTimes : text.askTimes
                              : text.noTimes
                            : ""}
                        </p>
                      )}
                      <div className="space-y-3">
                        {[
                          { key: "morning", label: t(lang, "bookingPopup.schedule.morning"), slots: timeGroups.morning },
                          { key: "afternoon", label: t(lang, "bookingPopup.schedule.afternoon"), slots: timeGroups.afternoon },
                          { key: "evening", label: t(lang, "bookingPopup.schedule.evening"), slots: timeGroups.evening },
                        ].filter((group) => group.slots.length > 0).map((group) => (
                          <div key={group.key}>
                            <p className="mb-1.5 text-xs font-semibold text-[color:var(--dn-umber)]">
                              {group.label}
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {group.slots.map((slot) => (
                                <button
                                  key={slot}
                                  type="button"
                                  onClick={() => {
                                    setScheduleTime(slot);
                                    clearContactError("scheduleTime");
                                  }}
                                  aria-pressed={scheduleTime === slot}
                                  className={`cursor-pointer rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                                    scheduleTime === slot
                                      ? "border-[var(--dn-cocoa-950)] bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                                      : "border-[var(--dn-stone)] bg-white text-[color:var(--dn-cocoa-950)] hover:border-[var(--dn-clay-500)]"
                                  }`}
                                >
                                  {slot}
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                      {fieldErrors.scheduleTime && (
                        <p className="mt-1.5 text-xs font-semibold text-red-600">
                          {fieldErrors.scheduleTime}
                        </p>
                      )}
                    </div>

                    {hasSchedule && (
                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => setActiveStepOverride("details")}
                          className="cursor-pointer rounded-full bg-[var(--dn-cocoa-950)] px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-[var(--dn-cocoa-950)]"
                        >
                          {t(lang, "bookingPopup.steps.details")} →
                        </button>
                      </div>
                    )}
                  </div>
                </StepAccordion>

                {/* Step 3: Guest Details */}
                <StepAccordion
                  index={3}
                  title={t(lang, "bookingPopup.steps.details")}
                  summary={[fullName, phone].filter(Boolean).join(" · ")}
                  editLabel={t(lang, "bookingPopup.steps.edit")}
                  isOpen={currentStep === "details"}
                  isDone={hasDetails}
                  isLocked={!hasTreatments}
                  onToggle={() => setActiveStepOverride("details")}
                >
                  <div className="space-y-4">
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <label htmlFor="bk-name" className="mb-1 block text-xs font-semibold text-[color:var(--dn-cocoa-950)]">
                          {t(lang, "bookingPopup.placeholders.fullName")} *
                        </label>
                        <input
                          id="bk-name"
                          type="text"
                          data-testid="booking-input-fullname"
                          value={fullName}
                          onChange={(e) => {
                            setFullName(e.target.value);
                            clearContactError("fullName");
                          }}
                          placeholder={t(lang, "bookingPopup.placeholders.fullName")}
                          className="h-11 w-full rounded-xl border border-[var(--dn-stone)] bg-white px-3.5 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                        />
                        {fieldErrors.fullName && (
                          <p className="mt-1 text-xs text-red-600">{fieldErrors.fullName}</p>
                        )}
                      </div>

                      <div>
                        <label htmlFor="bk-phone" className="mb-1 block text-xs font-semibold text-[color:var(--dn-cocoa-950)]">
                          {t(lang, "bookingPopup.placeholders.phone")} *
                        </label>
                        <input
                          id="bk-phone"
                          type="tel"
                          data-testid="booking-input-phone"
                          value={phone}
                          onChange={(e) => {
                            setPhone(e.target.value);
                            clearContactError("phone");
                          }}
                          placeholder={t(lang, "bookingPopup.placeholders.phone")}
                          autoComplete="tel"
                          aria-describedby="bk-phone-hint"
                          className="h-11 w-full rounded-xl border border-[var(--dn-stone)] bg-white px-3.5 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                        />
                        <p id="bk-phone-hint" className="mt-1 text-xs text-[color:var(--dn-umber)]">
                          {t(lang, "bookingPopup.phoneHint")}
                        </p>
                        {fieldErrors.phone && (
                          <p className="mt-1 text-xs text-red-600">{fieldErrors.phone}</p>
                        )}
                      </div>
                    </div>

                    <div>
                      <label htmlFor="bk-email" className="mb-1 block text-xs font-semibold text-[color:var(--dn-cocoa-950)]">
                        {t(lang, "bookingPopup.placeholders.email")}{" "}
                        <span className="font-normal text-[color:var(--dn-muted)]">
                          {t(lang, "bookingPopup.optional")}
                        </span>
                      </label>
                      <input
                        id="bk-email"
                        type="email"
                        data-testid="booking-input-email"
                        value={email}
                        onChange={(e) => {
                            setEmail(e.target.value);
                            clearContactError("email");
                          }}
                        placeholder="you@example.com"
                        className="h-11 w-full rounded-xl border border-[var(--dn-stone)] bg-white px-3.5 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                      />
                      {fieldErrors.email && (
                        <p className="mt-1 text-xs text-red-600">{fieldErrors.email}</p>
                      )}
                    </div>

                    <div>
                      <button
                        type="button"
                        onClick={() => setShowExtraApps((v) => !v)}
                        className="cursor-pointer text-xs font-semibold text-[color:var(--dn-clay-600)] underline underline-offset-2"
                      >
                        {showExtraApps ? "−" : "+"} WhatsApp / LINE / WeChat{" "}
                        {t(lang, "bookingPopup.optional")}
                      </button>
                      {showExtraApps && (
                        <div className="mt-3 grid gap-3 sm:grid-cols-3">
                          <input
                            type="text"
                            value={whatsappId}
                            onChange={(e) => setWhatsappId(e.target.value)}
                            placeholder="WhatsApp"
                            className="h-10 rounded-xl border border-[var(--dn-stone)] bg-white px-3 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                          />
                          <input
                            type="text"
                            value={lineId}
                            onChange={(e) => setLineId(e.target.value)}
                            placeholder="LINE ID"
                            className="h-10 rounded-xl border border-[var(--dn-stone)] bg-white px-3 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                          />
                          <input
                            type="text"
                            value={wechatId}
                            onChange={(e) => setWechatId(e.target.value)}
                            placeholder="WeChat ID"
                            className="h-10 rounded-xl border border-[var(--dn-stone)] bg-white px-3 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                          />
                        </div>
                      )}
                    </div>

                    <div>
                      <label htmlFor="bk-note" className="mb-1 block text-xs font-semibold text-[color:var(--dn-cocoa-950)]">
                        {t(lang, "bookingPopup.specialRequirements")}{" "}
                        <span className="font-normal text-[color:var(--dn-muted)]">
                          {t(lang, "bookingPopup.optional")}
                        </span>
                      </label>
                      <textarea
                        id="bk-note"
                        rows={3}
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        placeholder={t(lang, "bookingPopup.placeholders.note")}
                        className="w-full rounded-xl border border-[var(--dn-stone)] bg-white p-3 text-sm text-[color:var(--dn-cocoa-950)] outline-none focus:border-[var(--dn-cocoa-950)]"
                      />
                    </div>

                    <ConsentField
                      lang={lang}
                      checked={consent}
                      invalid={Boolean(fieldErrors.consent)}
                      honeypotRef={honeypotRef}
                      onChange={(value) => {
                        setConsent(value);
                        clearContactError("consent");
                      }}
                    />
                  </div>
                </StepAccordion>
              </div>

              {/* Right Sticky Summary Cart */}
              <aside className="lg:col-span-4">
                <div className="sticky top-0 rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)] p-5 shadow-sm">
                  <h3 className="font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-cocoa-950)]">
                    {t(lang, "bookingPopup.summary.title")}
                  </h3>
                  <p className="mt-0.5 text-xs text-[color:var(--dn-muted)]">
                    {t(lang, "bookingPopup.summary.subtitle")}
                  </p>

                  <div className="mt-4 space-y-2.5 border-y border-[var(--dn-linen)] py-4">
                    {rows.length === 0 ? (
                      <p className="text-sm text-[color:var(--dn-muted)]">
                        {t(lang, "bookingPopup.summary.empty")}
                      </p>
                    ) : (
                      rows.map((r) => {
                        const svc = services.find((s) => s.id === r.serviceId);
                        const opt = svc?.priceOptions.find((o) => o.id === r.optionId);
                        const lineTotal = (opt?.price ?? 0) * Math.max(1, r.guests);
                        return (
                          <div key={r.id} className="flex items-start justify-between gap-2 text-sm">
                            <div>
                              <p className="font-semibold text-[color:var(--dn-cocoa-950)]">{r.serviceLabel}</p>
                              <p className="text-xs text-[color:var(--dn-muted)]">
                                {formatDurationShort(opt?.durationMinutes, opt?.code)}
                                {r.guests > 1 ? ` × ${r.guests}` : ""}
                              </p>
                            </div>
                            <span className="shrink-0 font-bold text-[color:var(--dn-cocoa-950)]">
                              {formatVnd(lineTotal, lang)} đ
                            </span>
                          </div>
                        );
                      })
                    )}
                  </div>

                  <div className="mt-4 space-y-1.5 text-xs text-[color:var(--dn-umber)]">
                    {selectedBranch && <p>📍 {selectedBranch.title}</p>}
                    {(scheduleDate || scheduleTime) && (
                      <p>🗓 {[showDay(scheduleDate), scheduleTime].filter(Boolean).join(" · ")}</p>
                    )}
                    {rows.length > 0 && (
                      <p>
                        👥 {totalGuests} {t(lang, "bookingPopup.labels.guests")}
                      </p>
                    )}
                  </div>

                  <div className="mt-4 flex items-end justify-between border-t border-[var(--dn-linen)] pt-4">
                    <div>
                      <p className="text-xs font-semibold text-[color:var(--dn-umber)]">
                        {t(lang, "bookingPopup.totalAmount")}
                      </p>
                      <p className="text-[11px] text-[color:var(--dn-muted)]">
                        {t(lang, "bookingPopup.summary.tipNote")}
                      </p>
                    </div>
                    <strong className="font-[family-name:var(--f-disp)] text-2xl font-bold text-[color:var(--dn-clay-600)]">
                      {formatVnd(totalAmount, lang)} đ
                    </strong>
                  </div>

                  <button
                    type="button"
                    data-testid="booking-submit"
                    disabled={Boolean(blockingReason)}
                    onClick={handleSubmit}
                    className="mt-5 flex w-full cursor-pointer items-center justify-center gap-2 rounded-full bg-[linear-gradient(135deg,var(--dn-clay-500),var(--dn-clay-700))] px-6 py-3.5 text-sm font-bold text-[color:var(--dn-ivory)] font-bold shadow-[0_12px_28px_rgba(27, 61, 46,0.28)] transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {t(lang, "bookingPopup.bookNow")} →
                  </button>

                  {(blockingReason || bookingError) && (
                    <p className="mt-2.5 text-center text-xs text-[color:var(--dn-clay-700)]">{blockingReason || bookingError}</p>
                  )}
                </div>
              </aside>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function StepAccordion({
  index,
  title,
  summary,
  editLabel,
  isOpen,
  isDone,
  isLocked,
  onToggle,
  children,
}: {
  index: number;
  title: string;
  summary: string;
  editLabel: string;
  isOpen: boolean;
  isDone: boolean;
  isLocked: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-2xl border border-[var(--dn-stone)] bg-[var(--dn-paper)]">
      <button
        type="button"
        disabled={isLocked}
        aria-expanded={isOpen}
        onClick={onToggle}
        className="flex w-full cursor-pointer items-center gap-3 px-4 py-3.5 text-left transition hover:bg-[var(--dn-linen)] disabled:cursor-not-allowed disabled:opacity-55"
      >
        <span
          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
            isDone
              ? "bg-[var(--dn-cocoa-800)] text-white"
              : isOpen
              ? "bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
              : "bg-[var(--dn-linen)] text-[color:var(--dn-umber)]"
          }`}
        >
          {isDone ? "✓" : index}
        </span>
        <span className="min-w-0 flex-1">
          <strong className="block text-sm font-bold text-[color:var(--dn-cocoa-950)]">{title}</strong>
          {summary && !isOpen && (
            <small className="block truncate text-xs text-[color:var(--dn-muted)]">{summary}</small>
          )}
        </span>
        {!isOpen && !isLocked && (
          <span className="text-xs font-semibold text-[color:var(--dn-clay-600)]">{editLabel}</span>
        )}
      </button>
      {isOpen && <div className="border-t border-[var(--dn-linen)] p-4">{children}</div>}
    </section>
  );
}
