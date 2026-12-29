import { LANG_LOCALE_TAG } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

export const OPENING_TIME = "07:30";
export const CLOSING_TIME = "19:30";
export const MAX_BOOKING_SERVICES = 8;
export const MAX_GUESTS_PER_ITEM = 10;
export const MAX_TOTAL_GUESTS = 12;

export function formatVnd(amount: number, lang: LangCode = "vi"): string {
  if (!Number.isFinite(amount)) return "0";
  return new Intl.NumberFormat(LANG_LOCALE_TAG[lang] ?? "vi-VN", {
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatDurationShort(minutes?: number, code?: string): string {
  if (typeof minutes === "number" && Number.isFinite(minutes) && minutes > 0) {
    return `${minutes}'`;
  }
  const match = code?.match(/(\d{2,3})/);
  return match ? `${match[1]}'` : "60'";
}

export function formatDateDisplay(isoDate: string, lang: LangCode = "vi"): string {
  try {
    return new Intl.DateTimeFormat(LANG_LOCALE_TAG[lang] ?? "vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      timeZone: "UTC",
    }).format(new Date(isoDate));
  } catch {
    return isoDate.slice(0, 10);
  }
}

export function getScheduleDateRange(): { min: string; max: string } {
  const now = new Date();
  const max = new Date(now.getTime() + 90 * 24 * 60 * 60 * 1000);
  // The day in Da Nang, wherever the visitor is now.
  const toIsoDate = (d: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }).format(d);
  return { min: toIsoDate(now), max: toIsoDate(max) };
}

export function groupTimes(slots: string[]): {
  morning: string[];
  afternoon: string[];
  evening: string[];
} {
  const toMin = (s: string) => {
    const [h, m] = s.split(":").map(Number);
    return h * 60 + m;
  };
  return {
    morning: slots.filter((s) => toMin(s) < 720),
    afternoon: slots.filter((s) => toMin(s) >= 720 && toMin(s) < 1020),
    evening: slots.filter((s) => toMin(s) >= 1020),
  };
}

export function isValidName(name: string): boolean {
  return name.trim().length >= 2 && name.trim().length <= 120;
}

export function normalizePhone(raw: string): string {
  const cleaned = raw.replace(/[^\d+]/g, "");
  return cleaned;
}

export function isValidPhone(raw: string): boolean {
  const digits = raw.replace(/\D/g, "");
  return digits.length >= 8 && digits.length <= 15;
}

export function isValidEmail(raw: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(raw.trim());
}
